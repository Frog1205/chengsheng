"""MiniMax synchronous speech, POST /v1/t2a_v2.

Verified against the Speech T2A HTTP reference. China accounts use
https://api.minimaxi.com ; international keys use https://api.minimax.io
(set MINIMAX_API_BASE). Audio comes back as hex. [笑] maps to the documented
interjection (laughs), and other supported tags map the same way.
"""

from __future__ import annotations

import binascii

import httpx

from app.config import env
from app.mapping import semitone_from_hz, speed_factor
from app.presets import preset_by_id
from app.providers.base import ProviderError, SynthRequest, SynthResult, Voice

CATALOG = [
    Voice("Chinese (Mandarin)_Warm_Bestie", "温暖闺蜜", "女", "像在跟熟人说话", ["talking"]),
    Voice("Chinese (Mandarin)_News_Anchor", "新闻女声", "女", "清楚、适合资讯", ["news"]),
    Voice("Chinese (Mandarin)_Sweet_Lady", "甜美女声", "女", "轻快，适合产品", ["ads"]),
    Voice("Chinese (Mandarin)_Gentle_Senior", "温柔学姐", "女", "耐心、适合讲解", ["teaching"]),
    Voice("Chinese (Mandarin)_Warm_Girl", "温暖少女", "女", "年轻、软一点"),
    Voice("Chinese (Mandarin)_Soft_Girl", "柔和少女", "女", "音量收着"),
    Voice("Chinese (Mandarin)_Crisp_Girl", "清脆少女", "女", "咬字清楚"),
    Voice("Chinese (Mandarin)_Wise_Women", "阅历姐姐", "女", "更成熟"),
    Voice("female-tianmei", "甜美女声（经典）", "女", "系统音色 female-tianmei"),
    Voice("female-chengshu", "成熟女声", "女", "系统音色 female-chengshu"),
    Voice("Chinese (Mandarin)_Gentleman", "温润男声", "男", "平稳"),
    Voice("Chinese (Mandarin)_Male_Announcer", "播报男声", "男", "资讯"),
]

_EMOTION_WORDS = (
    ("悲伤", "sad"),
    ("难过", "sad"),
    ("生气", "angry"),
    ("愤怒", "angry"),
    ("惊讶", "surprised"),
    ("害怕", "fearful"),
    ("开心", "happy"),
    ("兴奋", "happy"),
    ("活泼", "happy"),
    ("有精神", "happy"),
)


def _emotion(request: SynthRequest) -> str:
    text = request.style_instruction or ""
    for word, emotion in _EMOTION_WORDS:
        if word in text:
            return emotion
    if request.preset_id == "ads":
        return "happy"
    preset = preset_by_id(request.preset_id)
    if "有精神" in preset.get("style", ""):
        return "happy"
    return "calm"


class MiniMaxProvider:
    id = "minimax"
    label = "MiniMax"
    tag_mode = "minimax"
    instruction_note = "风格说明里的情绪词（开心、平静、悲伤等）会映射成 emotion。默认口播和教学用 calm，广告用 happy。"
    tag_note = "speech-2.8 支持部分语气事件：[笑] 会变成 (laughs)，[叹气] 变成 (sighs)。不认识的标签会去掉。"

    @property
    def configured(self) -> bool:
        return bool(env("MINIMAX_API_KEY"))

    async def voices(self) -> list[Voice]:
        return list(CATALOG)

    async def synthesize(self, request: SynthRequest) -> SynthResult:
        key = env("MINIMAX_API_KEY")
        if not key:
            raise ProviderError("没有 MINIMAX_API_KEY。")
        base = env("MINIMAX_API_BASE", "https://api.minimaxi.com").rstrip("/")
        url = base + "/v1/t2a_v2"
        emotion = _emotion(request)
        body = {
            "model": env("MINIMAX_MODEL", "speech-2.8-hd"),
            "text": request.text,
            "stream": False,
            "language_boost": "Chinese",
            "output_format": "hex",
            "voice_setting": {
                "voice_id": request.voice,
                "speed": round(speed_factor(request.rate_pct), 3),
                "vol": round(max(0.1, min(10.0, 1 + request.volume_pct / 100)), 3),
                "pitch": semitone_from_hz(request.pitch_hz),
                "emotion": emotion,
            },
            "audio_setting": {
                "sample_rate": 32000,
                "bitrate": 128000,
                "format": "mp3",
                "channel": 1,
            },
        }
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
            )
        if response.status_code >= 400:
            hint = ""
            if response.status_code in (401, 403) and "minimaxi.com" in base:
                hint = " 如果这是国际站密钥，把 MINIMAX_API_BASE 设为 https://api.minimax.io。"
            raise ProviderError(f"MiniMax 合成失败（{response.status_code}）：{response.text[:240]}.{hint}")
        try:
            payload = response.json()
        except Exception as exc:
            raise ProviderError("MiniMax 返回了无法解析的内容。") from exc
        base_resp = payload.get("base_resp") or {}
        status = base_resp.get("status_code", 0)
        if status not in (0, None):
            raise ProviderError(f"MiniMax 合成失败：{base_resp.get('status_msg') or status}")
        encoded = (payload.get("data") or {}).get("audio") or ""
        if not encoded:
            raise ProviderError("MiniMax 没有返回音频。")
        try:
            audio = binascii.unhexlify(encoded)
        except binascii.Error as exc:
            raise ProviderError("MiniMax 音频不是合法的十六进制。") from exc
        return SynthResult(audio, style_applied=emotion)
