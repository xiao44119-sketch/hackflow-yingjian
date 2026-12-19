#!/usr/bin/env python3
"""
WHEELTEC R1 + C30D + 地瓜 RDK X5 — 30 秒晨间极速硬件体检工具 (Hardware Doctor)

用法示例：
  python3 hardware_doctor.py                        # 默认 APP 模式 (UART2 9600bps) 自动扫描体检
  python3 hardware_doctor.py --mode ros             # ROS 模式 (UART3 115200bps) 遥测体检
  python3 hardware_doctor.py --port /dev/ttyUSB0 --mode app --twitch  # 悬空点动左右轮 0.25s 验证
  python3 hardware_doctor.py --mode sim --twitch    # 无硬件自检演练
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import sys
import time

try:
    import grp
except ImportError:
    grp = None

# 允许从任意工作目录运行
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from c30d_driver import (  # noqa: E402
    BATTERY_CUTOFF_V,
    BATTERY_WARN_V,
    C30DDriver,
    HAS_PYSERIAL,
    HAS_TERMIOS,
    discover_serial_ports,
)
from vision_tracker import HAS_CV2  # noqa: E402


# ANSI 终端配色（非 TTY 时自动关闭）
USE_COLOR = sys.stdout.isatty()


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def ok(msg: str) -> str:
    return _c("[OK]   ", "32;1") + msg


def warn(msg: str) -> str:
    return _c("[WARN] ", "33;1") + msg


def fail(msg: str) -> str:
    return _c("[FAIL] ", "31;1") + msg


def info(msg: str) -> str:
    return _c("[INFO] ", "36;1") + msg


def check_dialout_group() -> dict:
    system = platform.system()
    if system != "Linux":
        return {"applicable": False, "in_dialout": True, "detail": f"{system} 无需 dialout 组"}
    if os.geteuid() == 0:
        return {"applicable": True, "in_dialout": True, "detail": "当前为 root 用户（具备串口权限）"}
    if grp is None:
        return {"applicable": True, "in_dialout": False, "detail": "无法检查组信息"}
    try:
        dialout_gid = grp.getgrnam("dialout").gr_gid
        gids = set(os.getgroups())
        gids.add(os.getgid())
        in_group = dialout_gid in gids
        return {
            "applicable": True,
            "in_dialout": in_group,
            "detail": "已在 dialout 组" if in_group else "未加入 dialout 组！请执行: sudo usermod -aG dialout $USER && newgrp dialout",
        }
    except KeyError:
        return {"applicable": True, "in_dialout": True, "detail": "系统无 dialout 组，按文件权限检查"}


def run_doctor(args) -> dict:
    report = {
        "python": platform.python_version(),
        "os": platform.platform(),
        "pyserial": HAS_PYSERIAL,
        "posix_termios": HAS_TERMIOS,
        "opencv": HAS_CV2,
        "dialout": check_dialout_group(),
        "serial_ports": [],
        "cameras": sorted(glob.glob("/dev/video*")),
        "mode": args.mode,
        "port_arg": args.port,
        "telemetry": {},
        "twitch": None,
        "warnings": [],
    }

    if not args.json:
        print("=" * 66)
        print(_c("  WHEELTEC R1 + C30D + RDK X5  硬件 30 秒极速体检 (Hardware Doctor)", "33;1"))
        print("=" * 66)
        print(warn("物理安全铁律：首次联调请务必【垫高底盘悬空车轮】，严禁电池边充边跑！"))
        print(warn("电机启动检查：请确认 C30D 左上角【红色电机使能开关】已拨至 ON（OLED 中下显示 O N）！"))
        print("-" * 66)

    # 1. 环境与依赖检查
    if not args.json:
        print(info(f"Python {report['python']} | OS: {report['os']}"))
        if HAS_PYSERIAL:
            print(ok("pyserial 已安装（推荐串口后端）"))
        elif HAS_TERMIOS:
            print(warn("未安装 pyserial，将自动使用内置 POSIX termios 串口回退（建议: pip3 install pyserial）"))
        else:
            print(fail("缺少 pyserial 且无 POSIX termios 支持！请执行: pip3 install pyserial"))

        if HAS_CV2:
            print(ok("OpenCV (cv2) + numpy 已就绪，支持 badge_color / face_photo / person_motion 实机视觉"))
        else:
            print(warn("未安装 OpenCV (cv2)，视觉模块将自动降级为战术雷达 HUD（安装: pip3 install opencv-python-headless numpy）"))

        d = report["dialout"]
        if d["in_dialout"]:
            print(ok(f"串口用户组权限: {d['detail']}"))
        else:
            print(fail(f"串口用户组权限: {d['detail']}"))
            report["warnings"].append(d["detail"])

        if report["cameras"]:
            print(ok(f"发现摄像头设备: {', '.join(report['cameras'])}"))
        else:
            print(warn("未发现 /dev/video* 设备（若使用 USB 摄像头请插紧，或用 --tracker sim 演练）"))

    # 2. 串口扫描与读写权限
    ports = discover_serial_ports()
    for p in ports:
        rw = os.access(p, os.R_OK | os.W_OK)
        report["serial_ports"].append({"port": p, "rw": rw})

    if not args.json:
        print("-" * 66)
        if ports:
            print(ok(f"扫描到 {len(ports)} 个候选串口："))
            for item in report["serial_ports"]:
                flag = _c("R/W 可用", "32") if item["rw"] else _c("无读写权限 (需 dialout/chmod)", "31")
                print(f"       • {item['port']}  ->  {flag}")
        else:
            print(warn("未扫描到 /dev/ttyUSB*, /dev/ttyACM*, /dev/ttyCH*, /dev/rfcomm0 或板载串口"))

    # 3. 连接 C30D 并监听遥测帧
    baud = args.baud if args.baud > 0 else None
    driver = C30DDriver(mode=args.mode, port=args.port, baud=baud)
    try:
        t0 = driver.telemetry()
        if not args.json:
            print("-" * 66)
            if t0["connected"]:
                print(ok(f"已连接 C30D [{t0['driver_mode'].upper()}] 端口={t0['serial_port']} 波特率={t0['baud']} ({t0['serial_backend']})"))
            else:
                print(fail(f"连接 C30D 失败: {t0['last_error']}"))
                if t0["hint"]:
                    print(info(f"建议: {t0['hint']}"))

        listen_s = max(0.3, float(args.listen_s))
        if t0["connected"]:
            if not args.json:
                print(info(f"正在监听 C30D 遥测帧 ({listen_s:.1f}s)..."))
            time.sleep(listen_s)

        tele = driver.telemetry()
        report["telemetry"] = tele

        if not args.json:
            rx = tele["rx_packets"]
            batt = tele["battery_v"]
            wl = tele["wheel_left_mms"]
            wr = tele["wheel_right_mms"]
            if rx > 0:
                print(ok(f"收到 {rx} 帧 C30D 遥测！编码器 L={wl:+d} R={wr:+d} mm/s | 姿态 Roll={tele['roll_deg']:+.1f}° Pitch={tele['pitch_deg']:+.1f}° Yaw={tele['yaw_deg']:+.1f}°"))
            elif tele["connected"]:
                print(warn("串口已打开但暂未收到 C30D RX 回传帧（rx_packets=0）"))
                print(info("排查清单：1) TX/RX 是否交叉对接且共地 GND？ 2) APP 模式连 UART2(9600) 且先拔掉 BT04A 蓝牙防占用；ROS 模式连 UART3(115200)！"))
                report["warnings"].append("no_rx_packets")

            if batt > 0:
                if batt < BATTERY_CUTOFF_V:
                    msg = f"电池电压 {batt:.2f}V < {BATTERY_CUTOFF_V:.1f}V！C30D 低压保护会直接拒绝启动电机，请立即充电（严禁边充边跑）！"
                    print(fail(msg))
                    report["warnings"].append(msg)
                elif batt < BATTERY_WARN_V:
                    msg = f"电池电压 {batt:.2f}V 偏低（建议 >11.2V，满电 12.6V），请尽快充电！"
                    print(warn(msg))
                    report["warnings"].append(msg)
                else:
                    print(ok(f"电池电压健康: {batt:.2f}V（满电 12.6V，安全阈值 >10.5V）"))
            else:
                print(warn("尚未读到电池电压（请目视 C30D 板载 OLED 确认 >10.5V 且使能开关为 O N）"))

            if not tele["motor_enabled"]:
                msg = "C30D 反馈 flag_stop=1：红色电机使能开关当前处于 OFF 状态，请拨到 ON！"
                print(fail(msg))
                report["warnings"].append(msg)

        # 4. 可选安全点动测试 (--twitch)
        if args.twitch:
            if not tele["connected"]:
                report["twitch"] = {"ran": False, "reason": "serial_not_connected"}
                if not args.json:
                    print(fail("串口未连接，跳过 --twitch 点动测试"))
            else:
                if not args.json:
                    print("-" * 66)
                    print(warn("执行安全点动 (--twitch)：左转 0.25s -> 停 0.30s -> 右转 0.25s -> 急停！"))
                driver.turn_left(0.35)
                time.sleep(0.25)
                mid_left = driver.telemetry()
                driver.stop()
                time.sleep(0.30)
                driver.turn_right(0.35)
                time.sleep(0.25)
                mid_right = driver.telemetry()
                driver.stop()
                time.sleep(0.15)
                after = driver.telemetry()

                peak = max(
                    abs(mid_left["wheel_left_mms"]),
                    abs(mid_left["wheel_right_mms"]),
                    abs(mid_right["wheel_left_mms"]),
                    abs(mid_right["wheel_right_mms"]),
                )
                report["twitch"] = {
                    "ran": True,
                    "left_sample_mms": (mid_left["wheel_left_mms"], mid_left["wheel_right_mms"]),
                    "right_sample_mms": (mid_right["wheel_left_mms"], mid_right["wheel_right_mms"]),
                    "peak_mms": peak,
                    "final_cmd": after["motor_cmd"],
                }
                if not args.json:
                    if peak > 0:
                        print(ok(f"点动完成并已安全刹停！峰值编码器读数 {peak} mm/s（左转采样 L={mid_left['wheel_left_mms']:+d}/R={mid_left['wheel_right_mms']:+d}，右转采样 L={mid_right['wheel_left_mms']:+d}/R={mid_right['wheel_right_mms']:+d}）"))
                    else:
                        print(warn("点动指令已发送并刹停，但编码器读数为 0：请肉眼确认车轮是否抖动，若未动请检查【红色电机使能开关 ON】与【电压 >10V】！"))

        # 5. 输出推荐启动命令
        if not args.json:
            port_hint = tele["serial_port"] if tele["serial_port"] not in ("", "unconnected", "sim") else "auto"
            tracker_hint = "badge_color" if (HAS_CV2 and report["cameras"]) else "sim"
            print("=" * 66)
            print(_c("推荐下一步启动命令：", "36;1"))
            print(f"  python3 rover_api.py --host 0.0.0.0 --port 8000 --driver {args.mode} --serial-port {port_hint} --tracker {tracker_hint}")
            print("=" * 66)
    finally:
        driver.close()

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description="WHEELTEC R1 + C30D + RDK X5 硬件 30 秒体检工具")
    parser.add_argument("--port", "--serial-port", dest="port", default="auto", help="串口路径，如 /dev/ttyUSB0 或 auto（自动扫描）")
    parser.add_argument("--mode", "--driver", dest="mode", choices=["app", "ros", "sim"], default="app", help="下位机协议模式: app(UART2 9600) | ros(UART3 115200) | sim")
    parser.add_argument("--baud", type=int, default=0, help="可选覆盖波特率（默认 app=9600, ros=115200）")
    parser.add_argument("--listen-s", type=float, default=2.0, help="监听遥测时长（秒），默认 2.0")
    parser.add_argument("--twitch", action="store_true", help="安全点动测试：悬空状态下左右各脉冲 0.25s 后刹停")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出体检报告")
    args = parser.parse_args()
    run_doctor(args)


if __name__ == "__main__":
    main()
