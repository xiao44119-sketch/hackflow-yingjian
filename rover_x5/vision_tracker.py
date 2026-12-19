#!/usr/bin/env python3
"""
地瓜 RDK X5 模块化视觉目标追踪器 (支持零依赖优雅降级)

支持 4 种可热切换追踪策略：
  - `sim`           : 仿真战术雷达模式（零摄像头也可渲染动态 HUD 帧）
  - `badge_color`   : 高对比度主办方胸牌/挂绳 HSV 颜色追踪（30 FPS 室内舞台最稳保底方案！）
  - `face_photo`    : 对比 `target_ref.jpg`（OpenCV Haar 人脸检测 + HSV 直方图/模板匹配，无网络权重下载）
  - `person_motion` : OpenCV 内置 HOG 行人检测 + 帧间运动确认

统一输出:
  TrackResult(found: bool, cx: float [0..1], area_ratio: float [0..1], confidence: float [0..1])
  同时自动缓存最新标注图像字节供 `GET /snapshot.jpg` 实时展示（有 OpenCV 时输出真实 JPEG，无 OpenCV 时输出高颜值战术雷达 SVG）。
"""

from __future__ import annotations

import html
import math
import os
import threading
import time
from typing import Dict, List, NamedTuple, Optional, Tuple

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    HAS_CV2 = True
except ImportError:
    cv2 = None
    np = None
    HAS_CV2 = False


# 常用黑客松主办方挂绳 / 胸牌高对比 HSV 预设 (OpenCV HSV: H 0..179, S 0..255, V 0..255)
BADGE_COLOR_PRESETS: Dict[str, Tuple[Tuple[int, int, int], Tuple[int, int, int]]] = {
    "orange": ((8, 130, 100), (24, 255, 255)),     # 橙红/暖金挂绳（默认）
    "amber": ((12, 110, 110), (30, 255, 255)),     # 琥珀黄胸牌
    "cyan": ((82, 110, 90), (105, 255, 255)),      # 青蓝科技挂绳
    "green": ((38, 95, 80), (80, 255, 255)),       # 荧光绿工作证
    "magenta": ((142, 100, 90), (170, 255, 255)),  # 洋红/紫红挂绳
    "red": ((0, 135, 95), (9, 255, 255)),          # 正红工作牌
}

VALID_TRACKER_MODES = ("sim", "badge_color", "face_photo", "person_motion")


class TrackResult(NamedTuple):
    found: bool
    cx: float
    area_ratio: float
    confidence: float


def render_tactical_svg(meta: dict, res: TrackResult) -> bytes:
    """无 OpenCV 或无摄像头时，实时生成 640x360 小猫 MOSS战术雷达 HUD SVG。"""
    now = time.time()
    state = html.escape(str(meta.get("state", "idle")).upper())
    target = html.escape(str(meta.get("target_name", "HackFlows 主办方")))
    mode = html.escape(str(meta.get("tracker_mode", "sim")).upper())
    driver = html.escape(str(meta.get("driver_mode", "sim")).upper())
    batt = float(meta.get("battery_v", 12.42) or 0.0)
    wl = int(meta.get("wheel_left_mms", 0) or 0)
    wr = int(meta.get("wheel_right_mms", 0) or 0)
    bearing = int(meta.get("bearing_deg", 0) or 0)
    dist = float(meta.get("distance_m", 0.0) or 0.0)
    conf_pct = int(round(max(0.0, min(1.0, res.confidence)) * 100))

    # 颜色随状态变化
    accent = "#ffb848"
    if state in ("SEARCHING",):
        accent = "#38e8ff"
    elif state in ("LOCKED", "APPROACHING"):
        accent = "#ff4d45"
    elif state in ("ARRIVED",):
        accent = "#34d399"

    batt_color = "#ff4d45" if (0 < batt < 10.5) else "#34d399"

    # 雷达扫描线角度
    sweep_deg = (now * 115.0) % 360.0
    sweep_rad = math.radians(sweep_deg)
    sx = 320 + math.cos(sweep_rad) * 130
    sy = 188 + math.sin(sweep_rad) * 130

    # 目标锁定框位置
    target_box_svg = ""
    if res.found or state in ("LOCKED", "APPROACHING", "ARRIVED"):
        tx = int(max(90, min(550, res.cx * 640)))
        box_w = int(max(44, min(220, math.sqrt(max(res.area_ratio, 0.02)) * 340)))
        box_h = int(box_w * 1.15)
        bx = tx - box_w // 2
        by = 188 - box_h // 2
        target_box_svg = (
            f'<rect x="{bx}" y="{by}" width="{box_w}" height="{box_h}" rx="6" '
            f'fill="rgba(255,77,69,0.12)" stroke="{accent}" stroke-width="2.5" stroke-dasharray="10 5"/>'
            f'<circle cx="{tx}" cy="188" r="5" fill="{accent}"/>'
            f'<text x="{bx}" y="{max(44, by - 8)}" fill="{accent}" font-family="monospace" font-size="12" font-weight="bold">'
            f'LOCKED {conf_pct}% | {dist:.2f}m</text>'
        )
    else:
        # 搜索中绘制方位指示点
        rad = math.radians(bearing - 90)
        px = 320 + math.cos(rad) * 88
        py = 188 + math.sin(rad) * 88
        target_box_svg = (
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="none" stroke="{accent}" stroke-width="2"/>'
            f'<line x1="320" y1="188" x2="{px:.1f}" y2="{py:.1f}" stroke="{accent}" stroke-width="1.2" stroke-dasharray="4 4"/>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
  <defs>
    <radialGradient id="bg" cx="50%" cy="52%" r="65%">
      <stop offset="0%" stop-color="#141926"/>
      <stop offset="100%" stop-color="#05070d"/>
    </radialGradient>
  </defs>
  <rect width="640" height="360" fill="url(#bg)"/>
  <g stroke="rgba(56,232,255,0.12)" stroke-width="1" fill="none">
    <line x1="0" y1="188" x2="640" y2="188"/>
    <line x1="320" y1="36" x2="320" y2="332"/>
    <circle cx="320" cy="188" r="46"/>
    <circle cx="320" cy="188" r="92"/>
    <circle cx="320" cy="188" r="134"/>
  </g>
  <line x1="320" y1="188" x2="{sx:.1f}" y2="{sy:.1f}" stroke="{accent}" stroke-width="2" stroke-opacity="0.7"/>
  {target_box_svg}
  <rect x="12" y="10" width="616" height="28" rx="6" fill="rgba(8,14,26,0.85)" stroke="rgba(255,184,72,0.35)"/>
  <text x="22" y="29" fill="#ffe0a3" font-family="monospace" font-size="12" font-weight="bold">RDK-X5 CAM HUD // {mode} | DRV:{driver} | STATE:{state}</text>
  <text x="515" y="29" fill="{batt_color}" font-family="monospace" font-size="12" font-weight="bold">BATT {batt:.2f}V</text>
  <rect x="12" y="322" width="616" height="28" rx="6" fill="rgba(8,14,26,0.85)" stroke="rgba(56,232,255,0.28)"/>
  <text x="22" y="340" fill="#eef4ff" font-family="sans-serif" font-size="12">TARGET: {target}  |  CONF:{conf_pct}%  BRG:{bearing:+d}deg  DIST:{dist:.2f}m</text>
  <text x="455" y="340" fill="#38e8ff" font-family="monospace" font-size="11">ENC L:{wl:+d} R:{wr:+d} mm/s</text>
</svg>"""
    return svg.encode("utf-8")


class VisionTracker:
    """RDK X5 多策略视觉追踪器，支持热切换策略、参考照片热重载及 HUD 快照输出。"""

    def __init__(
        self,
        mode: str = "sim",
        camera_index: int = 0,
        ref_photo_path: str = "",
        badge_preset: str = "orange",
    ):
        mode = str(mode or "sim").strip().lower()
        if mode not in VALID_TRACKER_MODES:
            mode = "sim"

        self.mode = mode
        self.camera_index = int(camera_index)
        self.ref_photo_path = ref_photo_path
        self.badge_preset = badge_preset if badge_preset in BADGE_COLOR_PRESETS else "orange"
        self.hsv_lower, self.hsv_upper = BADGE_COLOR_PRESETS[self.badge_preset]

        self._lock = threading.Lock()
        self._cap = None
        self._camera_ok = False
        self._last_error = ""

        # 参考图缓存（用于 face_photo）
        self._ref_mtime = 0.0
        self._ref_hist = None
        self._ref_gray = None
        self._ref_face_gray = None

        # OpenCV 内置轻量检测器（按需懒加载，零网络下载）
        self._face_cascade = None
        self._hog = None
        self._prev_gray = None

        # 最新追踪结果 & HUD 快照缓存
        self._last_result = TrackResult(False, 0.5, 0.0, 0.0)
        self._hud_meta: dict = {
            "state": "idle",
            "target_name": "HackFlows 主办方",
            "tracker_mode": self.mode,
            "driver_mode": "sim",
            "battery_v": 12.44,
            "wheel_left_mms": 0,
            "wheel_right_mms": 0,
            "bearing_deg": 0,
            "distance_m": 3.2,
        }
        self._snapshot_bytes: bytes = b""
        self._snapshot_mime: str = "image/svg+xml"

        if HAS_CV2:
            self._init_detectors()
            self.reload_reference()
            if self.mode != "sim":
                self._open_camera()

        # 生成首帧占位快照，确保 GET /snapshot.jpg 启动即返回 200
        self._render_synthetic_snapshot(self._last_result)

    # ---- 初始化 & 配置 ----

    def _init_detectors(self):
        if not HAS_CV2:
            return
        try:
            cascade_dir = getattr(cv2.data, "haarcascades", "")
            face_xml = os.path.join(cascade_dir, "haarcascade_frontalface_default.xml")
            if face_xml and os.path.isfile(face_xml):
                c = cv2.CascadeClassifier(face_xml)
                if not c.empty():
                    self._face_cascade = c
        except Exception:
            self._face_cascade = None

        try:
            hog = cv2.HOGDescriptor()
            hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
            self._hog = hog
        except Exception:
            self._hog = None

    def _open_camera(self) -> bool:
        if not HAS_CV2:
            self._camera_ok = False
            self._last_error = "未安装 opencv-python (cv2)，自动回退至战术雷达 HUD"
            return False
        if self._cap is not None and self._cap.isOpened():
            self._camera_ok = True
            return True
        try:
            cap = cv2.VideoCapture(self.camera_index)
            if cap is not None and cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
                cap.set(cv2.CAP_PROP_FPS, 30)
                self._cap = cap
                self._camera_ok = True
                self._last_error = ""
                return True
            if cap is not None:
                cap.release()
            self._camera_ok = False
            self._last_error = f"无法打开摄像头 /dev/video{self.camera_index}"
            return False
        except Exception as e:
            self._camera_ok = False
            self._last_error = f"摄像头初始化异常: {e}"
            return False

    def configure(
        self,
        mode: Optional[str] = None,
        badge_preset: Optional[str] = None,
        hsv_lower: Optional[List[int]] = None,
        hsv_upper: Optional[List[int]] = None,
    ):
        with self._lock:
            if mode is not None:
                m = str(mode).strip().lower()
                if m in VALID_TRACKER_MODES:
                    self.mode = m
                    self._hud_meta["tracker_mode"] = m
                    if m != "sim" and HAS_CV2:
                        self._open_camera()
            if badge_preset and badge_preset in BADGE_COLOR_PRESETS:
                self.badge_preset = badge_preset
                self.hsv_lower, self.hsv_upper = BADGE_COLOR_PRESETS[badge_preset]
            if hsv_lower and len(hsv_lower) == 3:
                self.hsv_lower = (int(hsv_lower[0]), int(hsv_lower[1]), int(hsv_lower[2]))
            if hsv_upper and len(hsv_upper) == 3:
                self.hsv_upper = (int(hsv_upper[0]), int(hsv_upper[1]), int(hsv_upper[2]))

    def update_hud_meta(self, **kwargs):
        with self._lock:
            self._hud_meta.update(kwargs)
            self._hud_meta["tracker_mode"] = self.mode

    def reload_reference(self) -> bool:
        """重新加载 `target_ref.jpg` 特征（HSV 颜色直方图 + 人脸灰度模板）。"""
        if not HAS_CV2 or not self.ref_photo_path or not os.path.isfile(self.ref_photo_path):
            return False
        try:
            mtime = os.path.getmtime(self.ref_photo_path)
            img = cv2.imread(self.ref_photo_path)
            if img is None or img.size == 0:
                return False
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            roi_bgr = img
            face_gray = None

            if self._face_cascade is not None:
                faces = self._face_cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(36, 36))
                if len(faces) > 0:
                    fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                    roi_bgr = img[fy:fy + fh, fx:fx + fw]
                    face_gray = cv2.resize(gray[fy:fy + fh, fx:fx + fw], (64, 64))

            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)

            with self._lock:
                self._ref_mtime = mtime
                self._ref_hist = hist
                self._ref_gray = cv2.resize(gray, (64, 64))
                self._ref_face_gray = face_gray
            return True
        except Exception as e:
            with self._lock:
                self._last_error = f"参考照片解析失败: {e}"
            return False

    # ---- 三大实机追踪算法 ----

    def _track_badge_color(self, frame) -> Tuple[TrackResult, Optional[Tuple[int, int, int, int]]]:
        h, w = frame.shape[:2]
        frame_area = float(max(1, h * w))
        blurred = cv2.GaussianBlur(frame, (7, 7), 0)
        hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)
        lower = np.array(self.hsv_lower, dtype=np.uint8)
        upper = np.array(self.hsv_upper, dtype=np.uint8)
        mask = cv2.inRange(hsv, lower, upper)
        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return TrackResult(False, 0.5, 0.0, 0.0), None

        best = max(contours, key=cv2.contourArea)
        contour_area = float(cv2.contourArea(best))
        if contour_area < frame_area * 0.0035:
            return TrackResult(False, 0.5, 0.0, 0.0), None

        x, y, bw, bh = cv2.boundingRect(best)
        box_area = float(max(1, bw * bh))
        fill_ratio = min(1.0, contour_area / box_area)
        cx = (x + bw * 0.5) / float(w)
        area_ratio = box_area / frame_area
        confidence = min(0.99, round(0.45 + fill_ratio * 0.35 + min(0.2, area_ratio * 2.0), 2))
        return TrackResult(True, round(cx, 3), round(area_ratio, 4), confidence), (x, y, bw, bh)

    def _track_face_photo(self, frame) -> Tuple[TrackResult, Optional[Tuple[int, int, int, int]]]:
        # 若参考图更新，自动热重载
        if self.ref_photo_path and os.path.isfile(self.ref_photo_path):
            if os.path.getmtime(self.ref_photo_path) != self._ref_mtime:
                self.reload_reference()

        h, w = frame.shape[:2]
        frame_area = float(max(1, h * w))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # 优先路径：OpenCV Haar 人脸检测 + 与 target_ref.jpg 直方图/灰度余弦比对
        if self._face_cascade is not None:
            faces = self._face_cascade.detectMultiScale(gray, scaleFactor=1.18, minNeighbors=4, minSize=(36, 36))
            if len(faces) > 0:
                best_score = -1.0
                best_box = None
                for (fx, fy, fw, fh) in faces:
                    roi = frame[fy:fy + fh, fx:fx + fw]
                    score = 0.68  # 无参考图时的默认基础置信度
                    if self._ref_hist is not None and roi.size > 0:
                        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
                        hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
                        cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
                        corr = float(cv2.compareHist(self._ref_hist, hist, cv2.HISTCMP_CORREL))
                        score = max(0.0, min(1.0, (corr + 1.0) * 0.5))
                        if self._ref_face_gray is not None:
                            g_roi = cv2.resize(gray[fy:fy + fh, fx:fx + fw], (64, 64)).astype(np.float32)
                            g_ref = self._ref_face_gray.astype(np.float32)
                            denom = float(np.linalg.norm(g_roi) * np.linalg.norm(g_ref)) or 1.0
                            cos_sim = float(np.dot(g_roi.ravel(), g_ref.ravel()) / denom)
                            score = score * 0.55 + max(0.0, cos_sim) * 0.45
                    if score > best_score:
                        best_score = score
                        best_box = (int(fx), int(fy), int(fw), int(fh))

                if best_box is not None and best_score >= 0.42:
                    bx, by, bw, bh = best_box
                    cx = (bx + bw * 0.5) / float(w)
                    area_ratio = (bw * bh) / frame_area
                    return TrackResult(True, round(cx, 3), round(area_ratio, 4), round(min(0.99, best_score), 2)), best_box

        # 回退路径：若参考图不是正面人脸（如胸牌/水瓶/玩偶），用 HSV 反向投影快速定位
        if self._ref_hist is not None:
            hsv_full = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            bp = cv2.calcBackProject([hsv_full], [0, 1], self._ref_hist, [0, 180, 0, 256], 1)
            bp = cv2.GaussianBlur(bp, (9, 9), 0)
            _, thresh = cv2.threshold(bp, 65, 255, cv2.THRESH_BINARY)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                best = max(contours, key=cv2.contourArea)
                area = float(cv2.contourArea(best))
                if area > frame_area * 0.008:
                    bx, by, bw, bh = cv2.boundingRect(best)
                    cx = (bx + bw * 0.5) / float(w)
                    area_ratio = (bw * bh) / frame_area
                    conf = round(min(0.92, 0.50 + min(0.4, area / frame_area * 4.0)), 2)
                    return TrackResult(True, round(cx, 3), round(area_ratio, 4), conf), (bx, by, bw, bh)

        return TrackResult(False, 0.5, 0.0, 0.0), None

    def _track_person_motion(self, frame) -> Tuple[TrackResult, Optional[Tuple[int, int, int, int]]]:
        h, w = frame.shape[:2]
        frame_area = float(max(1, h * w))

        # 先尝试 HOG 行人检测（缩放到 320px 宽度兼顾 ARM 帧率）
        if self._hog is not None:
            scale = 320.0 / float(w) if w > 320 else 1.0
            small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1.0 else frame
            rects, weights = self._hog.detectMultiScale(small, winStride=(8, 8), padding=(8, 8), scale=1.08)
            if len(rects) > 0:
                best_idx = int(np.argmax(weights)) if len(weights) == len(rects) else 0
                rx, ry, rw, rh = rects[best_idx]
                conf = float(weights[best_idx]) if len(weights) > best_idx else 0.72
                bx = int(rx / scale)
                by = int(ry / scale)
                bw = int(rw / scale)
                bh = int(rh / scale)
                cx = (bx + bw * 0.5) / float(w)
                area_ratio = (bw * bh) / frame_area
                score = round(max(0.55, min(0.98, conf)), 2)
                return TrackResult(True, round(cx, 3), round(area_ratio, 4), score), (bx, by, bw, bh)

        # 辅助运动目标检测（帧差法）
        gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (11, 11), 0)
        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            self._prev_gray = gray
            return TrackResult(False, 0.5, 0.0, 0.0), None

        diff = cv2.absdiff(self._prev_gray, gray)
        self._prev_gray = gray
        _, thresh = cv2.threshold(diff, 24, 255, cv2.THRESH_BINARY)
        thresh = cv2.dilate(thresh, None, iterations=2)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return TrackResult(False, 0.5, 0.0, 0.0), None

        best = max(contours, key=cv2.contourArea)
        area = float(cv2.contourArea(best))
        if area < frame_area * 0.01:
            return TrackResult(False, 0.5, 0.0, 0.0), None
        bx, by, bw, bh = cv2.boundingRect(best)
        cx = (bx + bw * 0.5) / float(w)
        area_ratio = (bw * bh) / frame_area
        conf = round(min(0.88, 0.48 + min(0.4, area_ratio * 2.5)), 2)
        return TrackResult(True, round(cx, 3), round(area_ratio, 4), conf), (bx, by, bw, bh)

    # ---- HUD 画面标注与快照生成 ----

    def _annotate_cv_frame(self, frame, res: TrackResult, box: Optional[Tuple[int, int, int, int]]):
        h, w = frame.shape[:2]
        meta = dict(self._hud_meta)
        # 中心十字准星
        cv2.line(frame, (w // 2 - 18, h // 2), (w // 2 + 18, h // 2), (255, 232, 56), 1)
        cv2.line(frame, (w // 2, h // 2 - 18), (w // 2, h // 2 + 18), (255, 232, 56), 1)

        if box is not None and res.found:
            bx, by, bw, bh = box
            color = (69, 77, 255) if res.area_ratio >= 0.2 else (72, 184, 255)
            cv2.rectangle(frame, (bx, by), (bx + bw, by + bh), color, 2)
            label = f"TARGET {int(res.confidence * 100)}% cx={res.cx:.2f}"
            cv2.putText(frame, label, (bx, max(20, by - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2)

        # 顶部遥测状态条
        cv2.rectangle(frame, (0, 0), (w, 28), (12, 16, 28), -1)
        batt = float(meta.get("battery_v", 0.0) or 0.0)
        top_text = f"RDK-X5 [{self.mode.upper()}] STATE:{str(meta.get('state', 'idle')).upper()} BATT:{batt:.2f}V"
        cv2.putText(frame, top_text, (10, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (163, 224, 255), 1)

        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if ok:
            with self._lock:
                self._snapshot_bytes = buf.tobytes()
                self._snapshot_mime = "image/jpeg"

    def _render_synthetic_snapshot(self, res: TrackResult):
        with self._lock:
            meta = dict(self._hud_meta)
        if HAS_CV2:
            # 用 OpenCV 绘制真 JPEG 战术雷达图（保证 /snapshot.jpg 返回真正 image/jpeg）
            img = np.zeros((360, 640, 3), dtype=np.uint8)
            img[:] = (16, 12, 7)
            cx0, cy0 = 320, 188
            for r in (46, 92, 134):
                cv2.circle(img, (cx0, cy0), r, (70, 58, 22), 1)
            cv2.line(img, (0, cy0), (640, cy0), (50, 44, 18), 1)
            cv2.line(img, (cx0, 34), (cx0, 330), (50, 44, 18), 1)

            ang = math.radians((time.time() * 115.0) % 360.0)
            cv2.line(img, (cx0, cy0), (int(cx0 + math.cos(ang) * 132), int(cy0 + math.sin(ang) * 132)), (255, 225, 64), 2)

            box = None
            if res.found:
                tx = int(max(90, min(550, res.cx * 640)))
                bw = int(max(44, min(210, math.sqrt(max(res.area_ratio, 0.02)) * 320)))
                bh = int(bw * 1.12)
                box = (tx - bw // 2, cy0 - bh // 2, bw, bh)
            self._annotate_cv_frame(img, res, box)
        else:
            svg_bytes = render_tactical_svg(meta, res)
            with self._lock:
                self._snapshot_bytes = svg_bytes
                self._snapshot_mime = "image/svg+xml"

    # ---- 单步执行接口 ----

    def step(self, sim_override: Optional[TrackResult] = None) -> TrackResult:
        """
        执行一帧目标追踪并返回 `TrackResult(found, cx, area_ratio, confidence)`。
        若处于 `sim` 模式或摄像头不可用，自动生成动态战术雷达快照而不抛出异常。
        """
        with self._lock:
            mode = self.mode

        if mode == "sim" or not HAS_CV2:
            res = sim_override if sim_override is not None else self._last_result
            self._last_result = res
            self._render_synthetic_snapshot(res)
            return res

        if not self._camera_ok and not self._open_camera():
            res = sim_override if sim_override is not None else TrackResult(False, 0.5, 0.0, 0.0)
            self._last_result = res
            self._render_synthetic_snapshot(res)
            return res

        ok, frame = self._cap.read()
        if not ok or frame is None:
            self._camera_ok = False
            res = TrackResult(False, 0.5, 0.0, 0.0)
            self._last_result = res
            self._render_synthetic_snapshot(res)
            return res

        if mode == "badge_color":
            res, box = self._track_badge_color(frame)
        elif mode == "face_photo":
            res, box = self._track_face_photo(frame)
        elif mode == "person_motion":
            res, box = self._track_person_motion(frame)
        else:
            res, box = TrackResult(False, 0.5, 0.0, 0.0), None

        self._last_result = res
        self._annotate_cv_frame(frame, res, box)
        return res

    def get_snapshot(self) -> Tuple[bytes, str]:
        """返回最新标注画面 (raw_bytes, mime_type)。"""
        with self._lock:
            mode = self.mode
            last_res = self._last_result
        # 在 sim 或无 cv2 时每次请求刷新雷达扫描角，视觉更鲜活
        if mode == "sim" or not self._camera_ok:
            self._render_synthetic_snapshot(last_res)
        with self._lock:
            return self._snapshot_bytes, self._snapshot_mime

    def status(self) -> dict:
        with self._lock:
            return {
                "tracker_mode": self.mode,
                "opencv_available": HAS_CV2,
                "camera_ok": self._camera_ok,
                "camera_index": self.camera_index,
                "badge_preset": self.badge_preset,
                "hsv_lower": list(self.hsv_lower),
                "hsv_upper": list(self.hsv_upper),
                "has_ref_features": self._ref_hist is not None,
                "last_error": self._last_error,
            }

    def close(self):
        with self._lock:
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None
            self._camera_ok = False
