# 队友硬件 & 产品经理 Agent 快速接手交接书（V4.3 · 小猫 MOSS）

> **更新时间**：2026-12-19 18:20 CST（HackFlows·S1 18:30 锁库前最新实机联调定版）  
> **官方公开仓库**：
> - 硬件赛道主仓：`https://github.com/xiao44119-sketch/hackflow-yingjian`
> - 全量联调仓：`https://github.com/xiao44119-sketch/hack-mao`  
> **用途**：直接丢给**队友的产品经理 Agent**继续打磨叙事、交互体验与路演物料，以及丢给**硬件队友 / 硬件 Agent**按「三端串联路径」3 分钟接通真车！

---

## 1. 目前已完成并真机验证通过的全部能力（V4.3，请在此基础上迭代，勿推倒重写）

1. **前端三维空间控制台（`web/index.html` + `web/assets/js/rover-neural-core.js`）**：
   - **品牌与 IP 统一**：全仓定名 **`小猫 MOSS · 具身空间操作系统`**，内置 3D 程序化雕塑「猫猫 MOSS × 暗夜金四驱战车」（宇航头盔 + 双猫耳 + 悬浮光环 + 额头松果红金镜头 + 冰青扫描光锥）及高清 IP 视觉档案弹窗。
   - **松果内存盘 FPV → 3D 车头全息投影屏（已真机实测）**：
     - 右翼 `OPTICAL FEED // 松果前视 FPV` 一键开关 **`开启松果 FPV → 3D 投屏` / `关闭 FPV · 释放给 O5`**；
     - 实机画面经 `/api/fpv/frame.jpg` 实时投射至 2D 取景框 **与** 3D 战车车头前方的悬浮全息屏（`PlaneGeometry + CanvasTexture`），并自动处理 O5 摄像头互斥（`409` 时自动回退 X5 车头实况）。
   - **星港虚拟比例手柄摇杆（三合一动力操控）**：
     - 右翼底栏 `PROPORTIONAL // 比例动力` 支持 **鼠标/触屏拖拽 + `WASD` 键盘 + 原生 USB/蓝牙实体手柄（`navigator.getGamepads()`）**；
     - 实时显示 **`THROTTLE %`**、**`VX (m/s)`**、**`VZ (r/s)`**，支持 **`STD 0.6m/s` / `SLOW 0.3m/s`** 室内精调切档与 **松手即停（Dead-Man Switch）**，同时驱动 3D 沙盘战车差速行进；
     - 已通过桌面 `1440×900` 与移动端 `390×844` 全量视觉验收（0 报错、顶栏 0 裁切、模块 0px 重叠）。
   - **自动拍照识图**：`T-01`～`T-04` 为纯目标代称，内置 **`松果直拍识图 · MiniCPM-V`**（实测全链路 5.4s，推理 915ms–988ms）。
2. **560 米八巨构 3D 穿梭动态路演（`pitch-deck/index.html`）**：
   - 沿 `Z = 0m → -560m` 走廊穿梭 8 座独立三维建筑奇观，支持 `F` 全屏、`N` 开启 3 分钟控时提词器。
3. **TokenPay（Token 钱包 / TokenDance）官方双模接入**：
   - 官方 App ID：`01MA657SZZ0HA2ZH0X05TFC4X1`
   - 唯一归因 URL：`https://tokendance.space/apps/01MA657SZZ0HA2ZH0X05TFC4X1`
   - 托管模式走 `window.tokendance.fetch('/v1/chat/completions')`；本地/自托管走 **S256 PKCE OAuth + 服务端内存持 Key（零 `localStorage`）+ `X-App-URL` + `TokenDance-Recovery-Action` 三分支自愈** + 底部主控台任意对话实时扣费。
4. **松果 CAM 真机已升级部署（`192.168.79.164`）**：
   - 已升级至官方 OTA **`1.1.12` (O5 Harness)**；板端已运行 `/root/jarvis_vision_svc.py`（`:8090`），支持 `/capture_and_describe`、`/analyze_jpeg` 以及 `/fpv/start`、`/fpv/stop`、`/fpv/frame.jpg`（独立主线程子进程写入 `/dev/shm/moss_fpv.jpg`，同步 `cam.close()` 彻底规避 `AX_POOL` 崩溃）。
   - `bridge/bridge_server.py` 已内置 `ProxyHandler({})` 直连 opener，彻底避免本机 Clash/VPN 拦截局域网硬件请求。

---

## 2. 小车已通手机端 →「小车 + 松果 + 小猫 MOSS」三端串联具体路径

> **核心结论**：既然小车板子（WHEELTEC C30D）已经能连手机端，说明 **12V 电池、4 颗电机接线、红色电机使能开关、以及 `9600bps` APP 控制协议全部通了**！  
> **物理上**：松果 CAM 用魔术贴/弹力绷带绑在小车顶板（前缘垫高 `+12°` 仰角，独立充电宝供电），**不要把松果用杜邦线硬焊到电机板上**。  
> **逻辑上**：三端连同一部手机热点，统一汇聚到小猫 MOSS 中枢（`:8765`）：

```text
  ① 松果 CAM（车顶：看画面 FPV + 听语音 O5） ──(Wi-Fi HTTP)──┐
                                                              ▼
  ② 小猫 MOSS 中枢（Mac :8765：3D 指挥舱 + 比例摇杆 + TokenPay）
                                                              │ (二选一串口链路)
                                                              ▼
  ③ 小车底盘（WHEELTEC R1 + C30D，c30d_driver.py 自动将比例摇杆 vx/vz 翻译为 A~H/Z 指令！）
```

### 路线 1（最快 · 3 分钟免接线，录真车演示视频首选）：Mac 蓝牙直接接管小车
1. **手机先断开小车蓝牙**（经典蓝牙 SPP 为 1 对 1 独占）。
2. Mac 打开 `系统设置 → 蓝牙` 配对小车蓝牙（如 `BT04A` / `HC-05`，PIN `1234`），终端查串口名：`ls /dev/cu.*`。
3. 垫高车轮悬空后，在 Mac 直接运行车端驱动（连 `8001` 对接中枢）：
   ```bash
   python3 rover_x5/rover_api.py --port 8001 --driver app --serial-port /dev/cu.<小车蓝牙名> --tracker sim
   ```
4. 打开 `http://127.0.0.1:8765/` → 拖右下角**比例摇杆**（或按 `WASD`）真车立刻跟着走，松手即停；点 **`开启松果 FPV → 3D 投屏`** 即可看着车顶松果第一视角开真车！  
*(注：若小车为低功耗 BLE 蓝牙不生成 `/dev/cu.*`，直接切下面路线 2 用 USB-TTL 有线接，更稳零延迟。)*

### 路线 2（12/20 路演主力 · 完整双脑自主追踪）：地瓜 RDK X5 + USB-TTL 接 C30D
1. **3 根杜邦线接线**：
   - ⚠️ **务必先拔掉 C30D 板上的蓝牙小模块**（否则与 UART2 抢串口）。
   - USB-TTL 插地瓜 X5 USB 口，只接 3 根线到 C30D UART2：`TX → RX`、`RX → TX`、`GND → GND`（🚫 **严禁接 VCC/5V 防电源倒灌烧芯片**）。
   - *(无线备选：保留蓝牙模块，在 X5 上执行 `sudo rfcomm bind 0 <蓝牙MAC> 1` 绑定 `/dev/rfcomm0`。)*
2. **X5 上悬空体检并启动车端服务**：
   ```bash
   cd rover_x5
   sudo chmod 666 /dev/ttyUSB* /dev/ttyACM* /dev/rfcomm0 2>/dev/null || true
   python3 hardware_doctor.py --mode app --port auto --twitch
   python3 rover_api.py --host 0.0.0.0 --port 8000 --driver app --serial-port auto --tracker badge_color --badge-preset orange
   ```
   *(若接 UART3 ROS 串口追求连续无级调速，将 `--driver app` 改为 `--driver ros` 即可。)*
3. **小猫 MOSS 绑定真车**：打开 `http://127.0.0.1:8765/` → 点顶栏 **`硬件链路`** → 将 `RDK-X5 地址` 改为 `http://<X5_IP>:8000` 点 **`同步`**，三端瞬间合体！

---

## 3. 给队友「产品经理 Agent」的打磨指引（PM Handoff）

欢迎接手打磨！当前核心定位与叙事主轴已确立为：
- **产品名**：**`小猫 MOSS · 具身空间操作系统`**
- **叙事升维（切忌降维成纯“找猫玩具”）**：以「找猫 / 找人」作为最接地气的**高频情感痛点切入口**，自然升维至**「打破屏幕边界的个人具身空间操作系统 / 反向元宇宙第一入口」**——让个人 AI（电影级具身数字伙伴）不再困在聊天框里，而是拥有**眼睛（松果 CAM）+ 四肢（R1 战车）+ 独立经济结算权（TokenPay 按次微支付）**。
- **建议产品经理 Agent 重点打磨的文件**：
  1. 商业计划书：[`docs/BUSINESS_PLAN.md`](./docs/BUSINESS_PLAN.md)
  2. 3 分钟路演逐字稿与故事弧线：[`docs/STORY_AND_PITCH_SCRIPT.md`](./docs/STORY_AND_PITCH_SCRIPT.md)
  3. 评委/投资人 20 问防御宝典与提交 SOP：[`docs/SUBMISSION_SOP_AND_20QA_WARBOOK.md`](./docs/SUBMISSION_SOP_AND_20QA_WARBOOK.md)
  4. 多赛道 Gallery 提交文案包：[`docs/MULTI_TRACK_SUBMISSION_KIT.md`](./docs/MULTI_TRACK_SUBMISSION_KIT.md)
  5. 动态路演 PPT 文案与节奏：[`pitch-deck/index.html`](./pitch-deck/index.html)
  6. 指挥舱交互文案与信息架构微调：[`web/index.html`](./web/index.html)

### ⚠️ 打磨期间绝对不可破坏的 5 条工程铁律
1. **严禁改动 TokenPay 归因绑定**：保留 `https://tokendance.space/apps/01MA657SZZ0HA2ZH0X05TFC4X1`、`X-App-URL` 归因头、`TokenDance-Recovery-Action` 恢复逻辑，以及「Key 仅驻留内存、绝不写 `localStorage`」规范。
2. **静态托管路径规范**：`web/index.html` 内不得写入任何根路径 `/assets/...` 或 `/pitch/`（必须使用相对路径 `./assets/...`），以确保重新打包上传 TokenDance 静态托管零报错。
3. **品牌一致性**：统一使用 **`小猫 MOSS`**，不要回退到旧代称；且不要用仅含少量字符的子集字体 `DisplayCJK` 渲染含“小猫”字样的标题（使用 `--sans`）。
4. **移动端零重叠**：修改 `web/index.html` 样式后务必校验 `390×844` 视口下 `.topbar` / `#mobileTabs` / `.wing` / `.console-dock` 保持 **0px 重叠、0 裁切**。
5. **零密钥提交**：切勿将任何 `sk-*` API Key、私钥、个人 Gallery 邀请链接或现场抓拍原图 `rover_x5/target_ref.jpg` 提交到公开仓库。

---

## 4. 核心接口契约速查

### A. `bridge_server.py`（`:8765`）主要接口
| 方法 & 路径 | 作用 | 关键参数 / 返回 |
| :--- | :--- | :--- |
| `GET /api/state` | 全量状态轮询 | `rover`（状态/电压/轮速/IMU/距离）、`core`、`x5_online`、`events` |
| `POST /api/bounty/dispatch` | 下发追踪/急停任务 | `{"action": "find"\|"stop", "target_name", "target_class", "target_note"}` |
| `POST /api/rover/manual` | 比例摇杆 / WASD 遥控 | `{"cmd": "joystick"\|"stop", "vx_mps": -0.6..0.6, "vz_rads": -1.6..1.6, "duration_ms": 340}` |
| `POST /api/rover/config` | 热切 X5 视觉策略（免重启） | `{"tracker_mode": "badge_color"\|"face_photo"\|"person_motion"\|"sim", "badge_preset": "orange"\|...}` |
| `POST /api/fpv/start` / `stop` | 启停松果内存盘 FPV 前视流 | 启动返回 `200`；O5 占用摄像头时返回 `409` |
| `GET /api/fpv/frame.jpg` | 统一 FPV 画面帧（带自动回退） | 返回 JPEG，响应头 `X-FPV-Source: pineacam \| rover` |
| `POST /api/pineacam/capture_describe` | 松果直拍 + `MiniCPM-V` 自动特征提取 | 返回 `visual_signature`, `target_class`, `badge_preset`, `image_base64` |
| `POST /o5/dispatch_rover` · `/o5/control_core` · `/o5/target_locked` | 松果 O5 Harness 前台 HTTP 工具回调 | 语音直接派车 / 切换 3D 核心光谱 / 汇报锁定 |

### B. 全套文档索引
- 硬件 15 分钟联调手册：[`HARDWARE_INTEGRATION_PLAYBOOK.md`](./HARDWARE_INTEGRATION_PLAYBOOK.md)
- 完整商业计划书 BP：[`docs/BUSINESS_PLAN.md`](./docs/BUSINESS_PLAN.md)
- 提交前 SOP 质检表 & 20 问防御宝典：[`docs/SUBMISSION_SOP_AND_20QA_WARBOOK.md`](./docs/SUBMISSION_SOP_AND_20QA_WARBOOK.md)
- 产品架构说明书与投资人问答：[`docs/PRODUCT_MANUAL_AND_INVESTOR_QA.md`](./docs/PRODUCT_MANUAL_AND_INVESTOR_QA.md)
- 3 分钟舞台逐字稿：[`docs/STORY_AND_PITCH_SCRIPT.md`](./docs/STORY_AND_PITCH_SCRIPT.md)
- 四赛道投稿包：[`docs/MULTI_TRACK_SUBMISSION_KIT.md`](./docs/MULTI_TRACK_SUBMISSION_KIT.md)
