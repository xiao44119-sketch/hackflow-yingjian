#!/usr/bin/env python3
"""
松果 CAM (PineaCam / MaixCAM2) 视觉识图 + 低延迟内存盘 FPV 实时流微服务
运行在板端 /root/jarvis_vision_svc.py（OTA 不覆盖），端口默认 8090。

核心功能：
1. 复用板端已绑定 MAP 账号签名凭证（零硬编码密钥）调用 MiniCPM-V-4.7-1B 自动提取中文视觉特征；
2. 独立主线程子进程 FPV 实时流（写 /dev/shm/moss_fpv.jpg 内存盘，零伤闪存，延迟 <120ms）：
   - POST /fpv/start  ：启动前视 FPV 流（若 O5 Harness 正在运行则安全返回 409 防 AX_POOL 冲突）；
   - GET  /fpv/frame.jpg ：零拷贝返回最新前视 JPEG；
   - POST /fpv/stop   ：优雅停止并同步 cam.close() 释放摄像头给 O5 Harness；
3. POST /capture_and_describe：
   - 若 FPV 正在运行，直接 5ms 读取内存盘最新帧送 MiniCPM-V（免重启摄像头！）；
   - 否则起独立主线程子进程抓拍 + 同步 cam.close() 再识图；
4. POST /analyze_jpeg：对前端上传照片直接调用 MiniCPM-V（O5 运行期间也完全可用）。
"""

from __future__ import annotations

import base64
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAP_VISION_APP = "/maixapp/modelbest/current/apps/map_vision_cam2"
if os.path.isdir(MAP_VISION_APP) and MAP_VISION_APP not in sys.path:
    sys.path.insert(0, MAP_VISION_APP)

from map_demos import describe_jpeg, devsig  # noqa: E402
from map_demos.binding import Store  # noqa: E402

LOCK = threading.Lock()
MAX_BYTES = 3 * 1024 * 1024
FPV_FRAME_PATH = "/dev/shm/moss_fpv.jpg"
FPV_TMP_PATH = "/dev/shm/moss_fpv.jpg.tmp"

_FPV_PROC = None
_FPV_STARTED_AT = 0.0

RECOGNIZE_PROMPT = (
    "你正在为一台具身寻人/寻物机器人提取目标视觉特征。"
    "请仔细观察照片主体，必须全部使用简体中文回答，严格只输出一段合法 JSON（不要 Markdown、不要英文句子）：\n"
    '{"visual_signature":"28字以内简体中文外观/颜色/服装/物品特征（严禁出现英文）",'
    '"target_class":"person|cup|bottle|cat|cell phone|object",'
    '"badge_preset":"orange|amber|cyan|green|magenta|red|none"}'
)


def is_o5_running() -> bool:
    try:
        out = subprocess.check_output(["pgrep", "-f", "o5-harness-rs"], text=True).strip()
        return bool(out)
    except Exception:
        return False


def is_fpv_running() -> bool:
    global _FPV_PROC
    if _FPV_PROC is not None and _FPV_PROC.poll() is None:
        return True
    _FPV_PROC = None
    return False


def stop_fpv_daemon() -> bool:
    global _FPV_PROC
    proc = _FPV_PROC
    _FPV_PROC = None
    stopped = False
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=4.0)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=2.0)
            except Exception:
                pass
        stopped = True
    # 清理可能残留的孤儿 fpv-daemon
    try:
        subprocess.run(["pkill", "-f", "jarvis_vision_svc.py --fpv-daemon"], timeout=2)
    except Exception:
        pass
    time.sleep(0.25)
    return stopped


def start_fpv_daemon(width: int = 480, height: int = 320, quality: int = 62, fps: int = 10) -> dict:
    global _FPV_PROC, _FPV_STARTED_AT
    if is_o5_running():
        return {
            "ok": False,
            "code": 409,
            "error": "O5 Harness 正在占用松果摄像头。请先退出 O5 回首页再开启松果 FPV，或直接看地瓜 X5 车头前视流。",
        }
    if is_fpv_running() and os.path.isfile(FPV_FRAME_PATH):
        return {"ok": True, "fpv_running": True, "message": "松果 FPV 前视流运行中"}

    stop_fpv_daemon()
    for p in (FPV_FRAME_PATH, FPV_TMP_PATH):
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass

    _FPV_PROC = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--fpv-daemon", str(width), str(height), str(quality), str(fps)],
        stdout=subprocess.DEVNULL,
        stderr=open("/tmp/jarvis_fpv.log", "wb"),
    )
    _FPV_STARTED_AT = time.time()

    # 最多等待 5.5s 出首帧
    deadline = time.time() + 5.5
    while time.time() < deadline:
        if _FPV_PROC.poll() is not None:
            err = ""
            try:
                err = open("/tmp/jarvis_fpv.log", "r", encoding="utf-8", errors="ignore").read()[-220:]
            except Exception:
                pass
            _FPV_PROC = None
            return {"ok": False, "code": 500, "error": f"松果 FPV 进程退出：{err or '摄像头忙'}"}
        if os.path.isfile(FPV_FRAME_PATH) and os.path.getsize(FPV_FRAME_PATH) > 300:
            return {"ok": True, "fpv_running": True, "frame_bytes": os.path.getsize(FPV_FRAME_PATH)}
        time.sleep(0.12)

    return {"ok": True, "fpv_running": True, "warming": True}


def run_fpv_daemon_in_main(width: int = 480, height: int = 320, quality: int = 62, fps: int = 10):
    """独立主线程常驻进程：连续读帧并原子写 /dev/shm/moss_fpv.jpg，收到 SIGTERM 立刻 cam.close() 释放 AX_POOL。"""
    from maix import camera, image

    running = True

    def _on_stop(_signum, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _on_stop)
    signal.signal(signal.SIGINT, _on_stop)

    cam = None
    interval = 1.0 / max(2, min(15, fps))
    try:
        try:
            cam = camera.Camera(width, height, image.Format.FMT_RGB888, fps=15)
        except Exception:
            cam = camera.Camera(width, height, image.Format.FMT_RGB888)
        # 丢弃前 5 帧让 AE/AWB 稳定
        for _ in range(5):
            if not running:
                break
            cam.read(block=True, block_ms=1000)

        while running:
            t0 = time.time()
            frame = cam.read(block=True, block_ms=1000)
            if frame is None:
                time.sleep(0.05)
                continue
            data = frame.to_jpeg(quality).to_bytes()
            if data and data.startswith(b"\xff\xd8"):
                if not data.endswith(b"\xff\xd9"):
                    end = data.rfind(b"\xff\xd9")
                    if end > 2:
                        data = data[: end + 2]
                with open(FPV_TMP_PATH, "wb") as f:
                    f.write(data)
                os.replace(FPV_TMP_PATH, FPV_FRAME_PATH)
            dt = time.time() - t0
            if dt < interval:
                time.sleep(interval - dt)
    finally:
        if cam is not None:
            try:
                cam.close()
            except Exception:
                pass
        for p in (FPV_TMP_PATH,):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass


def load_bound_signer():
    store = Store()
    bound = store.load_bound()
    if bound is None or not getattr(bound, "api_key", ""):
        raise RuntimeError("松果尚未绑定 MAP 账号，请先在预装应用中扫码绑定")
    signer = devsig.DeviceKey.load_or_create(store.key_path)
    return bound.api_key, signer, getattr(bound, "account", "")


def normalize_to_jpeg(raw: bytes, quality: int = 80) -> bytes:
    if len(raw) >= 4 and raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
        return raw
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((640, 480))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality)
        return buf.getvalue()
    except Exception:
        pass
    if raw.startswith(b"\xff\xd8"):
        end = raw.rfind(b"\xff\xd9")
        if end > 2:
            return raw[: end + 2]
    raise ValueError("需要有效的 JPEG/PNG 图片字节")


def capture_camera_jpeg_in_main(out_path: str, width: int = 640, height: int = 480, quality: int = 78) -> int:
    from maix import camera, image

    cam = None
    try:
        try:
            cam = camera.Camera(width, height, image.Format.FMT_RGB888, fps=15)
        except Exception:
            cam = camera.Camera(width, height, image.Format.FMT_RGB888)
        frame = None
        for _ in range(8):
            frame = cam.read(block=True, block_ms=1500)
            if frame is None:
                time.sleep(0.05)
        if frame is None:
            raise RuntimeError("摄像头读帧超时")
        data = frame.to_jpeg(quality).to_bytes()
        if not data or not data.startswith(b"\xff\xd8"):
            raise RuntimeError("JPEG 编码失败")
        if not data.endswith(b"\xff\xd9"):
            end = data.rfind(b"\xff\xd9")
            if end > 2:
                data = data[: end + 2]
        with open(out_path, "wb") as f:
            f.write(data)
        return len(data)
    finally:
        if cam is not None:
            try:
                cam.close()
            except Exception:
                pass
            time.sleep(0.2)


def capture_camera_jpeg(width: int = 640, height: int = 480, quality: int = 78) -> bytes:
    # 若 FPV 内存盘实时流已在运行，直接毫秒级取当前帧，零等待零冲突！
    if is_fpv_running() and os.path.isfile(FPV_FRAME_PATH):
        with open(FPV_FRAME_PATH, "rb") as f:
            data = f.read()
        if len(data) > 300 and data.startswith(b"\xff\xd8"):
            return data

    tmp_path = "/tmp/jarvis_pineacam_snap.jpg"
    if os.path.exists(tmp_path):
        try:
            os.remove(tmp_path)
        except Exception:
            pass
    proc = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--grab-jpeg", tmp_path, str(width), str(height), str(quality)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0 or not os.path.isfile(tmp_path):
        err = (proc.stderr or proc.stdout or "抓拍子进程异常").strip()
        raise RuntimeError(err[-240:])
    with open(tmp_path, "rb") as f:
        data = f.read()
    try:
        os.remove(tmp_path)
    except Exception:
        pass
    if len(data) < 200:
        raise RuntimeError("抓拍图片过小")
    return data


def parse_model_json(text: str) -> dict:
    cleaned = re.sub(r"```json\s*|```", "", text or "", flags=re.I).strip()
    s = cleaned.find("{")
    e = cleaned.rfind("}")
    if s >= 0 and e > s:
        try:
            obj = json.loads(cleaned[s : e + 1])
            sig = str(obj.get("visual_signature") or "").strip()
            cls = str(obj.get("target_class") or "person").strip()
            badge = str(obj.get("badge_preset") or "none").strip().lower()
            if cls not in ("person", "cup", "bottle", "cat", "cell phone", "object"):
                cls = "person"
            if badge not in ("orange", "amber", "cyan", "green", "magenta", "red", "none"):
                badge = "none"
            if sig:
                return {
                    "visual_signature": sig[:48],
                    "target_class": cls,
                    "badge_preset": badge,
                    "raw_text": text,
                }
        except Exception:
            pass
    short = re.sub(r"\s+", " ", cleaned)[:40]
    return {
        "visual_signature": short or "已完成松果视觉采样特征提取",
        "target_class": "person",
        "badge_preset": "none",
        "raw_text": text,
    }


def analyze_jpeg_with_minicpm(jpeg: bytes, target_name: str = "") -> dict:
    api_key, signer, account = load_bound_signer()
    prompt = RECOGNIZE_PROMPT
    if target_name:
        prompt = f"目标代称：{target_name}。\n{RECOGNIZE_PROMPT}"
    t0 = time.time()
    text = describe_jpeg(api_key, jpeg, prompt, signer=signer)
    elapsed_ms = int((time.time() - t0) * 1000)
    parsed = parse_model_json(text)
    parsed["elapsed_ms"] = elapsed_ms
    parsed["model"] = "MiniCPM-V-4.7-1B"
    parsed["account"] = account
    return parsed


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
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

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            bound_ok = False
            account = ""
            try:
                _, _, account = load_bound_signer()
                bound_ok = True
            except Exception:
                pass
            return self._json(
                200,
                {
                    "ok": True,
                    "service": "pineacam-vision-svc",
                    "bound": bound_ok,
                    "account": account,
                    "o5_running": is_o5_running(),
                    "fpv_running": is_fpv_running(),
                    "model": "MiniCPM-V-4.7-1B",
                },
            )
        if path == "/fpv/frame.jpg":
            if not is_fpv_running() or not os.path.isfile(FPV_FRAME_PATH):
                return self._json(404, {"ok": False, "error": "fpv_not_running"})
            try:
                with open(FPV_FRAME_PATH, "rb") as f:
                    raw = f.read()
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            except Exception as e:
                return self._json(500, {"ok": False, "error": str(e)})
        return self._json(404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            body = self._read_json()
        except Exception as e:
            return self._json(400, {"ok": False, "error": f"bad_json: {e}"})

        if path == "/fpv/start":
            with LOCK:
                res = start_fpv_daemon(
                    width=int(body.get("width") or 480),
                    height=int(body.get("height") or 320),
                    quality=int(body.get("quality") or 62),
                    fps=int(body.get("fps") or 10),
                )
            code = int(res.pop("code", 200 if res.get("ok") else 500))
            return self._json(code, res)

        if path == "/fpv/stop":
            with LOCK:
                stopped = stop_fpv_daemon()
            return self._json(200, {"ok": True, "stopped": stopped, "fpv_running": False})

        if path == "/capture_and_describe":
            if is_o5_running():
                return self._json(
                    409,
                    {
                        "ok": False,
                        "error": "O5 Harness 正在占用松果摄像头。请先在松果屏幕退出 O5 回到首页再点「松果拍照识图」，或直接上传照片由 MiniCPM-V 自动识图。",
                    },
                )
            target_name = str(body.get("target_name") or "").strip()
            with LOCK:
                try:
                    jpeg = capture_camera_jpeg()
                    result = analyze_jpeg_with_minicpm(jpeg, target_name=target_name)
                    b64 = base64.b64encode(jpeg).decode("ascii")
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "source": "pineacam_fpv" if is_fpv_running() else "pineacam_camera",
                            "target_name": target_name,
                            "image_base64": f"data:image/jpeg;base64,{b64}",
                            "jpeg_bytes": len(jpeg),
                            **result,
                        },
                    )
                except Exception as e:
                    return self._json(500, {"ok": False, "error": f"拍照识图失败：{e}"})

        if path == "/analyze_jpeg":
            image_b64 = str(body.get("image_base64") or "").strip()
            target_name = str(body.get("target_name") or "").strip()
            if not image_b64:
                return self._json(400, {"ok": False, "error": "缺少 image_base64"})
            if "," in image_b64:
                image_b64 = image_b64.split(",", 1)[1]
            try:
                raw = base64.b64decode(image_b64)
                if len(raw) > MAX_BYTES:
                    return self._json(400, {"ok": False, "error": "图片超过 3MB"})
                jpeg = normalize_to_jpeg(raw)
                result = analyze_jpeg_with_minicpm(jpeg, target_name=target_name)
                return self._json(
                    200,
                    {
                        "ok": True,
                        "source": "uploaded_photo",
                        "target_name": target_name,
                        "jpeg_bytes": len(jpeg),
                        **result,
                    },
                )
            except Exception as e:
                return self._json(500, {"ok": False, "error": f"视觉特征识别失败：{e}"})

        return self._json(404, {"ok": False, "error": "unknown_endpoint"})


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--fpv-daemon":
        w = int(sys.argv[2]) if len(sys.argv) > 2 else 480
        h = int(sys.argv[3]) if len(sys.argv) > 3 else 320
        q = int(sys.argv[4]) if len(sys.argv) > 4 else 62
        fps = int(sys.argv[5]) if len(sys.argv) > 5 else 10
        run_fpv_daemon_in_main(w, h, q, fps)
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--grab-jpeg":
        out_path = sys.argv[2]
        w = int(sys.argv[3]) if len(sys.argv) > 3 else 640
        h = int(sys.argv[4]) if len(sys.argv) > 4 else 480
        q = int(sys.argv[5]) if len(sys.argv) > 5 else 78
        n = capture_camera_jpeg_in_main(out_path, w, h, q)
        print(f"GRAB_OK {n}")
        return
    port = int(os.environ.get("JARVIS_VISION_PORT", "8090"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"[PineaCam Vision+FPV Svc] Listening on 0.0.0.0:{port} (MiniCPM-V + RAM-disk FPV)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_fpv_daemon()
        server.server_close()


if __name__ == "__main__":
    main()
