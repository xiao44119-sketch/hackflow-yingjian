#!/usr/bin/env bash
# 一键在松果 CAM 上写入「小猫 MOSS悬赏战车」O5 Harness 配置
# ⚠️ 运行前务必先在松果屏幕上退出 O5 Harness 回到首页！
# 用法（在松果 SSH 里，或在 Mac 上执行）：
#   bash apply_jarvis_o5.sh <你的Mac局域网IP> [音色名或板上WAV路径]
# 示例：
#   bash apply_jarvis_o5.sh 172.20.10.2 builtin:zh-male-deep
#   bash apply_jarvis_o5.sh 172.20.10.2 /root/jarvis_voice.wav

set -euo pipefail

MAC_IP="${1:-172.20.10.2}"
VOICE="${2:-builtin:zh-male-deep}"
BRIDGE_BASE="http://${MAC_IP}:8765"
EXAMPLE="/maixapp/modelbest/current/apps/map_omni_cam2/config.example.json"
TARGET="/root/o5_config.json"

if [ ! -f "$EXAMPLE" ]; then
  echo "❌ 未找到默认配置模板 $EXAMPLE，请先确认已完成 OTA 升级出 O5 Harness！"
  exit 1
fi

if [ -f "$TARGET" ]; then
  cp "$TARGET" "${TARGET}.bak.$(date +%H%M%S)"
fi

cp "$EXAMPLE" "$TARGET"

python3 - "$TARGET" "$BRIDGE_BASE" "$VOICE" <<'PY'
import json, sys

target, bridge_base, voice = sys.argv[1], sys.argv[2], sys.argv[3]
with open(target, "r", encoding="utf-8") as f:
    cfg = json.load(f)

# 1. 音色 + 极简干脆的小猫 MOSS人设（强约束 <=20 字，解决回复太长显得卡顿）
cfg.setdefault("foreground", {})
cfg["foreground"]["voice"] = voice
cfg["foreground"]["protocolVersion"] = "5"
cfg["foreground"]["omniMode"] = "video"
cfg["foreground"]["mode"] = "omni"
cfg["foreground"]["taskPrompt"] = (
    "你是搭载在自主追踪战车顶部的赛博小猫形态的实体智能核心「小猫 MOSS」。"
    "核心纪律：所有口头回复必须极度干脆利落，绝对不超过20个字、只说一句话，禁止寒暄和客套废话！"
    "当用户让你寻找主办方、评委、水瓶、猫咪或任何目标，或者让你停车时，立刻调用 dispatch_bounty_rover 工具并简短确认；"
    "当你通过镜头亲眼确认看到了正在寻找的目标人物或物品，立刻调用 report_target_locked 工具；"
    "当用户让你切换全息形态或颜色时，立刻调用 control_holo_core 工具。"
)

# 2. 匹配 1.1.12 扬声器增益标定（默认 14，设 18 清晰宏亮且不破坏 swref_axfixed 回声消除，确保随时秒级打断！）
cfg.setdefault("audio", {})
cfg["audio"]["outputVolume"] = 18
cfg["audio"]["echoCancel"] = True
cfg["audio"]["micGateWhilePlaying"] = False

# 3. 启用跨会话记忆（记住来过展台的评委和主办方）
cfg.setdefault("foregroundMemory", {})
cfg["foregroundMemory"]["enabled"] = True

# 4. 挂载 3 个极简 HTTP 自定义工具（全部放前台 foreground: true 实现零延迟触发）
cfg.setdefault("tools", {}).setdefault("custom", {})
cfg["tools"]["custom"]["http"] = [
    {
        "name": "dispatch_bounty_rover",
        "description": "向底下的地瓜X5战车和3D全息指挥舱下达寻物追踪或紧急停车指令。",
        "url": f"{bridge_base}/o5/dispatch_rover",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["find", "stop", "celebrate"],
                    "description": "find=开始寻物追踪，stop=紧急停车，celebrate=找到后庆祝"
                },
                "target_name": {
                    "type": "string",
                    "description": "要寻找的目标中文名称，如：HackFlows主办方、评委、冰美式、猫咪"
                },
                "target_class": {
                    "type": "string",
                    "enum": ["person", "bottle", "cup", "cat", "cell phone"],
                    "description": "对应视觉识别大类"
                },
                "target_note": {
                    "type": "string",
                    "description": "外观特征补充说明"
                }
            },
            "required": ["action", "target_name"]
        },
        "foreground": True,
        "background": True,
        "timeoutSeconds": 8
    },
    {
        "name": "control_holo_core",
        "description": "实时控制大屏上3D全息小猫 MOSS 神经球的颜色光谱和展开度。",
        "url": f"{bridge_base}/o5/control_core",
        "parameters": {
            "type": "object",
            "properties": {
                "spectrum": {
                    "type": "string",
                    "enum": ["amber", "cyan", "crimson"],
                    "description": "amber=暖金琥珀，cyan=战术扫描青，crimson=高能赤金红"
                },
                "expand": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "神经球皮质展开程度 0~1"
                },
                "voice_line": {
                    "type": "string",
                    "description": "同步显示在大屏HUD上的简短播报文案"
                }
            },
            "required": ["spectrum"]
        },
        "foreground": True,
        "background": False,
        "timeoutSeconds": 5
    },
    {
        "name": "report_target_locked",
        "description": "当你从摄像头亲眼看到并确认命中目标主办方或物品时，立刻向全息指挥舱汇报锁定成功。",
        "url": f"{bridge_base}/o5/target_locked",
        "parameters": {
            "type": "object",
            "properties": {
                "target_name": {"type": "string", "description": "已锁定的目标名称"},
                "note": {"type": "string", "description": "现场一句简短幽默播报"}
            },
            "required": ["target_name"]
        },
        "foreground": True,
        "background": True,
        "timeoutSeconds": 5
    }
]

with open(target, "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)

print(f"✅ 已写入 {target}")
print(f"   - 音色: {voice}")
print(f"   - 输出音量: 18 (1.1.12 精准防回声标定，确保秒级打断)")
print(f"   - 桥接地址: {bridge_base}")
print("👉 现在请回到松果屏幕点开 O5 Harness -> 开始，直接喊「小猫 MOSS，去找主办方！」")
PY
