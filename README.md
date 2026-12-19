# Hack猫 · 小猫 MOSS 具身空间操作系统 (`JARVIS SPATIAL OS`)

> **HackFlows·S1 青岛黑客松 48H 全新原创作品 · 反向元宇宙具身终端**  
> 融合 **星港级 60FPS WebGL 三机位空间控制台** × **OpenBMB 松果 CAM (`1.1.12` O5 Harness 全双工慢脑 + `MiniCPM-V-4.7-1B` 自动拍照识图)** × **地瓜 `RDK X5` + `WHEELTEC C30D/R1` 四驱快脑** × **TokenPay（Token 钱包 · 托管于 `tokendance.space`）原生按次微支付网络**。

---

## 一、核心亮点（V4.2 实机联调定版）

- **星港级精密仪器 HUD × 上下双层三维数字孪生 (`web/`)**：
  - 本地离线 `DisplayCJK` / `Space Grotesk` / `Space Mono` 字体与 `UnrealBloomPass` 光学辉光后处理；
  - 上层漫威级暖金体积光小猫 MOSS意识主核，经实时神经脐带光束连接下层极坐标透视沙盘上的 **3D 线框四驱战车与目标信标**，支持 **`01 意识主核 / 02 空间俯冲 / 03 追击机位 / 04 纯享视野`** 四态实时镜头切换；
  - **`T-01`～`T-04` 为纯目标代称**；移除手动特征输入，内置 **`松果直拍识图 · MiniCPM-V`**（实测抓拍 + 识别全链路 **5.4s**、模型推理 **915ms–988ms**）。
- **560 米八巨构 3D 穿梭动态路演 (`pitch-deck/index.html`)**：
  - 沿 `Z = 0m → -560m` 深空走廊穿梭 8 座独立三维建筑奇观（创世星门、碎裂玻璃囚笼、反向元宇宙天穹地貌、三大水晶方尖碑、四层协议栈 3D 爆炸视图、三级商业飞轮、贴地仰拍 3D 战车激光锁人、终章三环星门），按 `F` 全屏、`N` 开 3 分钟控时提词器。
- **快慢双脑异构协同（真机验证）**：
  - **松果 CAM (`1.1.12`)**：`builtin:zh-male-deep` 低沉男声、`outputVolume: 18` + `echoCancel: true` 防回声快打断、3 路前台 HTTP 工具、存活 PID 防 OTA 锁（`demo_guard.sh`）；独立板端识图微服 `pineacam/jarvis_vision_svc.py`（`:8090`）采用主线程子进程抓拍 + 同步 `cam.close()` 彻底规避 `AX_POOL` 崩溃。
  - **地瓜 `RDK X5` + `WHEELTEC C30D/R1`**：`c30d_driver.py` 兼容 `APP (9600bps)` 零刷机协议与 `ROS (115200bps)` 11B/24B 校验帧，带独立 **1.5s 看门狗防撞急停 (`0x5A`)** 与 12V 低电监测；`vision_tracker.py` 支持 `badge_color` / `face_photo` / `person_motion` 热切换。
- **TokenPay（Token 钱包）官方统一接入**：
  - 底层由官方 **TokenDance (`tokendance.space`)** 承载（已验证来自飞书指南《TokenPay（Token 钱包）与前端部署接入指南》）；
  - 已绑定正式应用：`https://tokendance.space/apps/01MA657SZZ0HA2ZH0X05TFC4X1`；
  - 托管模式走 `tokendance.fetch('/v1/chat/completions')`；本地/自托管模式走 **S256 PKCE OAuth + 服务端内存安全持 Key（零 `localStorage`）+ `X-App-URL` 归因头 + `TokenDance-Recovery-Action` 三分支自愈**。

---

## 二、目录结构（零密钥泄露）

```text
hack-mao/
├── TEAMMATE_AGENT_BRIEF.md           # 队友 Agent 一页速通交接书（X5/C30D 合体指令）
├── HARDWARE_INTEGRATION_PLAYBOOK.md  # WHEELTEC R1 + C30D + RDK X5 + 松果 15分钟合体手册
├── bridge/bridge_server.py           # 零依赖 Python3 局域网中枢（托管 web/、/pitch/、TokenPay PKCE 代理、松果工具）
├── rover_x5/
│   ├── c30d_driver.py                # WHEELTEC C30D 双协议真机驱动（APP 0x41..0x5A + ROS 11B + 1.5s 看门狗）
│   ├── vision_tracker.py             # RDK X5 三模式视觉追踪 + /snapshot.jpg
│   ├── hardware_doctor.py            # 30秒开机体检工具（串口/12V电压/使能开关/--twitch 点动）
│   └── rover_api.py                  # 地瓜 RDK X5 车端统一 HTTP API（--driver sim|app|ros）
├── pineacam/
│   ├── jarvis_vision_svc.py          # 松果板端 MiniCPM-V-4.7-1B 抓拍自动识图微服（:8090，规避 AX_POOL）
│   ├── apply_jarvis_o5.sh            # O5 Harness 一键配置（低沉男声/音量18/防回声/3路HTTP工具）
│   └── demo_guard.sh                 # 路演防 OTA 重启锁（存活 PID 写入 /maixapp/modelbest/run/busy）
├── web/                              # 纯静态前端（可直接上传 TokenDance 网页部署）
│   ├── index.html                    # V4.2 星港级三机位 3D 空间控制台（桌面+手机 0px 遮挡）
│   └── assets/                       # 离线 Three.js / UnrealBloomPass / 定制字体 / tokenpay-client.js
├── pitch-deck/
│   ├── index.html                    # 560m 八巨构 3D 穿梭动态路演 PPT（离线可播）
│   ├── assets/                       # 离线字体与后处理着色器
│   └── cover-generator.html          # 16:9 (1600×900) Gallery 封面生成器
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
# 1. Mac 启动局域网中枢与控制台
python3 bridge/bridge_server.py --host 0.0.0.0 --port 8765 --pineacam-vision-url http://<PINEACAM_IP>:8090
# 空间控制台：http://127.0.0.1:8765/
# 3D 动态路演 PPT：http://127.0.0.1:8765/pitch/  (按 F 全屏 · N 开 3 分钟提词器)

# 2. 地瓜 RDK X5 架空车轮体检与实机启动
python3 rover_x5/hardware_doctor.py --driver app --serial-port auto --twitch
python3 rover_x5/rover_api.py --host 0.0.0.0 --port 8000 --driver app --serial-port auto --tracker badge_color --badge-preset orange

# 3. 松果 CAM 一键配置（先在屏幕退出 O5 Harness）
bash pineacam/apply_jarvis_o5.sh <Mac_IP> builtin:zh-male-deep
bash pineacam/demo_guard.sh lock
nohup python3 /root/jarvis_vision_svc.py >/tmp/jarvis_vision.log 2>&1 &
```
