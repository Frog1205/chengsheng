"""Scene presets for the four video types this studio is built around."""

from __future__ import annotations

PRESETS = [
    {
        "id": "talking",
        "name": "真人口播",
        "kicker": "个人 IP",
        "summary": "温暖、口语，像在跟朋友说话。",
        "style": "像跟朋友聊天，语气温暖、口语化，句子之间有自然的停顿，不要播音腔。",
        "edgeStyles": ["chat", "friendly", "gentle", "cheerful"],
        "ratePct": -6,
        "pitchHz": 2,
        "volumePct": 0,
        "voices": {
            "edge": "zh-CN-XiaoxiaoNeural",
            "dashscope": "longanhuan",
            "volcengine": "zh_female_vv_uranus_bigtts",
            "minimax": "Chinese (Mandarin)_Warm_Bestie",
        },
        "sample": (
            "如果你也觉得现在的配音一听就是在念稿，那你大概懂我今天想说什么。\n"
            "我更在意的是，这句话像不像你自己会讲出口。[笑]\n"
            "先把结论放前面。[停顿 0.5秒]\n"
            "再把理由慢慢讲给朋友听。中间可以停一下，让人跟上你。"
        ),
    },
    {
        "id": "news",
        "name": "新闻科普",
        "kicker": "资讯 / 科普",
        "summary": "清楚、自信，节奏平稳。",
        "style": "清晰、自信、节奏平稳，像在讲一件值得记住的事，不要夸张。",
        "edgeStyles": ["newscast", "newscast-casual", "narration-professional", "serious", "calm"],
        "ratePct": 6,
        "pitchHz": 0,
        "volumePct": 0,
        "voices": {
            "edge": "zh-CN-XiaoxiaoNeural",
            "dashscope": "longanhuan",
            "volcengine": "zh_female_vv_uranus_bigtts",
            "minimax": "Chinese (Mandarin)_News_Anchor",
        },
        "sample": (
            "今天想把一件事说清楚。\n"
            "越来越多的观众，能在三秒里听出机械感。\n"
            "科普尤其如此：句子要清楚，节奏要稳，结论不能含糊。"
        ),
    },
    {
        "id": "ads",
        "name": "产品广告",
        "kicker": "带货 / 广告",
        "summary": "有精神、有说服力，但不喊。",
        "style": "有精神、有说服力，像在推荐自己真正喜欢的东西，语调有起伏，但不要喊。",
        "edgeStyles": ["cheerful", "friendly", "customerservice"],
        "ratePct": 12,
        "pitchHz": 5,
        "volumePct": 4,
        "voices": {
            "edge": "zh-CN-XiaoyiNeural",
            "dashscope": "longanhuan",
            "volcengine": "zh_female_vv_uranus_bigtts",
            "minimax": "Chinese (Mandarin)_Sweet_Lady",
        },
        "sample": (
            "这支杯子轻到你会忘了它在包里，保温却能撑过整个下午。\n"
            "早上装进去的咖啡，四点打开还是热的。\n"
            "现在下单，前两百名送一只同色杯盖。"
        ),
    },
    {
        "id": "teaching",
        "name": "教学视频",
        "kicker": "课程 / 讲解",
        "summary": "耐心、稍慢，关键处留气口。",
        "style": "耐心、清楚，稍慢一点，关键处留出停顿，像一位好老师在白板前讲解。",
        "edgeStyles": ["gentle", "calm", "serious", "friendly"],
        "ratePct": -12,
        "pitchHz": -1,
        "volumePct": 0,
        "voices": {
            "edge": "zh-CN-XiaoxiaoNeural",
            "dashscope": "longxiaochun_v3",
            "volcengine": "zh_female_vv_uranus_bigtts",
            "minimax": "Chinese (Mandarin)_Gentle_Senior",
        },
        "sample": (
            "我们先看这一步。\n"
            "把脚本按句切开，是为了让每一句都能单独重录。[停顿 0.6秒]\n"
            "你听完这一句，如果语气不对，只改这一句就好。"
        ),
    },
]


def preset_by_id(preset_id: str) -> dict:
    for preset in PRESETS:
        if preset["id"] == preset_id:
            return preset
    return PRESETS[0]


def public_presets() -> list[dict]:
    exported = []
    for preset in PRESETS:
        exported.append(
            {
                "id": preset["id"],
                "name": preset["name"],
                "kicker": preset["kicker"],
                "summary": preset["summary"],
                "style": preset["style"],
                "ratePct": preset["ratePct"],
                "pitchHz": preset["pitchHz"],
                "volumePct": preset["volumePct"],
                "voices": preset["voices"],
                "sample": preset["sample"],
            }
        )
    return exported
