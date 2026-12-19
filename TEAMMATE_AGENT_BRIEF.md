# 队友 Agent 快速接手说明（TEAMMATE_AGENT_BRIEF）

> **更新时间**：2026-12-19 13:02 CST（HackFlows·S1 硬截止 18:30 锁库前最新同步版）  
> **仓库路径**：`https://github.com/WeiJia777/hackflows/tree/main/jarvis-bounty-rover`  
> **用途**：把本文件直接丢给队友的 AI Agent，它 10 秒就能接上全栈协议并把 **地瓜 RDK X5 + WHEELTEC R1/C30D 底盘** 与我们已跑通的 **3D 空间控制台 + 松果 CAM (`1.1.12`) + TokenDance 微支付** 合体！

---

## 1. 目前已完成并真机验证通过的部分（不要重写！）

1. **前端三维空间控制台 (`web/`)**：
   - 星港级精密仪器 HUD + `UnrealBloomPass` 光学辉光 + 上下双层三维数字孪生（暖金小猫 MOSS意识主核 + 极坐标沙盘 3D 线框四驱战车与目标信标）；
   - 顶栏支持 **`01 意识主核 / 02 空间俯冲 / 03 追击机位 / 04 纯享视野`** 四态实时机位；
   - **`T-01`～`T-04` 为纯目标代称**；已移除手动描述框，改为 **`松果直拍识图 · MiniCPM-V`** 一键抓拍识别（实测端到端 5.4s、模型推理 915ms–988ms）+ 自动识别特征卡片 `AUTO VISION`；
   - 完整保留 C30D 真实 12V 电压 / 左右轮编码器 mm/s / IMU 姿态角 / `/snapshot.jpg` 机头画面缩略窗 / 键盘 `WASD` + 空格急停 / `硬件链路` 弹窗内 **X5 视觉模式与挂绳颜色热切换**。
2. **560 米八巨构 3D 穿梭动态路演 (`pitch-deck/index.html`)**：
   - 真实 `Z = 0m → -560m` 走廊穿梭 + 8 座独立三维建筑奇观 + `N` 键 3 分钟控时提词器 + `F` 全屏。
3. **TokenDance / TokenPay 正式双模接入（已绑定官方 App URL）**：
   - App ID：`01MA657SZZ0HA2ZH0X05TFC4X1`
   - 唯一归因 URL：`https://tokendance.space/apps/01MA657SZZ0HA2ZH0X05TFC4X1`
   - 托管模式走 `tokendance.fetch('/v1/chat/completions')`；本地/自托管走 **S256 PKCE OAuth + 服务端内存安全持 Key（绝不写 `localStorage`）+ `X-App-URL` + `TokenDance-Recovery-Action` 三分支自愈**。
4. **松果 CAM 真机已升级并部署完毕（已实测通过！）**：
   - 当前局域网 IP：`192.168.79.164`（`maixcam2-943c.local`，已升至最新 OTA **`1.1.12` / O5 Harness**）；
   - 已刷入 `pineacam/apply_jarvis_o5.sh`：`builtin:zh-male-deep` 低沉男声、`outputVolume: 18` + `echoCancel: true` 防回声快打断、20 字干脆人设、3 个前台 HTTP 工具（指向 Mac 中枢 `http://192.168.79.245:8765`）；
   - 已启动 `pineacam/jarvis_vision_svc.py`（板端 `/root/jarvis_vision_svc.py`，监听 **`:8090`**）：通过**独立主线程子进程抓拍 + 同步 `cam.close()` 彻底规避 `AX_POOL` 崩溃**，复用板端已绑定签名凭证调用 `MiniCPM-V-4.7-1B`（**零密钥硬编码**）；
   - 已启用 `pineacam/demo_guard.sh lock`（写入存活 PID 至 `/maixapp/modelbest/run/busy`，演示期间绝不触发自动 OTA 重启）。
   - **摄像头独占提醒**：点「松果直拍识图」时松果须退回首页（退出 O5 Harness）；若 O5 正在运行，`POST /capture_and_describe` 会安全返回 HTTP 409 中文提示，改用「上传照片」调用 `/analyze_jpeg` 不抢摄像头照样可用！

---

## 2. 队友 Agent 唯一需要搞定的任务：把地瓜 RDK X5 + WHEELTEC R1/C30D 底盘接进来！

请让队友 Agent 按下面 **3 步**直接跑通（全部代码已在 `rover_x5/` 写完，先别自己从零造轮子）：

### 第 1 步：把车连上同一个 Wi-Fi / 热点并给轮子架空！
- 确保 **Mac (`192.168.79.245`) + 松果 (`192.168.79.164`) + 地瓜 RDK X5** 三台设备在同一个局域网热点下（严禁连会做 AP 隔离的场馆公共 Wi-Fi）。
- **物理安全铁律**：首次测试务必把 R1 垫高让四个轮子悬空；确认 C30D 左上角 **红色电机使能开关在 `ON`**、电池电压 **`> 10.5V`**。

### 第 2 步：在 RDK X5 上 30 秒体检底盘（验证串口与编码器）
```bash
cd jarvis-bounty-rover/rover_x5
sudo chmod 666 /dev/ttyUSB* /dev/ttyACM* 2>/dev/null || true
python3 hardware_doctor.py --driver app --serial-port auto --twitch
```
- `app` 模式对应 C30D **UART2 默认 9600bps 单字节 ASCII（零刷机直接用）**；如果队友接的是 UART3 ROS 口，改用 `--driver ros`。
- 看到四轮**左转 → 停 → 右转 → 停**且终端打出 **`12.xV`** 实时电池电压，说明底层驱动 100% 打通！

### 第 3 步：启动车端 API 并对接我们的 Mac 桥接中枢
```bash
# 强烈建议现场主模式用 badge_color（30FPS 铁稳锁高对比挂绳/色卡），车顶松果负责抬头看人脸对话！
python3 rover_api.py --host 0.0.0.0 --port 8000 --driver app --serial-port auto --tracker badge_color --badge-preset orange
```
然后把 X5 的实际 IP（如 `http://192.168.79.xxx:8000`）填进我们网页右上角 **`硬件链路 → RDK-X5 地址`** 点「同步」（或在 Mac 上启动 `bridge_server.py --x5-url http://<X5_IP>:8000`），**三机全链路立刻合体成功！**

---

## 3. 核心接口契约速查（供队友 Agent 联调核对）

### A. `bridge_server.py`（默认 `0.0.0.0:8765`）调用 `rover_api.py`（默认 `0.0.0.0:8000`）
| 方法 & 路径 | 作用 | 关键请求/返回字段 |
| :--- | :--- | :--- |
| `GET /health` | 存活探测 | `{"ok": true, ...}` |
| `GET /status` | 10Hz 拉取全量状态 | `state` (`idle/searching/locked/approaching/arrived/stopped`), `battery_v`, `wheel_left_mms`, `wheel_right_mms`, `pitch_deg`, `roll_deg`, `yaw_deg`, `bearing_deg`, `distance_m`, `confidence`, `driver_mode`, `tracker_mode` |
| `POST /task` | 下发追踪/急停任务 | `{"action": "find"\|"stop"\|"celebrate", "target_name", "target_class", "target_note", "bounty_id"}` |
| `POST /manual` | `WASD`/空格安全接管 | `{"cmd": "forward"\|"backward"\|"left"\|"right"\|"stop", "duration_ms": 480}` |
| `POST /target_photo` | 同步参考照片至 X5 | `{"target_name", "image_base64"}`（保存为 `rover_x5/target_ref.jpg` 并热重载） |
| `POST /config` | 热切视觉策略/色标（免重启） | `{"tracker_mode": "badge_color"\|"face_photo"\|"person_motion"\|"sim", "badge_preset": "orange"\|"amber"\|"cyan"\|"green"\|"magenta"\|"red"}` |
| `GET /snapshot.jpg` | 车头实时标注画面 | 返回 `image/jpeg`（无 OpenCV 时返回动态战术雷达 SVG） |

### B. 松果 CAM O5 Harness 调用 `bridge_server.py`（`192.168.79.245:8765`）
- `POST /o5/dispatch_rover`：语音派单找目标/急停
- `POST /o5/control_core`：语音切 3D 核心光谱（`amber / cyan / crimson`）与展开度
- `POST /o5/target_locked`：车顶松果亲眼看到目标时汇报锁定成功

### C. 松果视觉微服 `jarvis_vision_svc.py`（`192.168.79.164:8090`）
- `GET /health`：绑定态 / `o5_running` 状态
- `POST /capture_and_describe`：直拍一帧 + `MiniCPM-V-4.7-1B` 返回中文 `visual_signature` + `target_class` + `badge_preset` + `image_base64`
- `POST /analyze_jpeg`：对上传照片做 `MiniCPM-V-4.7-1B` 识别（不占摄像头，O5 运行中也可调用）

---

## 4. 全套关键文档索引（都在本仓库内）
- 完整商业计划书 BP：[`docs/BUSINESS_PLAN.md`](./docs/BUSINESS_PLAN.md)
- 提交前 SOP 质检表 & 20 问对手/评委/投资人防御宝典：[`docs/SUBMISSION_SOP_AND_20QA_WARBOOK.md`](./docs/SUBMISSION_SOP_AND_20QA_WARBOOK.md)
- 硬件 15 分钟接线速查手册：[`HARDWARE_INTEGRATION_PLAYBOOK.md`](./HARDWARE_INTEGRATION_PLAYBOOK.md)
- 产品架构说明书与投资人问答：[`docs/PRODUCT_MANUAL_AND_INVESTOR_QA.md`](./docs/PRODUCT_MANUAL_AND_INVESTOR_QA.md)
- 3 分钟舞台逐字稿：[`docs/STORY_AND_PITCH_SCRIPT.md`](./docs/STORY_AND_PITCH_SCRIPT.md)
- 四赛道投稿包：[`docs/MULTI_TRACK_SUBMISSION_KIT.md`](./docs/MULTI_TRACK_SUBMISSION_KIT.md)
