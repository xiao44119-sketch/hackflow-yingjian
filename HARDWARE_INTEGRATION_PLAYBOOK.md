# WHEELTEC R1 + C30D + 地瓜 RDK X5 + 松果 CAM 晨间 15 分钟极速联调手册

> **适用对象**：Finn & WeiJia777（HackFlows·S1 冠军战队）  
> **硬件配置**：WHEELTEC R1 4WD（4× MG310 编码器电机 1:30 / 1560 ticks/rev）+ **C30D (L150Pro STM32F407VET6 + AT8236)** 下位机 + **地瓜 RDK X5** + **OpenBMB 松果 CAM (MaixCAM2 / O5 Harness)**  
> **目标**：上电 → 接线 → 体检 → 点动 → 联车 → 语音悬赏闭环，**< 15 分钟零猜谜、零烧芯片！**

---

## 一、上电前 30 秒安全铁律（严防烧毁 AT8236 驱动芯片！）

请逐项打勾，**漏一项禁止通电跑代码**：

- [ ] **1. 垫高底盘悬空车轮**：首次跑任何驱动测试前，用包装盒/木块将 R1 底盘垫起，使 4 个轮子完全离地悬空，防止误指令导致车轮顶墙堵转、瞬间烧毁 `AT8236` 驱动芯片。
- [ ] **2. 核验 `E3Z6S` 12V 电池电压**：
  - 满电电压：**12.6V**；健康运行：**11.0V ~ 12.6V**；
  - 警戒阈值：**< 10.5V**（`hardware_doctor.py` 与指挥舱会自动报红）；
  - 保护截止：**9.0V ~ 10.0V**（**低于 10.0V 时 C30D 电机将拒绝启动！**）；
  - **严禁边充边跑**：C30D 充放电共口，充电时必须关闭主电源且拔掉负载！
- [ ] **3. 拨开 C30D 左上角红色「电机使能开关」至 `ON`**：
  - 通电后盯住 C30D 板载 OLED 屏幕**中下方**：
    - 显示 `O N` = 电机驱动使能（正常可转）；
    - 显示 `OFF` = 电机锁死（串口再怎么发指令轮子都不会动！）。
- [ ] **4. 内置软件看门狗兜底**：`c30d_driver.py` 自带 **1.5 秒安全看门狗**——若连续 1.5s 未收到新运动刷新，自动补发两次硬件急停（`0x5A` 或全零速度帧），杜绝飞车撞人。

---

## 二、两种串口联调方案 & ASCII 物理接线图

### 方案选型对比（现场强烈推荐先走 **路线 A**！）

| 维度 | 路线 A：UART2 APP 协议（**强烈推荐·5分钟跑通**） | 路线 B：UART3 ROS 串口协议（进阶闭环） |
| :--- | :--- | :--- |
| 刷机要求 | **零刷机！** C30D 开机默认即 APP 控制模式 | 需确认 C30D 已处于 ROS 串口控制模式 |
| 串口与波特率 | **UART2**（或蓝牙 `BT04A` PIN `1234`），**`9600 bps`** | **UART3**，**`115200 bps`** |
| 下行指令 | 1 字节 ASCII：`A`前进 / `E`后退 / `G`左旋 / `C`右旋 / `X`加速 / `Y`减速 / `Z`急停 | 11 字节帧：`0x7B 0x00 0x00 vx(2B) vy(2B) vz(2B) bcc_xor 0x7D` |
| 上行遥测 | `{A<左轮>:<右轮>:<电压/电量>:<俯仰>}$` 与 `{B<Roll>:<Pitch>:<Yaw>}$` | 24 字节帧（含 `flag_stop`、三轴速度、IMU 加速度/陀螺仪、电池 mV） |
| 驱动参数 | `--driver app --serial-port auto` | `--driver ros --serial-port auto` |

> **路线 A 关键防坑**：若使用 USB-TTL 有线插到 C30D 的 **UART2**，务必**先拔掉板子上的 `BT04A` 蓝牙小模块**，否则蓝牙模块会与 USB-TTL 抢占 UART2 导致收不到数据或乱码！若想无线蓝牙直连，可在 X5 上配对 `BT04A`（PIN `1234`）后绑定 `/dev/rfcomm0`：
> ```bash
> sudo rfcomm bind 0 <BT04A_MAC_ADDRESS> 1
> ```

### ASCII 完整系统接线与供电图

```text
                    +---------------------------------------------------+
                    |  OpenBMB 松果 CAM (MaixCAM2 · O5 Harness 慢脑)      |
                    |  [顶板弹力绷带/魔术贴固定 · +12° 仰角朝前]            |
                    |  Wi-Fi 热点 ---> Mac 中枢 (http://<MAC_IP>:8765)   |
                    +-------------------------+-------------------------+
                                              | 独立 5V Type-C 供电 (充电宝更稳)
                                              v
+---------------------------------------------+--------------------------------+
|  地瓜 RDK X5 (快脑 · 10 TOPS · Ubuntu · rover_api.py :8000)                  |
|  [USB口 1] ---> USB 摄像头 /dev/video0 (朝前平视或微仰)                       |
|  [USB口 2] ---> USB-TTL 模块 (CH340/CP2102 -> /dev/ttyUSB0)                  |
|  [5V 供电] <--- C30D Type-C 5V 输出 (注意: 若大油门瞬时掉压重启，改接独立充电宝) |
+-----------------------------+------------------------------------------------+
                              |  3根杜邦线 (严禁接 5V/VCC 防倒灌！只接 TX/RX/GND)
                              |    USB-TTL TX  --------->  C30D RX
                              |    USB-TTL RX  <---------  C30D TX
                              |    USB-TTL GND ----------  C30D GND
                              v
+------------------------------------------------------------------------------+
|  WHEELTEC C30D 主控板 (STM32F407VET6 + AT8236 ×2)                             |
|  [左上角红开关] 电机使能 = ON (OLED 中下必须显示 O N)                          |
|  [UART2 · 9600bps]  <-- 路线 A (先拔 BT04A 蓝牙模块)                          |
|  [UART3 · 115200bps]<-- 路线 B (ROS 精确速度闭环)                             |
|  [12V 电源口] <======== E3Z6S 12V 锂电池 (12.6V满电 / >10.5V健康 / 禁边充边跑)  |
+---------+--------------------+--------------------+--------------------+-----+
          | M1 (左前)          | M2 (左后)          | M3 (右前)          | M4 (右后)
          v                    v                    v                    v
       [MG310+编码器]       [MG310+编码器]       [MG310+编码器]       [MG310+编码器]
```

---

## 三、松果 CAM 车载机械安装规范（+12° 黄金仰角）

WHEELTEC R1 底盘离地高度仅约 **14~16 cm**，如果松果 CAM 水平（0°）安装，镜头在 2 米外只能拍到评委的小腿和鞋子，无法触发人脸/胸牌视觉确认！

1. **底座固定**：在 R1 顶板重心居中偏前位置贴 3M 双面防滑硅胶垫，用**宽弹力绷带 / 扎带 / 魔术贴**交叉绑紧松果 CAM 机身（注意**避开底部麦克风孔与两侧散热槽**）。
2. **+12° 仰角垫片**：在松果底座**前缘**垫入一块约 `6 ~ 8 mm` 厚的折叠海绵/亚克力楔块，使镜头向上仰起 **+10° ~ +15°（推荐 +12°）**：
   - `1.5m` 处视轴高度约 `0.48m` → 视场覆盖身高 `0.3m ~ 1.65m`（完整涵盖胸牌与半身）；
   - `2.5m` 处视轴高度约 `0.70m` → 完整框住站立主办方的胸牌与人脸！
3. **防震与防回声**：机身底部加垫泡棉减少 4WD 行进振动；确认已运行 `pineacam/apply_jarvis_o5.sh` 将音量设为 `55`（防喇叭震动干扰麦克风打断）。
4. **路演锁死 OTA**：演示前务必在松果 SSH 执行：
   ```bash
   bash /root/demo_guard.sh lock
   ```

---

## 四、30 秒硬件体检与安全点动验证（`hardware_doctor.py`）

把 `rover_x5/` 目录拷贝到地瓜 RDK X5 后，执行以下 3 步（确保**轮子已垫高悬空**）：

### Step 1：一次配好串口权限与可选依赖
```bash
# 加入 dialout 串口权限组（首次配置后需重新 SSH 登录或执行 newgrp dialout）
sudo usermod -aG dialout $USER
newgrp dialout

# 可选但推荐（不装也能靠内置 POSIX termios 跑串口！）
pip3 install pyserial opencv-python-headless numpy
```

### Step 2：运行 30 秒体检（读电池电压 + IMU + 编码器）
```bash
cd ~/hackflows-jarvis-rover/rover_x5

# 路线 A (UART2 APP 9600bps)
python3 hardware_doctor.py --mode app --port auto

# 若走路线 B (UART3 ROS 115200bps)
python3 hardware_doctor.py --mode ros --port auto
```
**验收标准**：
- `[OK]` 扫描到 `/dev/ttyUSB0`（或 `/dev/rfcomm0`）且显示 `R/W 可用`；
- `[OK]` 收到 C30D 遥测帧（`rx_packets > 0`）；
- `[OK]` 电池电压显示 **`11.0V ~ 12.6V`**（若 `< 10.5V` 立刻换满电电池！）。

### Step 3：悬空安全点动测试（左右各转 0.25s + 自动刹停）
```bash
python3 hardware_doctor.py --mode app --port auto --twitch
```
**验收标准**：悬空状态下四轮短促左旋 0.25s → 停顿 → 右旋 0.25s → 立即停稳；终端显示峰值编码器读数 `> 0 mm/s`。若指令发出但轮子不动，第一时间抬头看 C30D 左上角**红色使能开关**与 **OLED 电压**！

---

## 五、全链路一键启动命令速查

> **网络黄金建议**：Mac、地瓜 RDK X5、松果 CAM **全部连同一部手机的 5GHz 个人热点**（如 iPhone 热点），避开黑客松会场公共 Wi-Fi 的 AP 隔离与丢包！

### 1. 地瓜 RDK X5 启动车端服务 (`rover_api.py`)
```bash
cd ~/hackflows-jarvis-rover/rover_x5

# 推荐实机配置：UART2 APP 驱动 + 挂绳/胸牌颜色追踪（30 FPS 最稳！）
python3 rover_api.py --host 0.0.0.0 --port 8000 \
  --driver app --serial-port auto --tracker badge_color --badge-preset orange

# 可选热切换视觉策略（无需重启服务！）：
#   badge_color   : 追踪橙/琥珀/青/绿/红高对比主办方挂绳或胸牌（舞台强光最稳）
#   face_photo    : 对比指挥舱上传的 target_ref.jpg 人脸/特征直方图
#   person_motion : OpenCV HOG 行人 + 运动检测
#   sim           : 纯仿真演示
```

### 2. Mac 启动局域网中枢 (`bridge_server.py`)
```bash
cd /Users/mlx/.gemini/antigravity/scratch/hackflows-jarvis-rover

# 将 <X5_IP> 换成 RDK X5 的局域网 IP（在 X5 上执行 hostname -I 查看）
python3 bridge/bridge_server.py --port 8765 --x5-url http://<X5_IP>:8000
```
启动后即可打开：
- **3D 全息悬赏指挥舱**：`http://127.0.0.1:8765/`
- **路演 Pitch Deck**：`http://127.0.0.1:8765/pitch/`
- **车载实时视觉 HUD**：`http://127.0.0.1:8765/api/rover/snapshot.jpg`

### 3. 松果 CAM 注入小猫 MOSS配置（首次或换热点 IP 时执行一次）
```bash
# 先在松果屏幕退出 O5 Harness 回到首页，然后 SSH 登录（密码 sipeed）
bash apply_jarvis_o5.sh <MAC_LAN_IP> builtin:zh-male-deep
bash demo_guard.sh lock
```

### 4. 上台前 10 秒 `curl` 闭环验证
```bash
# 检查全链路状态（确认 x5_online=true、battery_v > 11.0）
curl -s http://127.0.0.1:8765/api/state | python3 -m json.tool | head -n 35

# 热切换视觉模式示例（例如切到主办方照片追踪）
curl -s -X POST http://127.0.0.1:8765/api/rover/config \
  -H 'Content-Type: application/json' \
  -d '{"tracker_mode":"face_photo"}'

# 紧急刹停验证
curl -s -X POST http://127.0.0.1:8765/api/rover/stop -H 'Content-Type: application/json' -d '{}'
```

---

## 六、三层路演防翻车应急预案（3-Tier Contingency Plan）

路演舞台灯光复杂、评委走动快、会场 Wi-Fi 易拥堵。团队严格按以下三层热降级策略执行，**确保任何极端突发下 3 秒内无缝接管，观众全程零感知**：

### Tier 1：满血实车自主追击（主方案）
- **配置**：`--driver app`（或 `ros`）+ `--tracker badge_color`（给主办方递一枚高饱和橙/青色挂绳或胸牌）或 `face_photo` + 松果 O5 全双工语音 + TokenPay 五折真支付。
- **流程**：评委/主办方对着松果说「小猫 MOSS，去找主办方！」→ 松果调用 `/o5/dispatch_rover` → 3D 大屏切青色扫描态 → R1 实车原地扫描锁定 → 直线逼近到 0.5m 处自动刹停 → 松果镜头复核触发 `/o5/target_locked` 播报毒舌彩蛋台词 + 自动写入 `experiment_runs[]`！

### Tier 2：舞台强逆光 / 人群遮挡半自动副驾接管（秒切兜底）
- **触发条件**：现场背光过强、镜头被观众脚挡住导致识别抖动。
- **应对**：
  1. 副驾（WeiJia777）一键调用 `POST /api/rover/config` 切到 `badge_color` 或直接用指挥舱**手动方向键（前/后/左/右/急停）**微调实车开到主办方面前；
  2. 抵近后按指挥舱「**现场锁定确认**」或对着松果说「看到目标了」，立刻联动 3D 全息核爆红凯旋特效与实验战报落盘！

### Tier 3：极端断电 / 场馆 Wi-Fi 瘫痪终极零翻车方案
- **触发条件**：电池掉到 10V 以下、或 X5 临时失联。
- **应对**：
  1. `bridge_server.py` 无需重启，**内置 C30D 物理仿真器自动无缝接管**（依然输出真实结构的电池 `12.4V`、编码器速度 `mm/s`、IMU 姿态角与战术雷达 `/api/rover/snapshot.jpg`）；
  2. 指挥舱保持完整 3D 全息交互、TokenPay 真实五折悬赏令生成、卡片 PNG 导出与实验数据记录，同时切换 `/pitch/` 完整路演！

---

## 七、60 秒高频故障速查表

| 现象 | 99% 原因 | 立即解决动作 |
| :--- | :--- | :--- |
| 串口连上了但车轮完全不转 | ① 左上角红色使能开关在 `OFF` ② 电池低于 `10.0V` | 拨红开关到 `ON`（看 OLED 显示 `O N`）；换满电 `12.6V` 电池 |
| `hardware_doctor` 提示 `rx_packets=0` | ① TX/RX 接反未交叉 ② 没接 GND ③ `BT04A` 蓝牙插着占用了 UART2 | 交叉 TX↔RX 并接共地 GND；拔掉 `BT04A` 蓝牙模块；确认 APP=9600 / ROS=115200 |
| `Permission denied: /dev/ttyUSB0` | 当前用户不在 `dialout` 组 | `sudo usermod -aG dialout $USER && newgrp dialout`（临时急救：`sudo chmod 666 /dev/ttyUSB0`） |
| 车轮一加速地瓜 RDK X5 就黑屏重启 | C30D 5V 输出在 4 电机大电流起步时瞬间拉低电压 | 给 RDK X5 改用**独立 5V/3A 充电宝**供电，C30D 与 X5 之间只保留串口 TX/RX/GND！ |
| 车开起来停不下来 | 看门狗未触发或发了持续指令 | 立刻拍指挥舱红色「急停」或拨掉 C30D 左上角红色使能开关（硬件一秒物理断电） |
| 视觉一直旋转找不到人 | 灯光偏色或目标太远 | 调用 `/api/rover/config` 切换 `badge_preset`（`orange`/`cyan`/`green`）或切 `person_motion` |
