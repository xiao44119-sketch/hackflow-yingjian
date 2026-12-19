#!/usr/bin/env python3
"""
WHEELTEC R1 4WD + C30D (STM32F407VET6 + AT8236) 底层驱动模块

支持三种运行模式：
  1. `sim` : 零硬件高拟真物理仿真（模拟编码器速度 mm/s、12.35~12.48V 电池压降与 IMU 姿态）
  2. `app` : WHEELTEC APP 1字节 ASCII 协议（UART2 / BT04A / USB-TTL，默认 9600bps，零刷机即用！）
  3. `ros` : WHEELTEC C30D ROS 串口协议（UART3，默认 115200bps，11字节 TX + 24字节 RX XOR 校验）

关键硬件安全保护：
  - 独立看门狗线程：默认 1.5s 无刷新运动指令自动下发 STOP（0x5A / 零速度帧），杜绝小车失控撞墙。
  - 电池低电压监测：E3Z6S 12V 电池（满电 12.6V，9~10V 截止，<10V 电机拒启），<10.5V 自动告警。
  - 零强依赖：优先使用 `pyserial`，若未安装则自动回退至 Linux/macOS 原生 POSIX `termios` 串口。
"""

from __future__ import annotations

import glob
import math
import os
import re
import select
import struct
import threading
import time
from typing import Dict, List, Optional, Tuple

try:
    import serial  # type: ignore
    HAS_PYSERIAL = True
except ImportError:
    serial = None
    HAS_PYSERIAL = False

try:
    import termios  # type: ignore
    HAS_TERMIOS = True
except ImportError:
    termios = None
    HAS_TERMIOS = False


# ---- WHEELTEC R1 / C30D 物理与安全参数 ----
R1_ENCODER_PPR = 13
R1_GEAR_RATIO = 30
R1_TICKS_PER_REV = R1_ENCODER_PPR * 4 * R1_GEAR_RATIO  # 1560 ticks/rev
R1_TRACK_WIDTH_M = 0.175  # 4WD 轮距约 175mm

BATTERY_FULL_V = 12.6
BATTERY_WARN_V = 10.5
BATTERY_CUTOFF_V = 10.0

DEFAULT_APP_BAUD = 9600
DEFAULT_ROS_BAUD = 115200
DEFAULT_WATCHDOG_S = 1.5

# ---- Protocol A: WHEELTEC APP 1-Byte ASCII 指令集 (UART2, 9600bps) ----
APP_COMMANDS: Dict[str, bytes] = {
    "forward": b"A",      # 0x41
    "front_right": b"B",  # 0x42
    "turn_right": b"C",   # 0x43 (Spin-Right)
    "right": b"C",
    "back_right": b"D",   # 0x44
    "backward": b"E",     # 0x45
    "back_left": b"F",    # 0x46
    "turn_left": b"G",    # 0x47 (Spin-Left)
    "left": b"G",
    "front_left": b"H",   # 0x48
    "speed_up": b"X",     # 0x58
    "speed_down": b"Y",   # 0x59
    "stop": b"Z",         # 0x5A
}

# ---- Protocol B: WHEELTEC C30D ROS 串口帧常数 (UART3, 115200bps) ----
ROS_FRAME_HEADER = 0x7B
ROS_FRAME_TAIL = 0x7D
ROS_TX_LEN = 11
ROS_RX_LEN = 24

_APP_FRAME_RE = re.compile(r"\{([AB])([^{}$]+)\}\$")


# ==============================================================================
# 协议编解码纯函数（便于单测与离线校验）
# ==============================================================================

def xor_checksum(data: bytes) -> int:
    """计算 WHEELTEC ROS 协议 BCC XOR 校验和。"""
    acc = 0
    for b in data:
        acc ^= b
    return acc & 0xFF


def encode_app_cmd(action: str) -> bytes:
    """将运动动作编码为 WHEELTEC APP 1 字节 ASCII 指令，未知指令安全回退为 STOP (0x5A)。"""
    key = str(action or "stop").strip().lower()
    return APP_COMMANDS.get(key, b"Z")


def _normalize_app_voltage(raw_token: str) -> Tuple[float, Optional[int]]:
    """
    兼容不同 C30D 固件在 `{A<L>:<R>:<V_or_PCT>:<pitch>}$` 中上报的电压字段：
      - 含小数点 (如 "12.4")       -> 直接作为电压 V
      - >= 8000 (如 "12450")       -> 毫伏 mV (/ 1000.0)
      - 800..7999 (如 "1245")      -> 10mV 单位 (/ 100.0)
      - 101..799 (如 "124")        -> 0.1V 单位 (/ 10.0)
      - 16..100 (如 "85")          -> 电量百分比 (线性映射到 10.0V..12.6V)
      - 0..15 (如 "12" / "9")      -> 整数伏特 V（0 视为 0% / 极低电）
    返回 (battery_v, battery_pct_or_None)
    """
    tok = raw_token.strip()
    if not tok:
        return 0.0, None
    try:
        if "." in tok:
            val = float(tok)
            if val >= 8000.0:
                val /= 1000.0
            elif val >= 800.0:
                val /= 100.0
            elif val > 100.0:
                val /= 10.0
            pct = int(max(0, min(100, round((val - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0))))
            return round(val, 2), pct

        iv = int(tok)
        if iv >= 8000:
            v = round(iv / 1000.0, 2)
            pct = int(max(0, min(100, round((v - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0))))
            return v, pct
        if iv >= 800:
            v = round(iv / 100.0, 2)
            pct = int(max(0, min(100, round((v - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0))))
            return v, pct
        if iv > 100:
            v = round(iv / 10.0, 2)
            pct = int(max(0, min(100, round((v - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0))))
            return v, pct
        if 16 <= iv <= 100:
            pct = iv
            v = round(BATTERY_CUTOFF_V + (pct / 100.0) * (BATTERY_FULL_V - BATTERY_CUTOFF_V), 2)
            return v, pct
        if iv == 0:
            return 0.0, 0
        # 1..15 视为直接整数伏特（例如 "12" -> 12.0V, "9" -> 9.0V）
        v = float(iv)
        pct = int(max(0, min(100, round((v - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0))))
        return round(v, 2), pct
    except ValueError:
        return 0.0, None


def parse_app_frame(frame: str) -> Optional[dict]:
    """
    解析 WHEELTEC APP 文本反馈帧：
      - 状态帧: `{A<left_mms>:<right_mms>:<voltage_or_pct>:<pitch_deg>}$`
      - 姿态帧: `{B<roll>:<pitch>:<yaw>}$`（兼容 3 或 5 个字段）
    """
    m = _APP_FRAME_RE.search(frame)
    if not m:
        return None
    kind, body = m.group(1), m.group(2)
    parts = [p.strip() for p in body.split(":")]

    if kind == "A" and len(parts) >= 4:
        try:
            left_mms = int(round(float(parts[0])))
            right_mms = int(round(float(parts[1])))
            battery_v, battery_pct = _normalize_app_voltage(parts[2])
            pitch_deg = round(float(parts[3]), 2)
            return {
                "kind": "A",
                "wheel_left_mms": left_mms,
                "wheel_right_mms": right_mms,
                "battery_v": battery_v,
                "battery_pct": battery_pct,
                "pitch_deg": pitch_deg,
            }
        except ValueError:
            return None

    if kind == "B" and len(parts) >= 3:
        try:
            roll_deg = round(float(parts[0]), 2)
            pitch_deg = round(float(parts[1]), 2)
            yaw_deg = round(float(parts[2]), 2)
            res = {
                "kind": "B",
                "roll_deg": roll_deg,
                "pitch_deg": pitch_deg,
                "yaw_deg": yaw_deg,
            }
            if len(parts) >= 5:
                res["extra"] = [float(parts[3]), float(parts[4])]
            return res
        except ValueError:
            return None

    return None


def encode_ros_tx(vx_mps: float, vy_mps: float = 0.0, vz_rads: float = 0.0) -> bytes:
    """
    编码 WHEELTEC C30D 11 字节 ROS 速度控制帧：
      [0x7B, 0x00, 0x00, vx_hi, vx_lo, vy_hi, vy_lo, vz_hi, vz_lo, bcc_xor, 0x7D]
      - vx / vy: mm/s, signed int16 big-endian
      - vz     : mrad/s, signed int16 big-endian
      - bcc_xor: XOR(bytes[0..8])
    """
    vx_mm = max(-32768, min(32767, int(round(vx_mps * 1000.0))))
    vy_mm = max(-32768, min(32767, int(round(vy_mps * 1000.0))))
    vz_mrad = max(-32768, min(32767, int(round(vz_rads * 1000.0))))
    head = struct.pack(">BBBhhh", ROS_FRAME_HEADER, 0x00, 0x00, vx_mm, vy_mm, vz_mrad)
    bcc = xor_checksum(head)
    return head + bytes([bcc, ROS_FRAME_TAIL])


def encode_ros_rx(
    vx_mps: float = 0.0,
    vy_mps: float = 0.0,
    vz_rads: float = 0.0,
    accel: Tuple[int, int, int] = (0, 0, 16384),
    gyro: Tuple[int, int, int] = (0, 0, 0),
    battery_v: float = 12.4,
    flag_stop: int = 0,
) -> bytes:
    """构造标准 24 字节 C30D ROS 遥测反馈帧（用于单元测试与仿真校验）。"""
    vx_mm = max(-32768, min(32767, int(round(vx_mps * 1000.0))))
    vy_mm = max(-32768, min(32767, int(round(vy_mps * 1000.0))))
    vz_mrad = max(-32768, min(32767, int(round(vz_rads * 1000.0))))
    batt_mv = max(0, min(65535, int(round(battery_v * 1000.0))))
    body = struct.pack(
        ">BBhhhhhhhhhH",
        ROS_FRAME_HEADER,
        flag_stop & 0xFF,
        vx_mm,
        vy_mm,
        vz_mrad,
        int(accel[0]),
        int(accel[1]),
        int(accel[2]),
        int(gyro[0]),
        int(gyro[1]),
        int(gyro[2]),
        batt_mv,
    )
    bcc = xor_checksum(body)
    return body + bytes([bcc, ROS_FRAME_TAIL])


def parse_ros_rx(frame: bytes) -> Optional[dict]:
    """
    解析 WHEELTEC C30D 24 字节 ROS 遥测反馈帧 (0x7B ... 0x7D, XOR 校验)：
      - [0]     0x7B
      - [1]     flag_stop (0=使能运行, 1=失能/急停)
      - [2..3]  vx (int16 BE, mm/s)
      - [4..5]  vy (int16 BE, mm/s)
      - [6..7]  vz (int16 BE, mrad/s)
      - [8..13] accel x/y/z (int16 BE)
      - [14..19] gyro x/y/z (int16 BE)
      - [20..21] battery voltage (uint16 BE, mV -> V)
      - [22]    bcc_xor = XOR(bytes[0..21])
      - [23]    0x7D
    """
    if not frame or len(frame) != ROS_RX_LEN:
        return None
    if frame[0] != ROS_FRAME_HEADER or frame[23] != ROS_FRAME_TAIL:
        return None
    if xor_checksum(frame[:22]) != frame[22]:
        return None

    _, flag_stop, vx_mm, vy_mm, vz_mrad, ax, ay, az, gx, gy, gz, batt_mv = struct.unpack(
        ">BBhhhhhhhhhH", frame[:22]
    )
    half_track = R1_TRACK_WIDTH_M / 2.0
    wheel_left_mms = int(round(vx_mm - vz_mrad * half_track))
    wheel_right_mms = int(round(vx_mm + vz_mrad * half_track))

    roll_deg = 0.0
    pitch_deg = 0.0
    if ax != 0 or ay != 0 or az != 0:
        roll_deg = round(math.degrees(math.atan2(float(ay), float(az) or 1e-6)), 2)
        pitch_deg = round(
            math.degrees(math.atan2(float(-ax), math.sqrt(float(ay * ay + az * az)) or 1e-6)),
            2,
        )

    return {
        "kind": "ROS",
        "flag_stop": flag_stop,
        "motor_enabled": flag_stop == 0,
        "vx_mms": vx_mm,
        "vy_mms": vy_mm,
        "vz_mrads": vz_mrad,
        "vx_mps": round(vx_mm / 1000.0, 3),
        "vy_mps": round(vy_mm / 1000.0, 3),
        "vz_rads": round(vz_mrad / 1000.0, 3),
        "wheel_left_mms": wheel_left_mms,
        "wheel_right_mms": wheel_right_mms,
        "accel_raw": (ax, ay, az),
        "gyro_raw": (gx, gy, gz),
        "roll_deg": roll_deg,
        "pitch_deg": pitch_deg,
        "battery_v": round(batt_mv / 1000.0, 2),
    }


# ==============================================================================
# 串口自动发现 & POSIX termios 零依赖串口封装
# ==============================================================================

def discover_serial_ports() -> List[str]:
    """按优先级扫描 C30D 常见串口设备：USB/ACM/CH 优先，其次 rfcomm0 与板载 UART。"""
    patterns = [
        "/dev/ttyUSB*",
        "/dev/ttyACM*",
        "/dev/ttyCH*",
        "/dev/rfcomm0",
        "/dev/ttyAMA*",
        "/dev/ttyS*",
        "/dev/cu.usbserial*",
        "/dev/cu.wchusbserial*",
        "/dev/cu.usbmodem*",
    ]
    found: List[str] = []
    seen = set()
    for pat in patterns:
        matches = sorted(glob.glob(pat))
        for path in matches:
            if path in seen:
                continue
            # Linux 上 /dev/ttyS0..31 可能包含大量未启用的虚拟口，优先仅保留前 4 个常见板载口或可访问口
            if pat == "/dev/ttyS*":
                suffix = path.replace("/dev/ttyS", "")
                if suffix.isdigit() and int(suffix) > 6:
                    continue
            if os.path.exists(path):
                seen.add(path)
                found.append(path)
    return found


class PosixSerialPort:
    """无 pyserial 时的 Linux/macOS 原生 POSIX termios 8N1 原始串口实现。"""

    def __init__(self, port: str, baudrate: int = 9600, timeout: float = 0.05):
        if not HAS_TERMIOS:
            raise RuntimeError("当前系统不支持 POSIX termios，请安装 pyserial: pip3 install pyserial")
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        self.is_open = True
        try:
            self._configure(baudrate)
        except Exception:
            self.close()
            raise

    def _configure(self, baudrate: int):
        baud_map = {
            9600: termios.B9600,
            19200: termios.B19200,
            38400: termios.B38400,
            57600: termios.B57600,
            115200: termios.B115200,
        }
        speed = baud_map.get(baudrate)
        if speed is None:
            raise ValueError(f"POSIX fallback 不支持波特率 {baudrate}，请使用 9600/115200 或 pip3 install pyserial")

        attrs = termios.tcgetattr(self.fd)
        # 原始模式 8N1，关闭流控与回显
        attrs[0] = 0  # iflag
        attrs[1] = 0  # oflag
        attrs[2] = (attrs[2] & ~(termios.CSIZE | termios.PARENB | termios.CSTOPB)) | termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0  # lflag
        attrs[4] = speed  # ispeed
        attrs[5] = speed  # ospeed
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        termios.tcflush(self.fd, termios.TCIOFLUSH)

    def write(self, data: bytes) -> int:
        if not self.is_open:
            return 0
        return os.write(self.fd, data)

    def read(self, size: int = 64) -> bytes:
        if not self.is_open:
            return b""
        rlist, _, _ = select.select([self.fd], [], [], self.timeout)
        if not rlist:
            return b""
        try:
            return os.read(self.fd, size)
        except BlockingIOError:
            return b""

    def close(self):
        if self.is_open:
            self.is_open = False
            try:
                os.close(self.fd)
            except OSError:
                pass


# ==============================================================================
# C30DDriver 主驱动类
# ==============================================================================

class C30DDriver:
    """
    WHEELTEC R1 4WD + C30D 下位机驱动（带安全看门狗 + 后台遥测解析 + 高拟真仿真）。
    """

    def __init__(
        self,
        mode: str = "sim",
        port: str = "auto",
        baud: Optional[int] = None,
        watchdog_s: float = DEFAULT_WATCHDOG_S,
    ):
        mode = str(mode or "sim").strip().lower()
        if mode not in ("sim", "app", "ros"):
            raise ValueError(f"不支持的驱动模式: {mode}（可选: sim | app | ros）")

        self.mode = mode
        self.requested_port = port or "auto"
        self.baud = int(baud) if baud else (DEFAULT_ROS_BAUD if mode == "ros" else (DEFAULT_APP_BAUD if mode == "app" else 0))
        self.watchdog_s = max(0.3, float(watchdog_s))

        self._lock = threading.Lock()
        self._running = True
        self._ser = None
        self.serial_port = "sim" if mode == "sim" else ""
        self.serial_backend = "sim" if mode == "sim" else "disconnected"
        self.connected = mode == "sim"
        self.last_error = ""
        self.hint = ""

        # 当前运动状态与看门狗
        self.current_cmd = "STOP"
        self._is_moving = False
        self._last_motion_ts = time.monotonic()
        self._watchdog_tripped = False
        self._speed_level = 3  # APP 模式档位参考 1..5

        # 目标速度（用于 sim 物理积分 & 统一状态展示）
        self._target_vx_mps = 0.0
        self._target_vy_mps = 0.0
        self._target_vz_rads = 0.0

        # 实时遥测数据
        self.wheel_left_mms: int = 0
        self.wheel_right_mms: int = 0
        self.vx_mps: float = 0.0
        self.vz_rads: float = 0.0
        self.battery_v: float = 12.44 if mode == "sim" else 0.0
        self.battery_pct: Optional[int] = 94 if mode == "sim" else None
        self.motor_enabled: bool = True
        self.roll_deg: float = 0.0
        self.pitch_deg: float = 0.0
        self.yaw_deg: float = 0.0
        self.rx_packets: int = 0
        self.tx_packets: int = 0
        self._last_rx_ts: float = 0.0
        self._sim_t0: float = time.monotonic()

        if self.mode != "sim":
            self._open_serial()

        # 启动安全看门狗线程
        self._wd_thread = threading.Thread(target=self._watchdog_loop, name="c30d-watchdog", daemon=True)
        self._wd_thread.start()

        # 启动后台 RX 解析线程（或 sim 物理仿真线程）
        self._rx_thread = threading.Thread(
            target=self._sim_loop if self.mode == "sim" else self._rx_loop,
            name="c30d-telemetry",
            daemon=True,
        )
        self._rx_thread.start()

    # ---- 串口连接 ----

    def _resolve_port(self) -> str:
        if self.requested_port and self.requested_port != "auto":
            return self.requested_port
        ports = discover_serial_ports()
        return ports[0] if ports else ""

    def _open_serial(self):
        target = self._resolve_port()
        if not target:
            self.connected = False
            self.serial_port = ""
            self.serial_backend = "disconnected"
            self.last_error = "未发现可用串口（/dev/ttyUSB*, /dev/ttyACM*, /dev/ttyCH*, /dev/ttyS*, /dev/rfcomm0）"
            self.hint = "请检查 USB-TTL 接线或蓝牙 rfcomm0 绑定，或使用 --driver sim 演练"
            return

        self.serial_port = target
        try:
            if HAS_PYSERIAL:
                self._ser = serial.Serial(port=target, baudrate=self.baud, timeout=0.05)
                self.serial_backend = "pyserial"
                self.connected = True
                self.last_error = ""
                self.hint = "连接就绪：请确认 C30D 左上角红色电机使能开关拨至 ON (OLED 显示 O N)"
            elif HAS_TERMIOS:
                self._ser = PosixSerialPort(port=target, baudrate=self.baud, timeout=0.05)
                self.serial_backend = "posix-termios"
                self.connected = True
                self.last_error = ""
                self.hint = "已启用 POSIX 原生串口回退（建议安装完整依赖: pip3 install pyserial）"
            else:
                self.connected = False
                self.serial_backend = "disconnected"
                self.last_error = "缺少 pyserial 且当前平台不支持 POSIX termios"
                self.hint = "请执行: pip3 install pyserial"
        except Exception as e:
            self.connected = False
            self._ser = None
            self.serial_backend = "disconnected"
            self.last_error = f"打开串口 {target} @ {self.baud} 失败: {e}"
            self.hint = "若提示 Permission denied，请执行 sudo usermod -aG dialout $USER 后重新登录，或安装 pip3 install pyserial"

    def _tx_bytes_unlocked(self, payload: bytes) -> bool:
        self.tx_packets += 1
        if self.mode == "sim":
            return True
        if not self._ser or not self.connected:
            return False
        try:
            self._ser.write(payload)
            return True
        except Exception as e:
            self.last_error = f"串口写入异常: {e}"
            return False

    # ---- 运动控制 API ----

    def _send_motion(self, label: str, app_action: str, vx_mps: float, vz_rads: float, vy_mps: float = 0.0):
        with self._lock:
            self.current_cmd = label
            self._target_vx_mps = vx_mps
            self._target_vy_mps = vy_mps
            self._target_vz_rads = vz_rads
            is_stop = (app_action == "stop" and abs(vx_mps) < 1e-4 and abs(vy_mps) < 1e-4 and abs(vz_rads) < 1e-4)
            self._is_moving = not is_stop
            if self._is_moving:
                self._last_motion_ts = time.monotonic()
                self._watchdog_tripped = False

            if self.mode == "app":
                self._tx_bytes_unlocked(encode_app_cmd(app_action))
            elif self.mode == "ros":
                self._tx_bytes_unlocked(encode_ros_tx(vx_mps, vy_mps, vz_rads))
            else:
                # sim 模式下也计数
                self.tx_packets += 1

    def forward(self, speed: float = 0.55):
        spd = max(0.1, min(1.0, float(speed)))
        self._send_motion(f"FORWARD({spd:.2f})", "forward", vx_mps=spd * 0.65, vz_rads=0.0)

    def backward(self, speed: float = 0.45):
        spd = max(0.1, min(1.0, float(speed)))
        self._send_motion(f"BACKWARD({spd:.2f})", "backward", vx_mps=-spd * 0.55, vz_rads=0.0)

    def turn_left(self, speed: float = 0.45):
        spd = max(0.1, min(1.0, float(speed)))
        self._send_motion(f"LEFT({spd:.2f})", "turn_left", vx_mps=0.0, vz_rads=spd * 2.2)

    def turn_right(self, speed: float = 0.45):
        spd = max(0.1, min(1.0, float(speed)))
        self._send_motion(f"RIGHT({spd:.2f})", "turn_right", vx_mps=0.0, vz_rads=-spd * 2.2)

    def front_left(self, speed: float = 0.5):
        spd = max(0.1, min(1.0, float(speed)))
        self._send_motion(f"FRONT_LEFT({spd:.2f})", "front_left", vx_mps=spd * 0.55, vz_rads=spd * 1.1)

    def front_right(self, speed: float = 0.5):
        spd = max(0.1, min(1.0, float(speed)))
        self._send_motion(f"FRONT_RIGHT({spd:.2f})", "front_right", vx_mps=spd * 0.55, vz_rads=-spd * 1.1)

    def stop(self):
        self._send_motion("STOP", "stop", vx_mps=0.0, vz_rads=0.0, vy_mps=0.0)

    def speed_up(self):
        with self._lock:
            self._speed_level = min(5, self._speed_level + 1)
            self.current_cmd = f"SPEED_UP(L{self._speed_level})"
            if self.mode == "app":
                self._tx_bytes_unlocked(encode_app_cmd("speed_up"))
            else:
                self.tx_packets += 1

    def speed_down(self):
        with self._lock:
            self._speed_level = max(1, self._speed_level - 1)
            self.current_cmd = f"SPEED_DOWN(L{self._speed_level})"
            if self.mode == "app":
                self._tx_bytes_unlocked(encode_app_cmd("speed_down"))
            else:
                self.tx_packets += 1

    def set_velocity(self, vx_mps: float, vz_rads: float, vy_mps: float = 0.0):
        """
        统一速度接口：
          - ROS 模式直接发送精确 11 字节 (vx mm/s, vy mm/s, vz mrad/s)
          - APP 模式自动映射到最接近的 8 向 / 刹停 1 字节指令
          - SIM 模式精确驱动物理模型
        """
        vx = max(-1.2, min(1.2, float(vx_mps)))
        vy = max(-1.2, min(1.2, float(vy_mps)))
        vz = max(-3.5, min(3.5, float(vz_rads)))

        if abs(vx) < 0.03 and abs(vz) < 0.08:
            app_action = "stop"
            label = "STOP"
        elif vx >= 0.03:
            if vz > 0.25:
                app_action = "front_left"
            elif vz < -0.25:
                app_action = "front_right"
            else:
                app_action = "forward"
            label = f"VEL(vx={vx:.2f},vz={vz:.2f})"
        elif vx <= -0.03:
            if vz > 0.25:
                app_action = "back_left"
            elif vz < -0.25:
                app_action = "back_right"
            else:
                app_action = "backward"
            label = f"VEL(vx={vx:.2f},vz={vz:.2f})"
        else:
            app_action = "turn_left" if vz > 0 else "turn_right"
            label = f"VEL(vx=0.00,vz={vz:.2f})"

        self._send_motion(label, app_action, vx_mps=vx, vz_rads=vz, vy_mps=vy)

    # ---- 安全看门狗 ----

    def _watchdog_loop(self):
        while self._running:
            time.sleep(0.1)
            should_stop = False
            with self._lock:
                if self._is_moving and (time.monotonic() - self._last_motion_ts) > self.watchdog_s:
                    should_stop = True
                    self._is_moving = False
                    self._watchdog_tripped = True
                    self.current_cmd = "WATCHDOG_STOP"
                    self._target_vx_mps = 0.0
                    self._target_vy_mps = 0.0
                    self._target_vz_rads = 0.0
                    if self.mode == "app":
                        self._tx_bytes_unlocked(encode_app_cmd("stop"))
                    elif self.mode == "ros":
                        self._tx_bytes_unlocked(encode_ros_tx(0.0, 0.0, 0.0))
                    else:
                        self.tx_packets += 1
            if should_stop:
                # 防止单字节丢包，串口模式下 20ms 后补发一次 STOP
                if self.mode in ("app", "ros"):
                    time.sleep(0.02)
                    with self._lock:
                        if not self._is_moving:
                            if self.mode == "app":
                                self._tx_bytes_unlocked(encode_app_cmd("stop"))
                            elif self.mode == "ros":
                                self._tx_bytes_unlocked(encode_ros_tx(0.0, 0.0, 0.0))

    # ---- 后台遥测解析线程 ----

    def _rx_loop(self):
        text_buf = ""
        bin_buf = bytearray()
        last_imu_ts = time.monotonic()

        while self._running:
            if not self._ser or not self.connected:
                time.sleep(0.25)
                continue
            try:
                chunk = self._ser.read(128)
            except Exception as e:
                with self._lock:
                    self.last_error = f"串口读取异常: {e}"
                time.sleep(0.2)
                continue

            if not chunk:
                continue

            if self.mode == "app":
                text_buf += chunk.decode("ascii", errors="ignore")
                if len(text_buf) > 2048:
                    text_buf = text_buf[-512:]
                while True:
                    m = _APP_FRAME_RE.search(text_buf)
                    if not m:
                        break
                    parsed = parse_app_frame(m.group(0))
                    text_buf = text_buf[m.end():]
                    if parsed:
                        self._apply_telemetry(parsed)
            elif self.mode == "ros":
                bin_buf.extend(chunk)
                if len(bin_buf) > 2048:
                    del bin_buf[:-256]
                while len(bin_buf) >= ROS_RX_LEN:
                    idx = bin_buf.find(bytes([ROS_FRAME_HEADER]))
                    if idx < 0:
                        bin_buf.clear()
                        break
                    if idx > 0:
                        del bin_buf[:idx]
                    if len(bin_buf) < ROS_RX_LEN:
                        break
                    candidate = bytes(bin_buf[:ROS_RX_LEN])
                    parsed = parse_ros_rx(candidate)
                    if parsed:
                        del bin_buf[:ROS_RX_LEN]
                        now = time.monotonic()
                        dt = max(0.0, min(0.5, now - last_imu_ts))
                        last_imu_ts = now
                        parsed["dt"] = dt
                        self._apply_telemetry(parsed)
                    else:
                        # 帧头误匹配，丢弃首字节继续滑窗同步
                        del bin_buf[:1]

    def _apply_telemetry(self, data: dict):
        with self._lock:
            self.rx_packets += 1
            self._last_rx_ts = time.monotonic()
            kind = data.get("kind")

            if kind == "A":
                self.wheel_left_mms = int(data["wheel_left_mms"])
                self.wheel_right_mms = int(data["wheel_right_mms"])
                self.vx_mps = round((self.wheel_left_mms + self.wheel_right_mms) / 2000.0, 3)
                self.vz_rads = round((self.wheel_right_mms - self.wheel_left_mms) / (R1_TRACK_WIDTH_M * 1000.0), 3)
                if data.get("battery_v", 0.0) > 0:
                    self.battery_v = float(data["battery_v"])
                if data.get("battery_pct") is not None:
                    self.battery_pct = int(data["battery_pct"])
                self.pitch_deg = float(data["pitch_deg"])
            elif kind == "B":
                self.roll_deg = float(data["roll_deg"])
                self.pitch_deg = float(data["pitch_deg"])
                self.yaw_deg = float(data["yaw_deg"])
            elif kind == "ROS":
                self.wheel_left_mms = int(data["wheel_left_mms"])
                self.wheel_right_mms = int(data["wheel_right_mms"])
                self.vx_mps = float(data["vx_mps"])
                self.vz_rads = float(data["vz_rads"])
                self.motor_enabled = bool(data["motor_enabled"])
                if data.get("battery_v", 0.0) > 0:
                    self.battery_v = float(data["battery_v"])
                    self.battery_pct = int(
                        max(0, min(100, round((self.battery_v - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0)))
                    )
                self.roll_deg = float(data["roll_deg"])
                self.pitch_deg = float(data["pitch_deg"])
                dt = float(data.get("dt", 0.0))
                if dt > 0:
                    self.yaw_deg = round(((self.yaw_deg + math.degrees(self.vz_rads * dt) + 180.0) % 360.0) - 180.0, 2)

    # ---- SIM 模式高拟真物理仿真线程 ----

    def _sim_loop(self):
        dt = 0.05
        cur_left = 0.0
        cur_right = 0.0
        yaw = 0.0

        while self._running:
            time.sleep(dt)
            t = time.monotonic() - self._sim_t0
            with self._lock:
                half_track = R1_TRACK_WIDTH_M / 2.0
                tgt_left = (self._target_vx_mps - self._target_vz_rads * half_track) * 1000.0
                tgt_right = (self._target_vx_mps + self._target_vz_rads * half_track) * 1000.0

                # 一阶电机响应惯性（接近 MG310 1:30 减速电机）
                alpha = 0.28
                prev_avg = (cur_left + cur_right) / 2.0
                cur_left += (tgt_left - cur_left) * alpha
                cur_right += (tgt_right - cur_right) * alpha
                if abs(tgt_left) < 1.0 and abs(cur_left) < 3.0:
                    cur_left = 0.0
                if abs(tgt_right) < 1.0 and abs(cur_right) < 3.0:
                    cur_right = 0.0

                # 运动时叠加细微编码器读数波动
                jitter_l = math.sin(t * 17.3) * 3.5 if abs(cur_left) > 8.0 else 0.0
                jitter_r = math.cos(t * 19.1) * 3.5 if abs(cur_right) > 8.0 else 0.0
                self.wheel_left_mms = int(round(cur_left + jitter_l))
                self.wheel_right_mms = int(round(cur_right + jitter_r))

                avg_mms = (cur_left + cur_right) / 2.0
                self.vx_mps = round(avg_mms / 1000.0, 3)
                self.vz_rads = round((cur_right - cur_left) / (R1_TRACK_WIDTH_M * 1000.0), 3)

                yaw = ((yaw + math.degrees(self.vz_rads * dt) + 180.0) % 360.0) - 180.0
                self.yaw_deg = round(yaw, 2)

                # 加减速轻微抬头/点头姿态 + 轻微路面微倾
                accel_mms = (avg_mms - prev_avg) / dt
                pitch = max(-3.2, min(3.2, -accel_mms * 0.0018 + math.sin(t * 1.4) * 0.25))
                roll = math.sin(t * 2.1) * (0.45 if self._is_moving else 0.12)
                self.pitch_deg = round(pitch, 2)
                self.roll_deg = round(roll, 2)

                # 模拟 12.35V ~ 12.48V 满电锂电池，带负载轻微压降
                load_ratio = min(1.0, (abs(cur_left) + abs(cur_right)) / 900.0)
                ripple = math.sin(t * 0.35) * 0.02
                self.battery_v = round(max(12.35, min(12.48, 12.46 - load_ratio * 0.08 + ripple)), 2)
                self.battery_pct = int(
                    max(0, min(100, round((self.battery_v - BATTERY_CUTOFF_V) / (BATTERY_FULL_V - BATTERY_CUTOFF_V) * 100.0)))
                )
                self.rx_packets += 1
                self._last_rx_ts = time.monotonic()

    # ---- 遥测导出 & 资源回收 ----

    def telemetry(self) -> dict:
        with self._lock:
            low_battery = (self.battery_v > 0.0 and self.battery_v < BATTERY_WARN_V)
            last_rx_age = round(time.monotonic() - self._last_rx_ts, 2) if self._last_rx_ts > 0 else None
            return {
                "driver_mode": self.mode,
                "serial_port": self.serial_port or ("sim" if self.mode == "sim" else "unconnected"),
                "baud": self.baud,
                "connected": self.connected,
                "serial_backend": self.serial_backend,
                "motor_cmd": self.current_cmd,
                "motor_enabled": self.motor_enabled,
                "wheel_left_mms": self.wheel_left_mms,
                "wheel_right_mms": self.wheel_right_mms,
                "vx_mps": self.vx_mps,
                "vz_rads": self.vz_rads,
                "battery_v": self.battery_v,
                "battery_pct": self.battery_pct,
                "low_battery": low_battery,
                "roll_deg": self.roll_deg,
                "pitch_deg": self.pitch_deg,
                "yaw_deg": self.yaw_deg,
                "rx_packets": self.rx_packets,
                "tx_packets": self.tx_packets,
                "watchdog_tripped": self._watchdog_tripped,
                "last_rx_age_s": last_rx_age,
                "last_error": self.last_error,
                "hint": self.hint,
            }

    def close(self):
        """安全刹停并释放串口与后台线程。"""
        try:
            self.stop()
        except Exception:
            pass
        self._running = False
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
            self.connected = False
