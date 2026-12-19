# 科大讯飞 AStudio 集成实战手册（5 分钟跑通 `/init` 溯源 + 搞笑诺贝尔交互短论文）

> **目标赛道**：科大讯飞 **AStudio 科研赛道 — 方向六「搞笑科研实验室」**（同步兼容开放赛道，助力申请 **2W 硬件 / 10W Agent 赞助积分**）  
> **配套 Skill 清单**：`astudio-pack/jarvis_rover_skill.json`  
> **核心理念**：用最硬核的机器人实机遥测（松果 CAM + 地瓜 RDK X5 + WHEELTEC C30D 编码器/12V 电压日志），结合 AStudio `Spark-X2.6` 与 `/init` 完整溯源，一本正经地生成让人爆笑又赞叹的交互式短论文——《黑客松主办方捕获动力学实证研究》。

---

## 一、明天上午 5 分钟极速操作清单

### Step 1 · 打开 AStudio 并执行 `/init`（保留真实初始化溯源！）
1. 启动本地 **科大讯飞 AStudio**，将工作目录指向本项目根目录：
   ```text
   /Users/mlx/.gemini/antigravity/scratch/hackflows-jarvis-rover
   ```
2. 在模型选择器中切换至 **`Spark-X2.6`**。
3. 在 AStudio 对话框直接输入并运行：
   ```text
   /init
   ```
   > **为什么要先跑 `/init`？**  
   > 评委非常看重是否真实使用 AStudio 原生科研工作流。执行 `/init` 会自动扫描仓库结构（`bridge/`、`rover_x5/`、`pineacam/`、`web/`、`astudio-pack/`）并沉淀可核验的工程上下文与执行溯源记录，**请顺手截一张 `/init` 完成后的界面图备查！**

---

### Step 2 · 采集一份真实战车遥测快照（实机或仿真均可）
确保本地中枢正在运行（如已连好地瓜 X5，加上 `--x5-url http://<X5_IP>:8000`）：
```bash
python3 bridge/bridge_server.py --port 8765
```
跑完一次「寻找主办方」演示后，导出实时 JSON 快照给 AStudio 分析：
```bash
curl -s http://127.0.0.1:8765/api/state > astudio-pack/live_telemetry_snapshot.json
```
> 若明天上午时间极紧、小车还在充电，也可直接让 AStudio 读取 `astudio-pack/jarvis_rover_skill.json` 中内置的 `baselineExperimentDataset`，并在报告中诚实标注数据来源。

---

### Step 3 · 导入 Skill 清单并用 `Spark-X2.6` 生成交互式搞笑诺贝尔短论文
在 AStudio 中挂载/引用 `astudio-pack/jarvis_rover_skill.json`（若当前 AStudio 版本使用技能导入菜单，选择 JSON 导入该文件；或直接在对话中通过 `@astudio-pack/jarvis_rover_skill.json` 引用），然后复制粘贴下面这段 **一键科研提示词**：

```text
请严格按照 @astudio-pack/jarvis_rover_skill.json 中定义的角色与工具规范，结合 @astudio-pack/live_telemetry_snapshot.json（如不存在则使用 Skill 中的 baselineExperimentDataset 并如实注明），为我们的 HackFlows·S1 具身硬件项目《小猫 MOSS· 具身悬赏追踪战车 (JARVIS-ROVER OS)》完成以下两项产出：

1. 【严谨捕获动力学统计分析】
   - 计算平均捕获收敛时间 T_capture、平均逼近速度 v_avg、0.45m 礼貌刹停绝对误差、12V 电池总线平均压降；
   - 结合 TokenPay 周末五折实测单次成本 ¥0.00023，计算“每 1 元人民币科研经费可完成的主办方捕获实验次数”；
   - 列出「声音刹车效应（松果 CAM builtin:zh-male-deep 低沉男声喊话后目标主动停步概率）」与「亮色 Staff 胸牌反光锁定增益」的科学讨论。

2. 【生成单文件可交互搞笑诺贝尔短论文】
   - 在 astudio-pack/ 目录下生成 `ignobel_organizer_capture_paper.html`（零外部 CDN、深色科幻学术风、支持点击切换不同实验分组查看 Canvas/SVG 距离收敛曲线 r(t)、含实时“经费换算计算器”与 AStudio /init + Spark-X2.6 科研溯源徽章）；
   - 同时输出一段 300 字以内的学术摘要（中英双语），方便我们直接粘贴进 AStudio 赛道提交页！
```

---

## 二、Skill 工具接口一览（`jarvis_rover_skill.json`）

| 工具名 (`tool.name`) | 类型 / 端点 | 功能说明 |
| :--- | :--- | :--- |
| `fetch_rover_telemetry` | `GET http://127.0.0.1:8765/api/state` | 实时拉取战车状态、RDK X5 视觉置信度、偏航角、距离及最近 12 条追捕事件日志 |
| `dispatch_bounty_experiment` | `POST http://127.0.0.1:8765/api/bounty/dispatch` | 在 AStudio 中直接触发一次受控捕获实验（`find` / `stop` / `celebrate`） |
| `compute_capture_dynamics` | `LOCAL_COMPUTE` | 基于多组实验遥测计算收敛时间、0.45m 刹停精度、电压降与单次经费效率 |
| `render_ignobel_minipaper` | `LOCAL_GENERATE` | 生成可交互 HTML / Markdown 搞笑诺贝尔短论文并附带 `/init` 溯源标记 |

---

## 三、评委核验提交证据包（上交前 3 项必截屏）

1. **AStudio `/init` 执行溯源截图**：展示在 `Spark-X2.6` 下初始化 `hackflows-jarvis-rover` 工程的真实对话与文件扫描记录；
2. **Skill 调用与数据分析截图**：展示读取 `jarvis_rover_skill.json` 及真实 `live_telemetry_snapshot.json` 遥测日志的过程；
3. **交互短论文成品截图**：浏览器打开生成的 `astudio-pack/ignobel_organizer_capture_paper.html`（或直接配合 `pitch-deck/index.html` 第 7 页交互预览展示），画面保持纯净无杂乱水印。

---

## 四、安全与真实性承诺

- 本目录所有配置文件与脚本 **零 API Key、零私有 Token**；
- 论文中标注的所有硬件参数均与实体小车（`MaixCAM2` AX630C + `RDK X5` + `WHEELTEC C30D STM32F407VET6 / R1`）完全一致，实机遥测与基线对照数据清晰区分，绝不编造虚假数据。
