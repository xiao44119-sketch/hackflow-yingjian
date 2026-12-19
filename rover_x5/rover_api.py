#!/usr/bin/env python3
"""
小猫 MOSS· 具身悬赏战车 — 地瓜 RDK X5 车端控制服务端
集成 WHEELTEC R1/C30D 双协议下位机驱动 (APP 9600bps / ROS 115200bps / SIM) + 多策略视觉追踪器。

快速启动示例：
  1. 零硬件仿真联调：
     python3 rover_api.py --host 0.0.0.0 --port 8000 --driver sim --tracker sim
  2. 真机 UART2 APP 协议（9600bps 零刷机）+ 主办方挂绳颜色追踪：
     python3 rover_api.py --host 0.0.0.0 --port 8000 --driver app --serial-port auto --tracker badge_color
  3. 真机 UART3 ROS 协议（115200bps 精准速度闭环）+ 照片人脸比对：
     python3 rover_api.py --host 0.0.0.0 --port 8000 --driver ros --serial-port /dev/ttyUSB0 --tracker face_photo
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from c30d_driver import C30DDriver  # noqa: E402
from vision_tracker import TrackResult, VALID_TRACKER_MODES, VisionTracker  # noqa: E402

TARGET_PHOTO_PATH = os.path.join(BASE_DIR, "target_ref.jpg")


class RoverController:
    """战车状态机 + C30D 下位机闭环控制 + X5 视觉追踪调度。"""

    def __init__(
        self,
        driver_mode: str = "sim",
        serial_port: str = "auto",
        baud: Optional[int] = None,
        tracker_mode: str = "sim",
        camera_index: int = 0,
        badge_preset: str = "orange",
    ):
        self.lock = threading.Lock()
        self.driver = C30DDriver(mode=driver_mode, port=serial_port, baud=baud)
        self.tracker = VisionTracker(
            mode=tracker_mode,
            camera_index=camera_index,
            ref_photo_path=TARGET_PHOTO_PATH,
            badge_preset=badge_preset,
        )

        self.state = "idle"  # idle | searching | locked | approaching | arrived | stopped
        self.bounty_id = ""
        self.target_name = "待分配目标"
        self.target_class = "person"
        self.target_note = ""
        self.confidence = 0.0
        self.bearing_deg = 0
        self.distance_m = 3.5
        self.target_cx = 0.5
        self.target_area_ratio = 0.0

        self.search_started_at = 0.0
        self.capture_elapsed_s = 0.0
        self.peak_speed_mms = 0
        self._last_seen_target_ts = 0.0
        self._manual_seq = 0
        self.updated_at = time.time()
        self.logs = []
        self._running = True

        self._append_log(
            f"RDK X5 车端就绪 | 驱动={self.driver.mode.upper()}({self.driver.serial_port}) | 视觉={self.tracker.mode}"
        )
        self._sync_hud_unlocked()
        self._worker = threading.Thread(target=self._loop, name="rover-control-loop", daemon=True)
        self._worker.start()

    @property
    def sim_mode(self) -> bool:
        return self.driver.mode == "sim" and self.tracker.mode == "sim"

    def _append_log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.logs.append(f"[{ts}] {msg}")
        if len(self.logs) > 40:
            self.logs = self.logs[-40:]

    def _sync_hud_unlocked(self):
        tele = self.driver.telemetry()
        self.tracker.update_hud_meta(
            state=self.state,
            target_name=self.target_name,
            driver_mode=tele["driver_mode"],
            battery_v=tele["battery_v"],
            wheel_left_mms=tele["wheel_left_mms"],
            wheel_right_mms=tele["wheel_right_mms"],
            bearing_deg=self.bearing_deg,
            distance_m=self.distance_m,
        )

    def reconfigure(self, payload: dict) -> dict:
        """热切换 tracker_mode / driver_mode / serial_port / 胸牌颜色 HSV 配置。"""
        with self.lock:
            new_tracker = payload.get("tracker_mode")
            badge_preset = payload.get("badge_preset")
            hsv_lower = payload.get("hsv_lower")
            hsv_upper = payload.get("hsv_upper")
            if new_tracker is not None or badge_preset is not None or hsv_lower is not None or hsv_upper is not None:
                if new_tracker is not None and str(new_tracker).lower() not in VALID_TRACKER_MODES:
                    return {"ok": False, "error": f"invalid tracker_mode: {new_tracker}"}
                self.tracker.configure(
                    mode=new_tracker,
                    badge_preset=badge_preset,
                    hsv_lower=hsv_lower,
                    hsv_upper=hsv_upper,
                )
                self._append_log(f"视觉策略已切换：{self.tracker.mode}（胸牌预设={self.tracker.badge_preset}）")

            new_driver = payload.get("driver_mode")
            new_port = payload.get("serial_port")
            new_baud = payload.get("baud")
            if new_driver is not None or new_port is not None or new_baud is not None:
                drv_mode = str(new_driver or self.driver.mode).strip().lower()
                if drv_mode not in ("sim", "app", "ros"):
                    return {"ok": False, "error": f"invalid driver_mode: {drv_mode}"}
                port = str(new_port or self.driver.requested_port or "auto")
                baud_val = int(new_baud) if new_baud else None
                old = self.driver
                old.close()
                self.driver = C30DDriver(mode=drv_mode, port=port, baud=baud_val)
                self._append_log(
                    f"底盘驱动已切换：{self.driver.mode.upper()} @ {self.driver.serial_port} (connected={self.driver.connected})"
                )

            self.updated_at = time.time()
            self._sync_hud_unlocked()
            return self.snapshot_unlocked()

    def dispatch_task(self, payload: dict) -> dict:
        action = str(payload.get("action", "find")).strip().lower()
        target_name = str(payload.get("target_name") or payload.get("target") or "HackFlows 主办方").strip()
        target_class = str(payload.get("target_class") or "person").strip()
        target_note = str(payload.get("target_note") or "").strip()
        bounty_id = str(payload.get("bounty_id") or f"BNT-{int(time.time()) % 10000:04d}")

        with self.lock:
            self.updated_at = time.time()
            if action == "stop":
                self.state = "stopped"
                self.driver.stop()
                self._append_log("收到急停指令：C30D 电机已切断")
                self._sync_hud_unlocked()
                return self.snapshot_unlocked()

            if action == "celebrate":
                self.state = "arrived"
                self.driver.turn_left(0.4)
                self._append_log(f"目标 {self.target_name} 捕获庆祝旋转")
                self._sync_hud_unlocked()

                def _end_celebrate():
                    time.sleep(0.9)
                    with self.lock:
                        if self.state == "arrived":
                            self.driver.stop()

                threading.Thread(target=_end_celebrate, daemon=True).start()
                return self.snapshot_unlocked()

            self.bounty_id = bounty_id
            self.target_name = target_name
            self.target_class = target_class
            self.target_note = target_note
            self.state = "searching"
            self.confidence = 0.12
            self.bearing_deg = -45
            self.distance_m = 3.4
            self.target_cx = 0.25
            self.target_area_ratio = 0.02
            self.search_started_at = time.time()
            self.capture_elapsed_s = 0.0
            self.peak_speed_mms = 0
            self._last_seen_target_ts = 0.0
            self.driver.turn_right(0.35)
            self._append_log(
                f"悬赏派单 [{bounty_id}]：开始 360° 搜寻「{target_name}」({target_class} · {self.tracker.mode})"
            )
            self._sync_hud_unlocked()
            return self.snapshot_unlocked()

    def manual_drive(self, cmd: str, duration_ms: int = 500, vx_mps: Optional[float] = None, vz_rads: Optional[float] = None) -> dict:
        cmd = str(cmd or "stop").strip().lower()
        duration_ms = max(100, min(3000, int(duration_ms or 500)))
        with self.lock:
            self.updated_at = time.time()
            self._manual_seq += 1
            seq = self._manual_seq

            if vx_mps is not None or vz_rads is not None:
                vx = float(vx_mps or 0.0)
                vz = float(vz_rads or 0.0)
                self.driver.set_velocity(vx, vz)
                self._append_log(f"手动速度指令：vx={vx:.2f}m/s, vz={vz:.2f}rad/s ({duration_ms}ms)")
            elif cmd == "forward":
                self.driver.forward(0.55)
                self._append_log(f"手动遥控：FORWARD ({duration_ms}ms)")
            elif cmd == "backward":
                self.driver.backward(0.45)
                self._append_log(f"手动遥控：BACKWARD ({duration_ms}ms)")
            elif cmd in ("left", "turn_left"):
                self.driver.turn_left(0.45)
                self._append_log(f"手动遥控：LEFT ({duration_ms}ms)")
            elif cmd in ("right", "turn_right"):
                self.driver.turn_right(0.45)
                self._append_log(f"手动遥控：RIGHT ({duration_ms}ms)")
            elif cmd == "speed_up":
                self.driver.speed_up()
                self._append_log("手动调速：SPEED_UP (0x58)")
                self._sync_hud_unlocked()
                return self.snapshot_unlocked()
            elif cmd == "speed_down":
                self.driver.speed_down()
                self._append_log("手动调速：SPEED_DOWN (0x59)")
                self._sync_hud_unlocked()
                return self.snapshot_unlocked()
            else:
                self.driver.stop()
                self.state = "stopped"
                self._append_log("手动急停 (STOP)")
                self._sync_hud_unlocked()
                return self.snapshot_unlocked()

            self._sync_hud_unlocked()

        def _auto_stop():
            time.sleep(duration_ms / 1000.0)
            with self.lock:
                if self._manual_seq == seq and self.state not in ("searching", "locked", "approaching"):
                    self.driver.stop()
                    self._sync_hud_unlocked()

        threading.Thread(target=_auto_stop, daemon=True).start()
        return self.snapshot()

    def save_target_photo(self, target_name: str, image_b64: str) -> dict:
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
        raw = base64.b64decode(image_b64)
        with open(TARGET_PHOTO_PATH, "wb") as f:
            f.write(raw)
        loaded = self.tracker.reload_reference()
        with self.lock:
            if target_name:
                self.target_name = target_name
            self.updated_at = time.time()
            self._append_log(
                f"已同步目标参考照片 target_ref.jpg（{max(1, len(raw)//1024)}KB · {self.target_name} · 特征={'已提取' if loaded else '待OpenCV'}）"
            )
            self._sync_hud_unlocked()
            return self.snapshot_unlocked()

    def force_state(self, new_state: str) -> dict:
        with self.lock:
            self.state = new_state
            self.updated_at = time.time()
            if new_state == "arrived":
                self.confidence = 0.97
                self.bearing_deg = 0
                self.distance_m = 0.45
                self.target_cx = 0.5
                self.target_area_ratio = 0.28
                if self.search_started_at > 0:
                    self.capture_elapsed_s = round(time.time() - self.search_started_at, 2)
                self.driver.stop()
                self._append_log(f"已抵达「{self.target_name}」面前并安全刹停！")
            elif new_state == "locked":
                self.confidence = 0.88
                self.bearing_deg = 6
                self.distance_m = 1.6
                self.target_cx = 0.55
                self.target_area_ratio = 0.11
                self.driver.forward(0.50)
                self._append_log(f"视觉锁定「{self.target_name}」，开始逼近！")
            elif new_state == "stopped":
                self.driver.stop()
                self._append_log("强制刹停")
            self._sync_hud_unlocked()
            return self.snapshot_unlocked()

    # ---- 主闭环控制线程 (10Hz) ----

    def _real_vision_step_unlocked(self):
        """真机视觉闭环（10Hz）：调用 VisionTracker 并根据 cx / area_ratio 控制 C30D。"""
        res = self.tracker.step()
        found, cx, area_ratio, conf = res
        now = time.time()
        self.target_cx = cx
        self.target_area_ratio = area_ratio

        if found:
            self._last_seen_target_ts = now
            self.confidence = conf
            self.bearing_deg = int(round((cx - 0.5) * 62.0))
            self.distance_m = round(max(0.35, min(4.5, 0.44 / math.sqrt(max(area_ratio, 0.008)))), 2)

            if area_ratio >= 0.24:
                self.state = "arrived"
                self.capture_elapsed_s = round(now - self.search_started_at, 2) if self.search_started_at > 0 else 0.0
                self.driver.stop()
                self._append_log(
                    f"目标「{self.target_name}」已视觉贴近 ({self.distance_m}m, 置信度 {int(conf*100)}%) 并安全刹停！"
                )
            elif cx < 0.38:
                if self.state == "searching":
                    self._append_log(f"视觉捕获「{self.target_name}」，左转居中校准")
                self.state = "locked"
                self.driver.turn_left(0.38)
            elif cx > 0.62:
                if self.state == "searching":
                    self._append_log(f"视觉捕获「{self.target_name}」，右转居中校准")
                self.state = "locked"
                self.driver.turn_right(0.38)
            else:
                if self.state != "approaching":
                    self._append_log(f"航向对正「{self.target_name}」，直线逼近中...")
                self.state = "approaching"
                approach_spd = 0.50 if area_ratio < 0.12 else 0.35
                self.driver.forward(approach_spd)
        else:
            # 短暂丢帧防抖（0.6s 内先维持当前姿态，避免画面一闪就原地打转）
            if self._last_seen_target_ts > 0 and (now - self._last_seen_target_ts) < 0.6:
                self.driver.stop()
            else:
                self.state = "searching"
                self.confidence = max(0.05, round(self.confidence * 0.85, 2))
                self.driver.turn_right(0.32)

    def _sim_progression_step_unlocked(self):
        """仿真状态机推进（同时真实驱动 C30D 物理仿真/看门狗与 HUD 画面）。"""
        elapsed = time.time() - self.search_started_at
        self.capture_elapsed_s = round(elapsed, 2)
        if elapsed < 3.5:
            self.state = "searching"
            self.bearing_deg = int(math.sin(elapsed * 2.2) * 58)
            self.confidence = round(0.15 + elapsed * 0.12, 2)
            self.distance_m = round(3.4 - elapsed * 0.15, 2)
            self.target_cx = round(0.5 + self.bearing_deg / 120.0, 3)
            self.target_area_ratio = 0.03
            self.driver.turn_right(0.35)
            sim_res = TrackResult(False, self.target_cx, self.target_area_ratio, self.confidence)
        elif elapsed < 5.5:
            if self.state != "locked":
                self._append_log(f"视觉特征命中「{self.target_name}」！置信度 86%，校准航向")
            self.state = "locked"
            self.bearing_deg = int((5.5 - elapsed) * 8)
            self.confidence = round(0.84 + (elapsed - 3.5) * 0.04, 2)
            self.distance_m = round(2.5 - (elapsed - 3.5) * 0.45, 2)
            self.target_cx = round(0.5 + self.bearing_deg / 100.0, 3)
            self.target_area_ratio = round(0.08 + (elapsed - 3.5) * 0.03, 4)
            self.driver.forward(0.52)
            sim_res = TrackResult(True, self.target_cx, self.target_area_ratio, self.confidence)
        elif elapsed < 8.5:
            if self.state != "approaching":
                self._append_log(f"直线逼近「{self.target_name}」中...")
            self.state = "approaching"
            self.bearing_deg = int(math.sin(elapsed * 4.0) * 3)
            self.confidence = round(0.91 + (elapsed - 5.5) * 0.02, 2)
            self.distance_m = round(max(0.45, 1.6 - (elapsed - 5.5) * 0.38), 2)
            self.target_cx = round(0.5 + self.bearing_deg / 100.0, 3)
            self.target_area_ratio = round(0.14 + (elapsed - 5.5) * 0.04, 4)
            self.driver.forward(0.42)
            sim_res = TrackResult(True, self.target_cx, self.target_area_ratio, self.confidence)
        else:
            self.state = "arrived"
            self.bearing_deg = 0
            self.confidence = 0.97
            self.distance_m = 0.45
            self.target_cx = 0.5
            self.target_area_ratio = 0.28
            self.driver.stop()
            self._append_log(f"目标「{self.target_name}」已捕获并安全刹停（用时 {self.capture_elapsed_s:.2f}s）！")
            sim_res = TrackResult(True, 0.5, 0.28, 0.97)

        self.tracker.step(sim_override=sim_res)

    def _loop(self):
        while self._running:
            time.sleep(0.10)
            with self.lock:
                tele = self.driver.telemetry()
                cur_peak = max(abs(tele["wheel_left_mms"]), abs(tele["wheel_right_mms"]))
                if cur_peak > self.peak_speed_mms:
                    self.peak_speed_mms = cur_peak

                if self.state in ("searching", "locked", "approaching"):
                    if self.search_started_at > 0:
                        self.capture_elapsed_s = round(time.time() - self.search_started_at, 2)
                    if self.tracker.mode == "sim":
                        self._sim_progression_step_unlocked()
                    else:
                        self._real_vision_step_unlocked()
                    self.updated_at = time.time()
                self._sync_hud_unlocked()

    def snapshot_unlocked(self) -> dict:
        tele = self.driver.telemetry()
        vstat = self.tracker.status()
        return {
            "ok": True,
            "board": "RDK-X5",
            "sim_mode": self.sim_mode,
            "state": self.state,
            "bounty_id": self.bounty_id,
            "target_name": self.target_name,
            "target_class": self.target_class,
            "target_note": self.target_note,
            "has_reference_photo": os.path.exists(TARGET_PHOTO_PATH),
            "confidence": self.confidence,
            "bearing_deg": self.bearing_deg,
            "distance_m": self.distance_m,
            "target_cx": self.target_cx,
            "target_area_ratio": self.target_area_ratio,
            "capture_elapsed_s": self.capture_elapsed_s,
            "peak_speed_mms": self.peak_speed_mms,
            "motor_cmd": tele["motor_cmd"],
            # ---- C30D 完整遥测字段 ----
            "battery_v": tele["battery_v"],
            "battery_pct": tele["battery_pct"],
            "low_battery": tele["low_battery"],
            "motor_enabled": tele["motor_enabled"],
            "wheel_left_mms": tele["wheel_left_mms"],
            "wheel_right_mms": tele["wheel_right_mms"],
            "vx_mps": tele["vx_mps"],
            "vz_rads": tele["vz_rads"],
            "pitch_deg": tele["pitch_deg"],
            "roll_deg": tele["roll_deg"],
            "yaw_deg": tele["yaw_deg"],
            "driver_mode": tele["driver_mode"],
            "serial_port": tele["serial_port"],
            "serial_connected": tele["connected"],
            "serial_backend": tele["serial_backend"],
            "rx_packets": tele["rx_packets"],
            "watchdog_tripped": tele["watchdog_tripped"],
            # ---- 视觉追踪状态 ----
            "tracker_mode": vstat["tracker_mode"],
            "opencv_available": vstat["opencv_available"],
            "camera_ok": vstat["camera_ok"],
            "updated_at": round(self.updated_at, 2),
            "logs": self.logs[-12:],
        }

    def snapshot(self) -> dict:
        with self.lock:
            return self.snapshot_unlocked()

    def get_camera_snapshot(self):
        return self.tracker.get_snapshot()

    def close(self):
        self._running = False
        self.driver.close()
        self.tracker.close()


def make_handler(ctrl: RoverController):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Private-Network", "true")

        def _json(self, code: int, data: dict):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/health":
                snap = ctrl.snapshot()
                return self._json(
                    200,
                    {
                        "ok": True,
                        "board": "RDK-X5",
                        "sim_mode": snap["sim_mode"],
                        "driver_mode": snap["driver_mode"],
                        "serial_port": snap["serial_port"],
                        "tracker_mode": snap["tracker_mode"],
                        "battery_v": snap["battery_v"],
                        "low_battery": snap["low_battery"],
                    },
                )
            if path == "/status":
                return self._json(200, ctrl.snapshot())
            if path == "/snapshot.jpg":
                raw, mime = ctrl.get_camera_snapshot()
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            return self._json(404, {"ok": False, "error": "not_found"})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            try:
                body = self._read_body()
            except Exception as e:
                return self._json(400, {"ok": False, "error": f"bad_json: {e}"})

            if path == "/task":
                return self._json(200, ctrl.dispatch_task(body))
            if path == "/manual":
                return self._json(
                    200,
                    ctrl.manual_drive(
                        body.get("cmd", "stop"),
                        body.get("duration_ms", 500),
                        vx_mps=body.get("vx_mps"),
                        vz_rads=body.get("vz_rads"),
                    ),
                )
            if path == "/target_photo":
                b64 = body.get("image_base64", "")
                if not b64:
                    return self._json(400, {"ok": False, "error": "missing image_base64"})
                return self._json(200, ctrl.save_target_photo(body.get("target_name", ""), b64))
            if path == "/config":
                res = ctrl.reconfigure(body)
                return self._json(200 if res.get("ok", True) else 400, res)
            if path == "/sim_step":
                return self._json(200, ctrl.force_state(body.get("state", "arrived")))
            return self._json(404, {"ok": False, "error": "not_found"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="小猫 MOSS悬赏战车 — 地瓜 RDK X5 + C30D 车端 API")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--driver", choices=["sim", "app", "ros"], default="sim", help="C30D 底盘驱动模式")
    parser.add_argument("--serial-port", default="auto", help="串口设备路径（auto 自动扫描）")
    parser.add_argument("--baud", type=int, default=0, help="可选波特率覆盖（默认 app=9600, ros=115200）")
    parser.add_argument(
        "--tracker",
        choices=list(VALID_TRACKER_MODES),
        default="sim",
        help="视觉目标追踪策略",
    )
    parser.add_argument("--camera-index", type=int, default=0, help="摄像头索引（默认 0）")
    parser.add_argument("--badge-preset", default="orange", help="badge_color 预设颜色（orange/amber/cyan/green/magenta/red）")
    parser.add_argument("--real", action="store_true", help="兼容旧参数：等同 --driver app --tracker badge_color")
    args = parser.parse_args()

    driver_mode = args.driver
    tracker_mode = args.tracker
    if args.real:
        if driver_mode == "sim":
            driver_mode = "app"
        if tracker_mode == "sim":
            tracker_mode = "badge_color"

    ctrl = RoverController(
        driver_mode=driver_mode,
        serial_port=args.serial_port,
        baud=args.baud or None,
        tracker_mode=tracker_mode,
        camera_index=args.camera_index,
        badge_preset=args.badge_preset,
    )
    server = ThreadingHTTPServer((args.host, args.port), make_handler(ctrl))
    snap = ctrl.snapshot()
    print(
        f"[RDK-X5 Rover] http://{args.host}:{args.port} | driver={snap['driver_mode']} ({snap['serial_port']}) "
        f"| tracker={snap['tracker_mode']} | batt={snap['battery_v']}V"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        ctrl.close()
        server.server_close()


if __name__ == "__main__":
    main()
