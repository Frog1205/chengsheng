"""Microsoft Edge neural voices. No API key.

Word timings come from WordBoundary events (100 ns ticks). Microsoft currently
rejects custom SSML, including mstts:express-as, so a scene is carried by the
voice plus rate, pitch, and volume. edge-tts documents the same limitation.
"""

from __future__ import annotations

import asyncio
import logging
import time

import edge_tts

from app.mapping import edge_pitch, edge_rate, edge_volume
from app.providers.base import ProviderError, SynthRequest, SynthResult, Voice, WordCue

log = logging.getLogger("chengsheng.edge")

CATALOG: list[Voice] = [
    Voice("zh-CN-XiaoxiaoNeural", "晓晓", "女", "温暖自然，口播最耐听", ["talking", "news", "teaching"]),
    Voice("zh-CN-XiaoyiNeural", "晓伊", "女", "活泼、有精神，适合广告", ["ads"]),
    Voice("zh-CN-XiaochenNeural", "晓辰", "女", "清楚，偏讲述"),
    Voice("zh-CN-XiaohanNeural", "晓涵", "女", "沉稳一点的女声"),
    Voice("zh-CN-XiaomengNeural", "晓梦", "女", "柔和"),
    Voice("zh-CN-XiaomoNeural", "晓墨", "女", "情绪幅度更大"),
    Voice("zh-CN-XiaoqiuNeural", "晓秋", "女", "成熟"),
    Voice("zh-CN-XiaoruiNeural", "晓睿", "女", "干脆、偏理性"),
    Voice("zh-CN-XiaoshuangNeural", "晓双", "女", "童声"),
    Voice("zh-CN-XiaoxuanNeural", "晓萱", "女", "年轻、明快"),
    Voice("zh-CN-XiaoyanNeural", "晓颜", "女", "温和"),
    Voice("zh-CN-XiaozhenNeural", "晓甄", "女", "安静"),
    Voice("zh-CN-YunxiNeural", "云希", "男", "年轻男声，可以聊天"),
    Voice("zh-CN-YunjianNeural", "云健", "男", "更有力度"),
    Voice("zh-CN-YunyangNeural", "云扬", "男", "新闻播报腔"),
    Voice("zh-CN-YunfengNeural", "云枫", "男", "平稳"),
    Voice("zh-CN-YunhaoNeural", "云皓", "男", "阳光"),
    Voice("zh-CN-YunxiaNeural", "云夏", "男", "少年"),
    Voice("zh-CN-YunyeNeural", "云野", "男", "叙事"),
    Voice("zh-CN-YunzeNeural", "云泽", "男", "低一点"),
]
_BY_ID = {voice.id: voice for voice in CATALOG}


_VOICE_CACHE: dict = {"at": 0.0, "voices": None}


class EdgeProvider:
    id = "edge"
    label = "微软 Edge"
    tag_mode = "edge"
    configured = True
    instruction_note = "Edge 目前不接受额外的语气标签，场景靠音色、语速和音调区分。这段说明不会被念出来。"
    tag_note = "不支持 [笑]、[叹气]。这些标签会去掉；[停顿] 会变成真实静音。"

    async def voices(self) -> list[Voice]:
        cached = _VOICE_CACHE["voices"]
        if cached and time.time() - _VOICE_CACHE["at"] < 3600:
            return cached
        try:
            listed = await asyncio.wait_for(edge_tts.list_voices(), timeout=8)
        except Exception as exc:
            log.warning("edge list_voices failed, using the built-in catalog: %s", exc)
            return list(CATALOG)
        found: dict[str, Voice] = {}
        for item in listed:
            short = item.get("ShortName") or ""
            if not short.startswith("zh-CN-") or not short.endswith("Neural"):
                continue
            known = _BY_ID.get(short)
            gender = "女" if item.get("Gender") == "Female" else "男" if item.get("Gender") == "Male" else ""
            if known:
                found[short] = Voice(short, known.name, gender or known.gender, known.traits, known.recommended)
            else:
                friendly = item.get("FriendlyName") or short
                found[short] = Voice(short, friendly, gender or "女", "Edge 中文神经语音")
        if not found:
            return list(CATALOG)
        extras = [voice for voice in CATALOG if voice.id not in found]
        ordered = list(found.values())
        # Keep the curated names first, then any new zh-CN voices Edge adds later.
        curated = [found[voice.id] for voice in CATALOG if voice.id in found]
        rest = [voice for voice in ordered if voice.id not in _BY_ID]
        rest.sort(key=lambda voice: (voice.gender != "女", voice.name))
        result = curated + extras + rest
        _VOICE_CACHE["voices"] = result
        _VOICE_CACHE["at"] = time.time()
        return result

    async def synthesize(self, request: SynthRequest) -> SynthResult:
        if not request.text.strip():
            raise ProviderError("这一句是空的。")
        try:
            return await _speak(request)
        except Exception as exc:
            raise ProviderError(f"Edge 合成失败：{exc}") from exc


async def _speak(request: SynthRequest) -> SynthResult:
    communicate = edge_tts.Communicate(
        request.text,
        request.voice,
        rate=edge_rate(request.rate_pct),
        volume=edge_volume(request.volume_pct),
        pitch=edge_pitch(request.pitch_hz),
        boundary="WordBoundary",
        connect_timeout=15,
        receive_timeout=60,
    )
    audio = bytearray()
    words: list[WordCue] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            start = int(chunk["offset"] / 10_000)
            duration = int(chunk["duration"] / 10_000)
            text = (chunk.get("text") or "").strip()
            if text:
                words.append(WordCue(text, start, start + max(duration, 40)))
    if not audio:
        raise ProviderError("Edge 没有返回音频。")
    return SynthResult(bytes(audio), words)
