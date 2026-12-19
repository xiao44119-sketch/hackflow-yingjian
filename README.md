# 小猫 MOSS · 具身空间操作系统 (`CAT MOSS · EMBODIED SPATIAL OS`)

> **HackFlows·S1 青岛黑客松 48H 全新原创作品 · 反向元宇宙具身终端**  
> 以「寻猫 / 寻人」为高频现实切入口，升维至「打破屏幕边界的个人具身空间操作系统」——融合 **星港级 60FPS WebGL 三机位空间控制台（含 3D 猫猫战车 + 前视全息投屏 + 虚拟比例手柄）** × **OpenBMB 松果 CAM (`1.1.12` O5 Harness 全双工慢脑 + `MiniCPM-V-4.7-1B` 识图 + 内存盘 FPV 图传)** × **地瓜 `RDK X5` + `WHEELTEC C30D/R1` 四驱快脑** × **TokenPay（Token 钱包 · 托管于 `tokendance.space`）原生按次微支付网络**。

---

## 一、核心亮点（V4.3 真机联调定版）

- **星港级精密仪器 HUD × 双层三维数字孪生（`web/`）**：
  - 本地离线 `Space Grotesk` / `Space Mono` 字体与 `UnrealBloomPass` 光学辉光后处理，支持桌面 `1440×900` 与移动端 `390×844` **0px 重叠**；
  - 上层漫威级暖金体积光意识主核，经神经脐带光束连接下层极坐标沙盘上的 **3D 雕塑「猫猫 MOSS × 暗夜金四驱战车」与目标信标**，支持 **`01 意识主核 / 02 空间俯冲 / 03 猫猫战车 / 04 纯享视野`** 四态镜头切换；
  - **松果内存盘 FPV → 3D 车头全息投影屏**：一键开启松果板端 `/dev/shm/moss_fpv.jpg` 低延迟前视流，实时同步投屏到 2D 取景窗与 3D 战车车头前方的悬浮全息光屏（`PlaneGeometry + CanvasTexture`），O5 占用镜头时自动回退 X5 车头实况；
  - **星港虚拟比例手柄摇杆（三合一动力操控）**：支持鼠标/触屏拖拽、`WASD` 键盘与原生 USB/蓝牙实体手柄（`navigator.getGamepads()`），实时显示 **`THROTTLE %` / `VX` / `VZ`**，内置 **`STD 0.6m/s` / `SLOW 0.3m/s`** 双档与 **松手即停（Dead-Man Switch）**；
  - **`T-01`～`T-04` 纯目标代称 + `松果直拍识图 · MiniCPM-V`**（真机实测全链路 5.4s、模型推理 915ms–988ms）。
- **560 米八巨构 3D 穿梭动态路演（`pitch-deck/index.html`）**：
  - 沿 `Z = 0m → -560m` 深空走廊穿梭 8 座独立三维建筑奇观，按 `F` 全屏、`N` 开 3 分钟控时提词器。
- **快慢双脑异构协同 + 极速真车串联（已真机验证）**：
  - **松果 CAM (`1.1.12`)**：`builtin:zh-male-deep` 低沉男声、`outputVolume: 18` + `echoCancel: true` 防回声快打断、3 路前台 HTTP 工具、存活 PID 防 OTA 锁（`demo_guard.sh`）；板端识图与 FPV 微服 `pineacam/jarvis_vision_svc.py`（`:8090`）通过独立主线程子进程 + 同步 `cam.close()` 彻底规避 `AX_POOL` 崩溃。
  - **WHEELTEC C30D/R1 + 地瓜 `RDK X5`**：`c30d_driver.py` 兼容 `APP (9600bps)` 零刷机协议（已自动将比例摇杆 `vx/vz` 映射为 8 向/急停字节）与 `ROS (115200bps)` 11B/24B 校验帧，内置 **1.5s 看门狗防撞急停** 与 12V 低电监测；支持 **路线 1（Mac 蓝牙 3 分钟免接线直控）** 与 **路线 2（地瓜 X5 USB-TTL 3 线主力自主追踪）**，详见 [`TEAMMATE_AGENT_BRIEF.md`](./TEAMMATE_AGENT_BRIEF.md)。
- **TokenPay（Token 钱包）官方统一接入**：
  - 已绑定正式应用：`https://tokendance.space/apps/01MA657SZZ0HA2ZH0X05TFC4X1`；
  - 托管模式走 `window.tokendance.fetch('/v1/chat/completions')`；本地/自托管走 **S256 PKCE OAuth + 服务端内存安全持 Key（零 `localStorage`）+ `X-App-URL` 归因头 + `TokenDance-Recovery-Action` 三分支自愈** + 底部控制台实时对话扣费。

---

## 二、目录结构（零密钥泄露）

```text
├── TEAMMATE_AGENT_BRIEF.md           # 队友硬件串联路径 + 产品经理 Agent 接手打磨指南（必读！）
├── HARDWARE_INTEGRATION_PLAYBOOK.md  # WHEELTEC R1 + C30D + RDK X5 + 松果 15 分钟联调手册
├── bridge/bridge_server.py           # 零依赖 Python3 局域网中枢（防代理直连、FPV/比例动力代理、TokenPay PKCE）
├── rover_x5/
│   ├── c30d_driver.py                # WHEELTEC C30D 双协议真机驱动（APP 9600 + ROS 115200 + 1.5s 看门狗）
│   ├── vision_tracker.py             # RDK X5 三模式视觉追踪 + /snapshot.jpg
│   ├── hardware_doctor.py            # 30 秒开机体检工具（串口/12V电压/使能开关/--twitch 点动）
│   └── rover_api.py                  # 地瓜 RDK X5 / Mac 蓝牙通用车端 HTTP API（--driver sim|app|ros）
├── pineacam/
│   ├── jarvis_vision_svc.py          # 松果板端 MiniCPM-V 自动识图 + 内存盘 FPV 微服（:8090，规避 AX_POOL）
│   ├── apply_jarvis_o5.sh            # O5 Harness 一键配置（低沉男声/音量18/防回声/3路HTTP工具）
│   └── demo_guard.sh                 # 路演防 OTA 重启锁（存活 PID 写入 /maixapp/modelbest/run/busy）
├── web/                              # 纯静态前端（可直接上传 TokenDance 网页部署）
│   ├── index.html                    # V4.3 星港级三机位 3D 控制台 + FPV 投屏 + 虚拟比例摇杆
│   └── assets/                       # 离线 Three.js / UnrealBloomPass / 字体 / 猫猫 IP 图 / tokenpay-client.js
├── pitch-deck/                       # 560m 八巨构 3D 穿梭动态路演 PPT + 封面生成器
├── docs/
│   ├── BUSINESS_PLAN.md              # 完整投资级商业计划书 BP
│   ├── SUBMISSION_SOP_AND_20QA_WARBOOK.md # 提交前 SOP 质检表 + 20 问对手/评委/投资人防御宝典
│   ├── PRODUCT_MANUAL_AND_INVESTOR_QA.md  # 架构说明书与真机排雷手册
│   ├── STORY_AND_PITCH_SCRIPT.md     # 宏观叙事 + 3 分钟舞台逐字稿
│   └── MULTI_TRACK_SUBMISSION_KIT.md # Gallery / TokenPay / OpenBMB / AStudio 四赛道投稿包
└── astudio-pack/                     # 讯飞 AStudio 开放赛道 Skill 接入包
```

---

## 三、3 分钟极速启动

```bash
# 1. Mac 启动局域网中枢与 3D 控制台
python3 bridge/bridge_server.py --host 0.0.0.0 --port 8765 --pineacam-vision-url http://<PINEACAM_IP>:8090
# 空间控制台：http://127.0.0.1:8765/
# 3D 动态路演 PPT：http://127.0.0.1:8765/pitch/  (按 F 全屏 · N 开 3 分钟提词器)

# 2A. 路线 1（最快 · Mac 蓝牙直连小车 BT04A，免接 X5）：
python3 rover_x5/rover_api.py --port 8001 --driver app --serial-port /dev/cu.<小车蓝牙名> --tracker sim

# 2B. 路线 2（完整双脑 · 地瓜 RDK X5 有线接 C30D UART2，先拔蓝牙模块）：
python3 rover_x5/hardware_doctor.py --mode app --port auto --twitch
python3 rover_x5/rover_api.py --host 0.0.0.0 --port 8000 --driver app --serial-port auto --tracker badge_color --badge-preset orange

# 3. 松果 CAM 一键配置（先在屏幕退出 O5 Harness）
bash pineacam/apply_jarvis_o5.sh <Mac_IP> builtin:zh-male-deep
bash pineacam/demo_guard.sh lock
python3 -c 'import subprocess; subprocess.Popen(["python3", "/root/jarvis_vision_svc.py", "--port", "8090"], stdin=subprocess.DEVNULL, stdout=open("/tmp/jarvis_vision.log", "wb"), stderr=subprocess.STDOUT, start_new_session=True)'
```
