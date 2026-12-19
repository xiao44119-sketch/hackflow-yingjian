#!/usr/bin/env python3
"""
小猫 MOSS· 具身悬赏指挥舱 — 局域网中枢桥接服务 (零依赖 · Python3 标准库)

功能：
1. 静态托管 `../web/` 于 `/` 以及 `../pitch-deck/` 于 `/pitch/`（`/pitch` 自动重定向至 `/pitch/`）；
2. 接收松果 CAM (O5 Harness) 发来的 `tools.custom.http` POST 指令：
   - POST /o5/dispatch_rover    : 语音下达悬赏目标 → 转发给地瓜 X5 并联动 3D 大屏
   - POST /o5/control_core      : 语音控制 3D 小猫 MOSS神经球光谱/展开度/雷达模式
   - POST /o5/target_locked     : 松果摄像头看到目标时汇报锁定 → 大屏切换凯旋锁定特效 & 自动落盘实验记录
3. 完整中继 WHEELTEC R1/C30D 全量硬件遥测（电池电压/低压告警、左右轮编码器 mm/s、IMU 姿态角、驱动/视觉模式），
   并代理 `GET /api/rover/snapshot.jpg` 实时视觉 HUD 画面（离线时内置高拟真 C30D 物理与雷达回退）；
4. 内置 `experiment_runs[]` 科学实验日志（IgNobel 论文与路演数据面板数据源），支持自动记录与 `POST /api/experiment/record`；
5. 完整开启 CORS + `Access-Control-Allow-Private-Network: true`，兼容 TokenDance HTTPS 托管页面联调本机局域网硬件。
"""

from __future__ import annotations

import argparse
import html
import json
import math
import mimetypes
import os
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "web"))
PITCH_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "pitch-deck"))

# TokenDance 官方应用归因绑定（仅公开标识，不含任何私钥）
TOKENDANCE_APP_ID = "01MA657SZZ0HA2ZH0X05TFC4X1"
TOKENDANCE_APP_NAME = "c"
TOKENDANCE_APP_URL = f"https://tokendance.space/apps/{TOKENDANCE_APP_ID}"
TOKENDANCE_GATEWAY = "https://tokendance.space/gateway"
TOKENDANCE_PORTAL = "https://tokendance.space/portal/api/v1"


def mask_key(key: str) -> str:
    k = (key or "").strip()
    if len(k) <= 10:
        return "****" if k else ""
    return f"{k[:6]}...{k[-4:]}"


def tokendance_upstream(
    url: str,
    method: str = "GET",
    payload: Optional[dict] = None,
    api_key: str = "",
    app_url: str = TOKENDANCE_APP_URL,
    timeout: float = 20.0,
) -> Tuple[int, dict, str, dict]:
    """向 TokenDance 平台发请求，完整保留 HTTP 状态码、正文与 TokenDance-Recovery-Action 恢复头。"""
    headers = {}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if app_url and "/gateway/" in url:
        headers["X-App-URL"] = app_url
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_text = resp.read().decode("utf-8", errors="replace")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            try:
                parsed = json.loads(raw_text)
            except Exception:
                parsed = {"text": raw_text}
            return resp.status, parsed, raw_text, resp_headers
    except urllib.error.HTTPError as e:
        raw_text = e.read().decode("utf-8", errors="replace") if e.fp else str(e)
        resp_headers = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        try:
            parsed = json.loads(raw_text)
        except Exception:
            parsed = {"error": raw_text}
        return int(e.code), parsed, raw_text, resp_headers


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url: str, method: str = "GET", payload: Optional[dict] = None, timeout: float = 2.0):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with DIRECT_OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_raw(url: str, timeout: float = 1.8) -> Tuple[bytes, str]:
    req = urllib.request.Request(url, method="GET")
    with DIRECT_OPENER.open(req, timeout=timeout) as resp:
        ctype = resp.headers.get("Content-Type", "image/jpeg")
        return resp.read(), ctype


def render_fallback_hud_svg(rover: dict) -> bytes:
    """当未连接 X5 或 X5 暂不可达时，由桥接枢纽生成战术 HUD 占位图供 /api/rover/snapshot.jpg 返回 200。"""
    now = time.time()
    state = html.escape(str(rover.get("state", "idle")).upper())
    target = html.escape(str(rover.get("target_name", "HackFlows 主办方")))
    driver = html.escape(str(rover.get("driver_mode", "sim")).upper())
    tracker = html.escape(str(rover.get("tracker_mode", "sim")).upper())
    batt = float(rover.get("battery_v", 12.42) or 0.0)
    wl = int(rover.get("wheel_left_mms", 0) or 0)
    wr = int(rover.get("wheel_right_mms", 0) or 0)
    bearing = int(rover.get("bearing_deg", 0) or 0)
    dist = float(rover.get("distance_m", 3.2) or 0.0)
    conf = int(round(float(rover.get("confidence", 0.0) or 0.0) * 100))

    accent = "#ffb848"
    if state == "SEARCHING":
        accent = "#38e8ff"
    elif state in ("LOCKED", "APPROACHING"):
        accent = "#ff4d45"
    elif state == "ARRIVED":
        accent = "#34d399"

    sweep_rad = math.radians((now * 110.0) % 360.0)
    sx = 320 + math.cos(sweep_rad) * 128
    sy = 186 + math.sin(sweep_rad) * 128
    batt_color = "#ff4d45" if (0 < batt < 10.5) else "#34d399"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
  <rect width="640" height="360" fill="#060913"/>
  <g stroke="rgba(56,232,255,0.14)" stroke-width="1" fill="none">
    <line x1="0" y1="186" x2="640" y2="186"/>
    <line x1="320" y1="36" x2="320" y2="332"/>
    <circle cx="320" cy="186" r="44"/>
    <circle cx="320" cy="186" r="88"/>
    <circle cx="320" cy="186" r="132"/>
  </g>
  <line x1="320" y1="186" x2="{sx:.1f}" y2="{sy:.1f}" stroke="{accent}" stroke-width="2.2" stroke-opacity="0.75"/>
  <rect x="12" y="10" width="616" height="28" rx="6" fill="rgba(10,16,28,0.88)" stroke="rgba(255,184,72,0.35)"/>
  <text x="22" y="29" fill="#ffe0a3" font-family="monospace" font-size="12" font-weight="bold">BRIDGE HUD // DRV:{driver} TRK:{tracker} STATE:{state}</text>
  <text x="515" y="29" fill="{batt_color}" font-family="monospace" font-size="12" font-weight="bold">BATT {batt:.2f}V</text>
  <rect x="12" y="322" width="616" height="28" rx="6" fill="rgba(10,16,28,0.88)" stroke="rgba(56,232,255,0.30)"/>
  <text x="22" y="340" fill="#eef4ff" font-family="sans-serif" font-size="12">TARGET: {target}  |  CONF:{conf}%  BRG:{bearing:+d}deg  DIST:{dist:.2f}m</text>
  <text x="455" y="340" fill="#38e8ff" font-family="monospace" font-size="11">ENC L:{wl:+d} R:{wr:+d} mm/s</text>
</svg>"""
    return svg.encode("utf-8")


class JarvisHubState:
    def __init__(self, x5_url: str = "", pineacam_vision_url: str = ""):
        self.lock = threading.Lock()
        self.x5_url = x5_url.rstrip("/")
        self.pineacam_vision_url = (pineacam_vision_url or os.environ.get("PINEACAM_VISION_URL", "http://192.168.79.164:8090")).rstrip("/")
        self.x5_online = False
        self.pineacam_last_seen = 0.0
        self._running = True

        # 3D 全息核心视觉状态
        self.core = {
            "spectrum": "amber",   # amber | cyan | crimson
            "expand": 0.25,        # 0.0 ~ 1.0
            "radar_active": False,
            "lock_flash": False,
            "voice_line": "小猫 MOSS具身悬赏指挥舱在线。随时可上传主办方照片或语音下发追踪任务。",
        }

        # 车端状态（含完整 WHEELTEC C30D 硬件遥测字段）
        self.rover = {
            "board": "SIM-ROVER",
            "sim_mode": True,
            "state": "idle",
            "bounty_id": "",
            "target_name": "HackFlows 主办方",
            "target_class": "person",
            "target_note": "主舞台评委席 / 工作人员胸牌",
            "has_reference_photo": False,
            "confidence": 0.0,
            "bearing_deg": 0,
            "distance_m": 3.2,
            "motor_cmd": "STOP",
            # C30D 电池、编码器与 IMU 遥测
            "battery_v": 12.44,
            "battery_pct": 94,
            "low_battery": False,
            "motor_enabled": True,
            "wheel_left_mms": 0,
            "wheel_right_mms": 0,
            "vx_mps": 0.0,
            "vz_rads": 0.0,
            "pitch_deg": 0.0,
            "roll_deg": 0.0,
            "yaw_deg": 0.0,
            "driver_mode": "sim",
            "serial_port": "sim",
            "serial_connected": True,
            "tracker_mode": "sim",
            "rx_packets": 0,
            "watchdog_tripped": False,
            "capture_elapsed_s": 0.0,
            "peak_speed_mms": 0,
            "updated_at": time.time(),
            "logs": ["[系统] 桥接枢纽启动完成，WHEELTEC C30D 遥测通道就绪"],
        }

        self.sim_started_at = 0.0
        self._sim_t0 = time.monotonic()
        self._current_bounty_cost_yuan = 0.0024
        self._recorded_bounty_ids = set()

        # 科学实验记录（供路演统计）
        self.experiment_runs = []
        self._exp_seq = 0

        # TokenDance OAuth 会话密钥（严格仅驻留本机服务进程内存，不写磁盘、不写 localStorage！）
        self.td_api_key = os.environ.get("TOKENDANCE_API_KEY", "").strip()
        self.td_app_url = TOKENDANCE_APP_URL
        self.vision_last_result = {}

        self.event_seq = 0
        self.events = []

        self._poll_thread = threading.Thread(target=self._poll_loop, name="bridge-poll", daemon=True)
        self._poll_thread.start()

    def push_event(self, source: str, kind: str, message: str, extra: Optional[dict] = None):
        self.event_seq += 1
        item = {
            "seq": self.event_seq,
            "ts": time.strftime("%H:%M:%S"),
            "source": source,
            "kind": kind,
            "message": message,
            "extra": extra or {},
        }
        self.events.append(item)
        if len(self.events) > 50:
            self.events = self.events[-50:]
        return item

    def _compute_experiment_summary_unlocked(self) -> dict:
        total = len(self.experiment_runs)
        if total == 0:
            return {
                "total_runs": 0,
                "captured_runs": 0,
                "success_rate": 0.0,
                "avg_duration_s": 0.0,
                "avg_confidence": 0.0,
                "peak_speed_mms": 0,
                "total_cost_yuan": 0.0,
            }
        captured = sum(1 for r in self.experiment_runs if r.get("outcome") == "captured")
        avg_dur = sum(float(r.get("duration_s", 0.0)) for r in self.experiment_runs) / total
        avg_conf = sum(float(r.get("confidence", 0.0)) for r in self.experiment_runs) / total
        max_spd = max(int(r.get("peak_speed_mms", 0)) for r in self.experiment_runs)
        total_cost = sum(float(r.get("tokenpay_cost_yuan", 0.0)) for r in self.experiment_runs)
        return {
            "total_runs": total,
            "captured_runs": captured,
            "success_rate": round(captured / total, 3),
            "avg_duration_s": round(avg_dur, 2),
            "avg_confidence": round(avg_conf, 3),
            "peak_speed_mms": max_spd,
            "total_cost_yuan": round(total_cost, 6),
        }

    def record_experiment_unlocked(self, payload: dict) -> dict:
        self._exp_seq += 1
        run_id = str(payload.get("run_id") or f"EXP-{self._exp_seq:03d}")
        bounty_id = str(payload.get("bounty_id") or self.rover.get("bounty_id") or f"HF-{self._exp_seq:04d}")
        target = str(payload.get("target") or payload.get("target_name") or self.rover.get("target_name") or "HackFlows 主办方").strip()

        def _f(key, default):
            val = payload.get(key)
            if val is None:
                return default
            try:
                return float(val)
            except (TypeError, ValueError):
                return default

        duration_s = round(_f("duration_s", float(self.rover.get("capture_elapsed_s") or 0.0)), 2)
        peak_speed_mms = int(round(_f("peak_speed_mms", float(self.rover.get("peak_speed_mms") or 0))))
        confidence = round(max(0.0, min(1.0, _f("confidence", float(self.rover.get("confidence") or 0.95)))), 3)
        cost_yuan = round(_f("tokenpay_cost_yuan", self._current_bounty_cost_yuan), 6)
        battery_v = round(_f("battery_v", float(self.rover.get("battery_v") or 12.4)), 2)

        entry = {
            "run_id": run_id,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "bounty_id": bounty_id,
            "target": target,
            "target_class": str(payload.get("target_class") or self.rover.get("target_class") or "person"),
            "driver_mode": str(payload.get("driver_mode") or self.rover.get("driver_mode") or "sim"),
            "tracker_mode": str(payload.get("tracker_mode") or self.rover.get("tracker_mode") or "sim"),
            "duration_s": duration_s,
            "peak_speed_mms": peak_speed_mms,
            "confidence": confidence,
            "battery_v": battery_v,
            "tokenpay_cost_yuan": cost_yuan,
            "outcome": str(payload.get("outcome") or "captured"),
            "note": str(payload.get("note") or "").strip(),
        }
        self.experiment_runs.append(entry)
        if len(self.experiment_runs) > 100:
            self.experiment_runs = self.experiment_runs[-100:]
        if bounty_id:
            self._recorded_bounty_ids.add(bounty_id)
        self.push_event(
            "LAB",
            "experiment",
            f"记录实验 {run_id}: 目标「{target}」耗时 {duration_s}s / 峰值 {peak_speed_mms}mm/s / ¥{cost_yuan:.4f}",
        )
        return entry

    def record_experiment(self, payload: dict) -> dict:
        with self.lock:
            entry = self.record_experiment_unlocked(payload)
            return {
                "ok": True,
                "run": entry,
                "experiment_runs": list(self.experiment_runs),
                "experiment_summary": self._compute_experiment_summary_unlocked(),
            }

    def set_x5_url(self, url: str):
        with self.lock:
            self.x5_url = (url or "").strip().rstrip("/")
            self.x5_online = False
            self.push_event("SYSTEM", "config", f"已设置地瓜 X5 地址：{self.x5_url or '内置仿真模式'}")

    def configure_rover(self, payload: dict) -> dict:
        with self.lock:
            x5_url = self.x5_url
        if x5_url:
            try:
                snap = http_json(f"{x5_url}/config", method="POST", payload=payload, timeout=2.5)
                with self.lock:
                    self.x5_online = True
                    self.rover.update(snap)
                    self.push_event(
                        "WEB",
                        "config",
                        f"已更新 X5 参数：driver={self.rover.get('driver_mode')} tracker={self.rover.get('tracker_mode')}",
                    )
                    return {"ok": True, "forwarded_to_x5": True, "rover": dict(self.rover)}
            except Exception as e:
                return {"ok": False, "forwarded_to_x5": False, "error": str(e)}

        with self.lock:
            if payload.get("tracker_mode"):
                self.rover["tracker_mode"] = str(payload["tracker_mode"])
            if payload.get("driver_mode"):
                self.rover["driver_mode"] = str(payload["driver_mode"])
            self.push_event("WEB", "config", f"本地仿真参数更新：tracker={self.rover['tracker_mode']}")
            return {"ok": True, "forwarded_to_x5": False, "rover": dict(self.rover)}

    def dispatch_bounty(self, payload: dict, source: str = "WEB"):
        target_name = str(payload.get("target_name") or payload.get("target") or "HackFlows 主办方").strip()
        target_class = str(payload.get("target_class") or "person").strip()
        target_note = str(payload.get("target_note") or "").strip()
        action = str(payload.get("action") or "find").strip().lower()
        bounty_id = str(payload.get("bounty_id") or f"HF-{int(time.time()) % 10000:04d}")
        if payload.get("tokenpay_cost_yuan") is not None:
            try:
                self._current_bounty_cost_yuan = float(payload["tokenpay_cost_yuan"])
            except (TypeError, ValueError):
                pass

        forward_ok = False
        x5_snapshot = None
        with self.lock:
            x5_url = self.x5_url

        if x5_url:
            try:
                x5_snapshot = http_json(
                    f"{x5_url}/task",
                    method="POST",
                    payload={
                        "action": action,
                        "target_name": target_name,
                        "target_class": target_class,
                        "target_note": target_note,
                        "bounty_id": bounty_id,
                    },
                    timeout=2.0,
                )
                forward_ok = True
            except Exception as e:
                with self.lock:
                    self.x5_online = False
                    self.push_event("BRIDGE", "warn", f"转发地瓜 X5 失败（切换内置演练态）：{e}")

        with self.lock:
            if source == "PINEACAM":
                self.pineacam_last_seen = time.time()

            if forward_ok and isinstance(x5_snapshot, dict):
                self.x5_online = True
                self.rover.update(x5_snapshot)
            else:
                self.rover["board"] = "SIM-ROVER"
                self.rover["sim_mode"] = True
                self.rover["driver_mode"] = "sim"
                if action == "stop":
                    self.rover["state"] = "stopped"
                    self.rover["motor_cmd"] = "STOP"
                    self.rover["wheel_left_mms"] = 0
                    self.rover["wheel_right_mms"] = 0
                    self.rover["vx_mps"] = 0.0
                    self.rover["vz_rads"] = 0.0
                else:
                    self.rover["state"] = "searching"
                    self.rover["bounty_id"] = bounty_id
                    self.rover["target_name"] = target_name
                    self.rover["target_class"] = target_class
                    self.rover["target_note"] = target_note
                    self.rover["confidence"] = 0.16
                    self.rover["bearing_deg"] = -42
                    self.rover["distance_m"] = 3.2
                    self.rover["motor_cmd"] = "RIGHT(0.35)"
                    self.rover["wheel_left_mms"] = 145
                    self.rover["wheel_right_mms"] = -145
                    self.rover["capture_elapsed_s"] = 0.0
                    self.rover["peak_speed_mms"] = 145
                    self.sim_started_at = time.time()

            if action == "stop":
                self.core["spectrum"] = "amber"
                self.core["expand"] = 0.2
                self.core["radar_active"] = False
                self.core["lock_flash"] = False
                self.core["voice_line"] = "战车已紧急刹停，待命。"
                self.push_event(source, "stop", "已下发紧急刹停指令")
            else:
                self.core["spectrum"] = "cyan"
                self.core["expand"] = 0.72
                self.core["radar_active"] = True
                self.core["lock_flash"] = False
                self.core["voice_line"] = f"悬赏令 [{bounty_id}] 已激活！战车开始全向搜寻「{target_name}」。"
                self.push_event(source, "dispatch", f"下发寻物悬赏：{target_name} ({target_class})", {"bounty_id": bounty_id})

            return {
                "ok": True,
                "forwarded_to_x5": forward_ok,
                "bounty_id": bounty_id,
                "spoken_reply": f"收到，悬赏任务已下达，正在搜寻{target_name}。" if action != "stop" else "收到，战车已刹停。",
                "rover": dict(self.rover),
                "core": dict(self.core),
            }

    def upload_target_photo(self, payload: dict):
        target_name = str(payload.get("target_name") or "HackFlows 主办方").strip()
        image_b64 = str(payload.get("image_base64") or "")
        forwarded = False
        with self.lock:
            x5_url = self.x5_url
        if x5_url and image_b64:
            try:
                http_json(
                    f"{x5_url}/target_photo",
                    method="POST",
                    payload={"target_name": target_name, "image_base64": image_b64},
                    timeout=3.0,
                )
                forwarded = True
            except Exception:
                forwarded = False
        with self.lock:
            self.rover["target_name"] = target_name
            self.rover["has_reference_photo"] = bool(image_b64)
            self.push_event("WEB", "photo", f"已装填目标照片：{target_name}（{'已推送至 X5' if forwarded else '已就绪待联车'}）")
            return {"ok": True, "forwarded_to_x5": forwarded}

    def control_core(self, payload: dict, source: str = "PINEACAM"):
        with self.lock:
            if source == "PINEACAM":
                self.pineacam_last_seen = time.time()
            if "spectrum" in payload and payload["spectrum"] in ("amber", "cyan", "crimson"):
                self.core["spectrum"] = payload["spectrum"]
            if "expand" in payload:
                try:
                    self.core["expand"] = max(0.0, min(1.0, float(payload["expand"])))
                except (TypeError, ValueError):
                    pass
            if "radar_active" in payload:
                self.core["radar_active"] = bool(payload["radar_active"])
            if "voice_line" in payload and payload["voice_line"]:
                self.core["voice_line"] = str(payload["voice_line"])
            self.push_event(source, "core", f"切换全息核：{self.core['spectrum']} / 展开 {int(self.core['expand']*100)}%")
            return {"ok": True, "spoken_reply": "收到，全息核心形态已同步。", "core": dict(self.core)}

    def report_target_locked(self, payload: dict, source: str = "PINEACAM"):
        target_name = str(payload.get("target_name") or self.rover.get("target_name") or "目标主办方")
        note = str(payload.get("note") or "松果视觉实时确认命中目标！")
        with self.lock:
            x5_url = self.x5_url
        if x5_url:
            try:
                http_json(f"{x5_url}/sim_step", method="POST", payload={"state": "arrived"}, timeout=1.5)
            except Exception:
                pass
        with self.lock:
            if source == "PINEACAM":
                self.pineacam_last_seen = time.time()
            self.rover["state"] = "arrived"
            self.rover["confidence"] = 0.98
            self.rover["distance_m"] = 0.45
            self.rover["motor_cmd"] = "STOP"
            self.rover["wheel_left_mms"] = 0
            self.rover["wheel_right_mms"] = 0
            if self.sim_started_at > 0 and not self.rover.get("capture_elapsed_s"):
                self.rover["capture_elapsed_s"] = round(time.time() - self.sim_started_at, 2)
            self.core["spectrum"] = "crimson"
            self.core["expand"] = 0.92
            self.core["radar_active"] = False
            self.core["lock_flash"] = True
            self.core["voice_line"] = f"目标「{target_name}」已锁定！{note}"
            self.push_event(source, "locked", f"视觉锁定目标：{target_name} — {note}")

            bounty_id = str(self.rover.get("bounty_id") or "")
            if bounty_id and bounty_id not in self._recorded_bounty_ids:
                self.record_experiment_unlocked({"target": target_name, "note": note, "outcome": "captured"})

            return {
                "ok": True,
                "spoken_reply": f"已同步指挥舱，目标{target_name}锁定成功！",
                "rover": dict(self.rover),
                "core": dict(self.core),
            }

    def manual_drive(self, payload: dict):
        cmd = str(payload.get("cmd") or "stop").strip().lower()
        duration_ms = int(payload.get("duration_ms") or 500)
        req_payload = {"cmd": cmd, "duration_ms": duration_ms}
        if payload.get("vx_mps") is not None:
            req_payload["vx_mps"] = payload["vx_mps"]
        if payload.get("vz_rads") is not None:
            req_payload["vz_rads"] = payload["vz_rads"]

        forwarded = False
        with self.lock:
            x5_url = self.x5_url
        if x5_url:
            try:
                snap = http_json(f"{x5_url}/manual", method="POST", payload=req_payload, timeout=2.0)
                with self.lock:
                    self.x5_online = True
                    self.rover.update(snap)
                forwarded = True
            except Exception:
                forwarded = False
        with self.lock:
            if not forwarded:
                if payload.get("vx_mps") is not None or payload.get("vz_rads") is not None:
                    vx = float(payload.get("vx_mps") or 0.0)
                    vz = float(payload.get("vz_rads") or 0.0)
                    wl = int(round((vx - vz * 0.0875) * 1000.0))
                    wr = int(round((vx + vz * 0.0875) * 1000.0))
                    self.rover["vx_mps"] = round(vx, 3)
                    self.rover["vz_rads"] = round(vz, 3)
                    self.rover["wheel_left_mms"] = wl
                    self.rover["wheel_right_mms"] = wr
                    self.rover["motor_cmd"] = f"JOY({vx:+.2f},{vz:+.2f})" if (abs(vx) > 0.01 or abs(vz) > 0.01) else "STOP"
                    if abs(vx) < 0.01 and abs(vz) < 0.01:
                        self.rover["state"] = "stopped"
                else:
                    self.rover["motor_cmd"] = cmd.upper()
                    if cmd == "forward":
                        self.rover["wheel_left_mms"], self.rover["wheel_right_mms"] = 340, 340
                    elif cmd == "backward":
                        self.rover["wheel_left_mms"], self.rover["wheel_right_mms"] = -260, -260
                    elif cmd in ("left", "turn_left"):
                        self.rover["wheel_left_mms"], self.rover["wheel_right_mms"] = -180, 180
                    elif cmd in ("right", "turn_right"):
                        self.rover["wheel_left_mms"], self.rover["wheel_right_mms"] = 180, -180
                    elif cmd == "stop":
                        self.rover["state"] = "stopped"
                        self.rover["wheel_left_mms"], self.rover["wheel_right_mms"] = 0, 0
            self.push_event("WEB", "manual", f"遥控底盘：{self.rover.get('motor_cmd', cmd.upper())}")
            return {"ok": True, "forwarded_to_x5": forwarded, "rover": dict(self.rover)}

    def fpv_control(self, action: str, payload: Optional[dict] = None) -> Tuple[int, dict]:
        with self.lock:
            vurl = self.pineacam_vision_url
        if not vurl:
            return 400, {"ok": False, "error": "未配置松果视觉服务地址"}
        try:
            endpoint = f"{vurl}/health" if action == "status" else f"{vurl}/fpv/{action}"
            method = "GET" if action == "status" else "POST"
            req = urllib.request.Request(
                endpoint,
                data=(json.dumps(payload or {}, ensure_ascii=False).encode("utf-8") if method == "POST" else None),
                method=method,
                headers={"Content-Type": "application/json"} if method == "POST" else {},
            )
            with DIRECT_OPENER.open(req, timeout=10.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return 200, data
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") if e.fp else str(e)
            try:
                return int(e.code), json.loads(raw)
            except Exception:
                return int(e.code), {"ok": False, "error": raw}
        except Exception as e:
            return 502, {"ok": False, "error": f"松果 FPV 暂不可达：{e}"}

    def get_fpv_frame(self) -> Tuple[bytes, str, str]:
        """优先返回松果内存盘 FPV 前视帧；未开启或 O5 占用时自动回退地瓜 X5 车头实况帧！"""
        with self.lock:
            vurl = self.pineacam_vision_url
        if vurl:
            try:
                raw, mime = http_raw(f"{vurl}/fpv/frame.jpg", timeout=0.9)
                if raw and len(raw) > 200:
                    return raw, mime, "pineacam"
            except Exception:
                pass
        raw, mime = self.get_rover_snapshot_image()
        return raw, mime, "rover"

    def get_rover_snapshot_image(self) -> Tuple[bytes, str]:
        with self.lock:
            x5_url = self.x5_url
        if x5_url:
            try:
                return http_raw(f"{x5_url}/snapshot.jpg", timeout=1.6)
            except Exception:
                pass
        with self.lock:
            rover_copy = dict(self.rover)
        return render_fallback_hud_svg(rover_copy), "image/svg+xml"

    def _poll_loop(self):
        while self._running:
            time.sleep(0.35)
            with self.lock:
                x5_url = self.x5_url
            if x5_url:
                try:
                    snap = http_json(f"{x5_url}/status", method="GET", timeout=1.2)
                    with self.lock:
                        prev_state = self.rover.get("state")
                        self.x5_online = True
                        self.rover.update(snap)
                        self._sync_core_with_rover_unlocked(prev_state)
                    continue
                except Exception:
                    with self.lock:
                        self.x5_online = False

            # 未连真机 X5 时推进内置 C30D 高拟真物理仿真
            with self.lock:
                t = time.monotonic() - self._sim_t0
                state = self.rover.get("state")
                self.rover["rx_packets"] = int(self.rover.get("rx_packets", 0)) + 1
                self.rover["driver_mode"] = "sim"
                self.rover["serial_port"] = "sim"

                if state not in ("searching", "locked", "approaching"):
                    self.rover["battery_v"] = round(12.44 + math.sin(t * 0.4) * 0.02, 2)
                    self.rover["low_battery"] = self.rover["battery_v"] < 10.5
                    self.rover["pitch_deg"] = round(math.sin(t * 1.1) * 0.2, 2)
                    self.rover["roll_deg"] = round(math.cos(t * 1.3) * 0.15, 2)
                    continue

                elapsed = time.time() - self.sim_started_at
                self.rover["capture_elapsed_s"] = round(elapsed, 2)
                prev_state = state
                if elapsed < 3.5:
                    self.rover["state"] = "searching"
                    self.rover["bearing_deg"] = int(math.sin(elapsed * 2.1) * 55)
                    self.rover["confidence"] = round(0.18 + elapsed * 0.14, 2)
                    self.rover["distance_m"] = round(3.2 - elapsed * 0.12, 2)
                    self.rover["motor_cmd"] = "RIGHT(0.35)"
                    wl, wr = 152, -148
                    pitch = 0.35
                elif elapsed < 5.5:
                    self.rover["state"] = "locked"
                    self.rover["bearing_deg"] = int((5.5 - elapsed) * 7)
                    self.rover["confidence"] = round(0.85 + (elapsed - 3.5) * 0.04, 2)
                    self.rover["distance_m"] = round(2.3 - (elapsed - 3.5) * 0.4, 2)
                    self.rover["motor_cmd"] = "FORWARD(0.55)"
                    wl, wr = 356, 362
                    pitch = -1.25
                elif elapsed < 8.2:
                    self.rover["state"] = "approaching"
                    self.rover["bearing_deg"] = int(math.sin(elapsed * 3.8) * 3)
                    self.rover["confidence"] = round(0.92 + (elapsed - 5.5) * 0.02, 2)
                    self.rover["distance_m"] = round(max(0.45, 1.5 - (elapsed - 5.5) * 0.38), 2)
                    self.rover["motor_cmd"] = "FORWARD(0.42)"
                    wl, wr = 278, 282
                    pitch = -0.65
                else:
                    self.rover["state"] = "arrived"
                    self.rover["bearing_deg"] = 0
                    self.rover["confidence"] = 0.98
                    self.rover["distance_m"] = 0.45
                    self.rover["motor_cmd"] = "STOP"
                    wl, wr = 0, 0
                    pitch = 0.9

                self.rover["wheel_left_mms"] = wl
                self.rover["wheel_right_mms"] = wr
                self.rover["vx_mps"] = round((wl + wr) / 2000.0, 3)
                self.rover["vz_rads"] = round((wr - wl) / 175.0, 3)
                self.rover["peak_speed_mms"] = max(int(self.rover.get("peak_speed_mms", 0)), abs(wl), abs(wr))
                self.rover["pitch_deg"] = round(pitch + math.sin(t * 2.0) * 0.15, 2)
                self.rover["roll_deg"] = round(math.sin(t * 2.6) * 0.35, 2)
                self.rover["yaw_deg"] = round(((self.rover.get("yaw_deg", 0.0) + self.rover["vz_rads"] * 20.0 + 180.0) % 360.0) - 180.0, 2)
                load = min(1.0, (abs(wl) + abs(wr)) / 800.0)
                self.rover["battery_v"] = round(12.45 - load * 0.07 + math.sin(t * 0.5) * 0.01, 2)
                self.rover["low_battery"] = self.rover["battery_v"] < 10.5
                self.rover["updated_at"] = time.time()
                self._sync_core_with_rover_unlocked(prev_state)

    def _sync_core_with_rover_unlocked(self, prev_state: str):
        cur = self.rover.get("state")
        name = self.rover.get("target_name", "目标")
        if cur != prev_state:
            if cur == "locked":
                self.core["spectrum"] = "crimson"
                self.core["expand"] = 0.85
                self.core["voice_line"] = f"视觉锁定「{name}」，正在规划路线逼近！"
                self.push_event("ROVER", "locked", f"地瓜 X5 视觉锁定「{name}」")
            elif cur == "arrived":
                self.core["spectrum"] = "amber"
                self.core["expand"] = 0.95
                self.core["radar_active"] = False
                self.core["lock_flash"] = True
                self.core["voice_line"] = f"悬赏任务完成！战车已抵达「{name}」面前并安全刹停！"
                self.push_event("ROVER", "arrived", f"战车已抵达「{name}」面前，悬赏达成！")
                bounty_id = str(self.rover.get("bounty_id") or "")
                if bounty_id and bounty_id not in self._recorded_bounty_ids:
                    self.record_experiment_unlocked({"target": name, "outcome": "captured", "note": "自动闭环捕获"})

    def snapshot(self) -> dict:
        with self.lock:
            pinea_online = (time.time() - self.pineacam_last_seen) < 120 if self.pineacam_last_seen > 0 else False
            return {
                "ok": True,
                "lan_ip": get_lan_ip(),
                "x5_url": self.x5_url,
                "x5_online": self.x5_online,
                "pineacam_vision_url": self.pineacam_vision_url,
                "vision_last_result": dict(self.vision_last_result),
                "pineacam_online": pinea_online,
                "pineacam_last_seen": round(self.pineacam_last_seen, 2),
                "core": dict(self.core),
                "rover": dict(self.rover),
                "events": self.events[-15:],
                "experiment_runs": list(self.experiment_runs),
                "experiment_summary": self._compute_experiment_summary_unlocked(),
            }

    def tokenpay_status(self) -> dict:
        with self.lock:
            k = self.td_api_key
            return {
                "ok": True,
                "authorized": bool(k),
                "app_id": TOKENDANCE_APP_ID,
                "key_name": TOKENDANCE_APP_NAME,
                "app_url": self.td_app_url,
                "key_masked": mask_key(k),
            }

    def tokenpay_exchange(self, payload: dict) -> Tuple[int, dict]:
        code = str(payload.get("code") or "").strip()
        verifier = str(payload.get("code_verifier") or "").strip()
        method = str(payload.get("code_challenge_method") or "S256").strip()
        if not code:
            return 400, {"ok": False, "error": "缺少 OAuth 授权码 code"}
        req_body = {"code": code}
        if verifier:
            req_body["code_verifier"] = verifier
            req_body["code_challenge_method"] = method
        try:
            status, data, raw, _ = tokendance_upstream(
                f"{TOKENDANCE_PORTAL}/auth/keys",
                method="POST",
                payload=req_body,
                timeout=15.0,
            )
        except Exception as e:
            return 502, {"ok": False, "error": f"连接 TokenDance 授权服务失败：{e}"}
        if status >= 400 or not isinstance(data, dict) or not data.get("key"):
            msg = data.get("message") or data.get("error") or raw[:160]
            return status if status >= 400 else 502, {"ok": False, "error": f"换取 API Key 失败 ({status})：{msg}"}
        new_key = str(data["key"]).strip()
        with self.lock:
            self.td_api_key = new_key
            self.push_event("TOKENPAY", "auth", f"PKCE OAuth 授权完成，密钥已在服务端安全托管 ({mask_key(new_key)})")
            return 200, {
                "ok": True,
                "authorized": True,
                "app_id": TOKENDANCE_APP_ID,
                "app_url": self.td_app_url,
                "key_masked": mask_key(new_key),
            }

    def tokenpay_set_key(self, payload: dict) -> dict:
        key = str(payload.get("api_key") or "").strip()
        app_url = str(payload.get("app_url") or TOKENDANCE_APP_URL).strip() or TOKENDANCE_APP_URL
        with self.lock:
            self.td_api_key = key
            self.td_app_url = app_url
            return {
                "ok": True,
                "authorized": bool(key),
                "app_url": self.td_app_url,
                "key_masked": mask_key(key),
            }

    def tokenpay_logout(self) -> dict:
        with self.lock:
            self.td_api_key = ""
            return {"ok": True, "authorized": False, "app_url": self.td_app_url}

    def tokenpay_chat(self, payload: dict) -> Tuple[int, dict]:
        with self.lock:
            key = self.td_api_key
            app_url = self.td_app_url
        if not key:
            return 401, {
                "ok": False,
                "recovery_action": "reauthorize_api_key",
                "error": "尚未完成 TokenDance OAuth 授权",
            }
        try:
            status, data, raw, resp_headers = tokendance_upstream(
                f"{TOKENDANCE_GATEWAY}/v1/chat/completions",
                method="POST",
                payload=payload,
                api_key=key,
                app_url=app_url,
                timeout=30.0,
            )
        except Exception as e:
            return 502, {"ok": False, "error": f"TokenDance 网关网络异常：{e}"}

        recovery = (resp_headers.get("tokendance-recovery-action") or "").strip()
        if status >= 400:
            if not recovery:
                if status == 402:
                    recovery = "top_up_balance"
                elif status == 401:
                    recovery = "reauthorize_api_key"
            if recovery == "reauthorize_api_key":
                with self.lock:
                    self.td_api_key = ""
            err_msg = ""
            if isinstance(data, dict):
                eobj = data.get("error")
                if isinstance(eobj, dict):
                    err_msg = str(eobj.get("message") or "")
                elif eobj:
                    err_msg = str(eobj)
                else:
                    err_msg = str(data.get("message") or "")
            return status, {
                "ok": False,
                "status": status,
                "recovery_action": recovery,
                "error": err_msg or f"TokenDance 网关返回 HTTP {status}",
            }
        return 200, {"ok": True, "data": data, "app_url": app_url}

    def tokenpay_portal_proxy(self, endpoint: str, method: str = "GET", payload: Optional[dict] = None) -> Tuple[int, dict]:
        with self.lock:
            key = self.td_api_key
        if not key:
            return 401, {
                "ok": False,
                "recovery_action": "reauthorize_api_key",
                "error": "请先点击「TokenDance 一键 OAuth 授权」",
            }
        try:
            status, data, raw, resp_headers = tokendance_upstream(
                f"{TOKENDANCE_PORTAL}{endpoint}",
                method=method,
                payload=payload,
                api_key=key,
                timeout=15.0,
            )
        except Exception as e:
            return 502, {"ok": False, "error": f"请求 TokenDance 失败：{e}"}
        recovery = (resp_headers.get("tokendance-recovery-action") or "").strip()
        if status >= 400:
            return status, {
                "ok": False,
                "status": status,
                "recovery_action": recovery,
                "error": (data.get("message") if isinstance(data, dict) else None) or raw[:160],
            }
        return 200, {"ok": True, "data": data}

    def set_pineacam_vision_url(self, url: str):
        with self.lock:
            self.pineacam_vision_url = (url or "").strip().rstrip("/")
            self.push_event("SYSTEM", "config", f"已设置松果视觉服务地址：{self.pineacam_vision_url or '未设置'}")

    def pineacam_capture_and_describe(self, payload: dict) -> Tuple[int, dict]:
        target_name = str(payload.get("target_name") or "T-01").strip()
        with self.lock:
            vurl = self.pineacam_vision_url
        if not vurl:
            return 400, {"ok": False, "error": "未配置松果视觉服务地址"}
        try:
            req = urllib.request.Request(
                f"{vurl}/capture_and_describe",
                data=json.dumps({"target_name": target_name}, ensure_ascii=False).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with DIRECT_OPENER.open(req, timeout=45.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") if e.fp else str(e)
            try:
                err_data = json.loads(raw)
            except Exception:
                err_data = {"ok": False, "error": raw}
            return int(e.code), err_data
        except Exception as e:
            return 502, {"ok": False, "error": f"松果视觉服务暂不可达 ({vurl})：{e}"}

        if data.get("ok"):
            sig = str(data.get("visual_signature") or "").strip()
            cls = str(data.get("target_class") or "person").strip()
            badge = str(data.get("badge_preset") or "none").strip()
            b64 = str(data.get("image_base64") or "")
            with self.lock:
                self.pineacam_last_seen = time.time()
                self.rover["target_name"] = target_name or self.rover["target_name"]
                self.rover["target_class"] = cls
                self.rover["target_note"] = sig
                self.rover["has_reference_photo"] = bool(b64)
                self.vision_last_result = {
                    "target_name": target_name,
                    "visual_signature": sig,
                    "target_class": cls,
                    "badge_preset": badge,
                    "model": data.get("model", "MiniCPM-V-4.7-1B"),
                    "elapsed_ms": data.get("elapsed_ms", 0),
                    "source": "pineacam_camera",
                }
                self.push_event("PINEACAM", "vision", f"松果实拍识图 [{target_name}]：{sig}")
            # 自动把抓拍图同步到 RDK X5
            if b64:
                self.upload_target_photo({"target_name": target_name, "image_base64": b64})
            # 若识别出明确高对比挂绳颜色且当前有色标，顺手同步提示
            if badge in ("orange", "amber", "cyan", "green", "magenta", "red"):
                data["badge_auto_synced"] = True
        return 200, data

    def pineacam_describe_photo(self, payload: dict) -> Tuple[int, dict]:
        target_name = str(payload.get("target_name") or "T-01").strip()
        image_b64 = str(payload.get("image_base64") or "").strip()
        if not image_b64:
            return 400, {"ok": False, "error": "缺少 image_base64"}
        with self.lock:
            vurl = self.pineacam_vision_url
        if not vurl:
            return 400, {"ok": False, "error": "未配置松果视觉服务地址"}
        try:
            req = urllib.request.Request(
                f"{vurl}/analyze_jpeg",
                data=json.dumps({"target_name": target_name, "image_base64": image_b64}, ensure_ascii=False).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with DIRECT_OPENER.open(req, timeout=45.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") if e.fp else str(e)
            try:
                err_data = json.loads(raw)
            except Exception:
                err_data = {"ok": False, "error": raw}
            return int(e.code), err_data
        except Exception as e:
            return 502, {"ok": False, "error": f"松果视觉服务暂不可达 ({vurl})：{e}"}

        if data.get("ok"):
            sig = str(data.get("visual_signature") or "").strip()
            cls = str(data.get("target_class") or "person").strip()
            with self.lock:
                self.pineacam_last_seen = time.time()
                self.rover["target_note"] = sig
                self.rover["target_class"] = cls
                self.vision_last_result = {
                    "target_name": target_name,
                    "visual_signature": sig,
                    "target_class": cls,
                    "badge_preset": data.get("badge_preset", "none"),
                    "model": data.get("model", "MiniCPM-V-4.7-1B"),
                    "elapsed_ms": data.get("elapsed_ms", 0),
                    "source": "uploaded_photo",
                }
                self.push_event("PINEACAM", "vision", f"松果视觉特征提取 [{target_name}]：{sig}")
        return 200, data

    def close(self):
        self._running = False


def make_handler(hub: JarvisHubState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-App-URL")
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
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def _serve_from_dir(self, root_dir: str, rel_path: str):
            clean = rel_path.split("?", 1)[0].lstrip("/")
            if not clean:
                clean = "index.html"
            full = os.path.abspath(os.path.join(root_dir, clean))
            try:
                common = os.path.commonpath([root_dir, full])
            except ValueError:
                return self._json(403, {"ok": False, "error": "forbidden"})
            if common != root_dir or not os.path.isfile(full):
                return self._json(404, {"ok": False, "error": "file_not_found"})
            mime, _ = mimetypes.guess_type(full)
            with open(full, "rb") as f:
                raw = f.read()
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/state":
                return self._json(200, hub.snapshot())
            if path == "/api/health":
                snap = hub.snapshot()
                return self._json(
                    200,
                    {
                        "ok": True,
                        "lan_ip": snap["lan_ip"],
                        "x5_online": snap["x5_online"],
                        "battery_v": snap["rover"].get("battery_v"),
                        "driver_mode": snap["rover"].get("driver_mode"),
                    },
                )
            if path == "/api/rover/snapshot.jpg":
                raw, mime = hub.get_rover_snapshot_image()
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/fpv/frame.jpg":
                raw, mime, src = hub.get_fpv_frame()
                self.send_response(200)
                self._cors()
                self.send_header("X-FPV-Source", src)
                self.send_header("Access-Control-Expose-Headers", "X-FPV-Source")
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/fpv/status":
                code, res = hub.fpv_control("status")
                return self._json(code, res)
            if path == "/api/experiment/runs":
                snap = hub.snapshot()
                return self._json(
                    200,
                    {
                        "ok": True,
                        "experiment_runs": snap["experiment_runs"],
                        "experiment_summary": snap["experiment_summary"],
                    },
                )
            if path == "/api/tokenpay/status":
                return self._json(200, hub.tokenpay_status())
            if path == "/api/tokenpay/balance":
                code, res = hub.tokenpay_portal_proxy("/user/balance", method="GET")
                return self._json(code, res)
            if path == "/api/tokenpay/pricing":
                code, res = hub.tokenpay_portal_proxy(
                    f"/applications/{TOKENDANCE_APP_ID}/profit-share/pricing",
                    method="GET",
                )
                return self._json(code, res)

            # 路演 Pitch Deck 托管：/pitch -> 重定向至 /pitch/，/pitch/* -> ../pitch-deck/*
            if path == "/pitch":
                self.send_response(302)
                self._cors()
                self.send_header("Location", "/pitch/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path.startswith("/pitch/"):
                rel = path[len("/pitch/"):]
                return self._serve_from_dir(PITCH_DIR, rel)

            return self._serve_from_dir(WEB_DIR, path)

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            try:
                body = self._read_body()
            except Exception as e:
                return self._json(400, {"ok": False, "error": f"bad_json: {e}"})

            # 前端指挥舱接口
            if path == "/api/bounty/dispatch":
                return self._json(200, hub.dispatch_bounty(body, source="WEB"))
            if path == "/api/bounty/photo":
                return self._json(200, hub.upload_target_photo(body))
            if path == "/api/rover/manual":
                return self._json(200, hub.manual_drive(body))
            if path == "/api/rover/stop":
                return self._json(200, hub.dispatch_bounty({"action": "stop"}, source="WEB"))
            if path == "/api/rover/config":
                res = hub.configure_rover(body)
                return self._json(200 if res.get("ok") else 502, res)
            if path == "/api/core/control":
                return self._json(200, hub.control_core(body, source="WEB"))
            if path == "/api/config/x5":
                hub.set_x5_url(body.get("x5_url", ""))
                return self._json(200, hub.snapshot())
            if path == "/api/experiment/record":
                return self._json(200, hub.record_experiment(body))

            # TokenDance 官方 PKCE OAuth 代理与内存级安全 Key 托管接口
            if path == "/api/tokenpay/exchange":
                code, res = hub.tokenpay_exchange(body)
                return self._json(code, res)
            if path == "/api/tokenpay/set_key":
                return self._json(200, hub.tokenpay_set_key(body))
            if path == "/api/tokenpay/logout":
                return self._json(200, hub.tokenpay_logout())
            if path == "/api/tokenpay/chat":
                code, res = hub.tokenpay_chat(body)
                return self._json(code, res)
            if path == "/api/tokenpay/redeem":
                code, res = hub.tokenpay_portal_proxy("/redemption/redeem", method="POST", payload=body)
                return self._json(code, res)

            # 松果 CAM (MiniCPM-V) 自动拍照识图与特征提取接口
            if path == "/api/pineacam/capture_describe":
                code, res = hub.pineacam_capture_and_describe(body)
                return self._json(code, res)
            if path == "/api/pineacam/describe_photo":
                code, res = hub.pineacam_describe_photo(body)
                return self._json(code, res)
            if path == "/api/config/pineacam":
                hub.set_pineacam_vision_url(body.get("pineacam_vision_url", ""))
                return self._json(200, hub.snapshot())
            if path == "/api/fpv/start":
                code, res = hub.fpv_control("start", body)
                return self._json(code, res)
            if path == "/api/fpv/stop":
                code, res = hub.fpv_control("stop", body)
                return self._json(code, res)

            # 松果 CAM (O5 Harness) 自定义 HTTP 工具入口
            if path == "/o5/dispatch_rover":
                return self._json(200, hub.dispatch_bounty(body, source="PINEACAM"))
            if path == "/o5/control_core":
                return self._json(200, hub.control_core(body, source="PINEACAM"))
            if path == "/o5/target_locked":
                return self._json(200, hub.report_target_locked(body, source="PINEACAM"))

            return self._json(404, {"ok": False, "error": "unknown_endpoint"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="小猫 MOSS悬赏战车 — 局域网桥接枢纽")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--x5-url", default="", help="地瓜 RDK X5 地址，如 http://172.20.10.5:8000（留空则走内置仿真）")
    parser.add_argument("--pineacam-vision-url", default="http://192.168.79.164:8090", help="松果 CAM 视觉识图微服务地址")
    args = parser.parse_args()

    hub = JarvisHubState(x5_url=args.x5_url, pineacam_vision_url=args.pineacam_vision_url)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(hub))
    lan = get_lan_ip()
    print(f"[Jarvis Bridge] Command UI : http://127.0.0.1:{args.port}/")
    print(f"[Jarvis Bridge] Pitch Deck : http://127.0.0.1:{args.port}/pitch/")
    print(f"[Jarvis Bridge] LAN Hub    : http://{lan}:{args.port} (填入松果 o5_config.json)")
    print(f"[Jarvis Bridge] X5 Target  : {args.x5_url or '(内置 C30D 高拟真仿真模式)'}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        hub.close()
        server.server_close()


if __name__ == "__main__":
    main()
