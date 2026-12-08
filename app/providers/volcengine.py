"""Volcengine / 豆包 speech, HTTP unidirectional streaming.

Verified:
POST https://openspeech.bytedance.com/api/v3/tts/unidirectional
Headers: X-Api-Key, X-Api-Resource-Id (seed-tts-2.0), X-Api-Request-Id
The official sample speaker is zh_female_vv_uranus_bigtts.
Style text is sent as context_texts inside the additions JSON string, which is
how the official Python sample passes 语音指令. The response is NDJSON.
"""

from __future__ import annotations

import base64
import json
import uuid

import httpx

from app.config import env
from app.mapping import semitone_from_hz
from app.providers.base import ProviderError, SynthRequest, SynthResult, Voice, WordCue

ENDPOINT = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"

CATALOG = [
    Voice(
        "zh_female_vv_uranus_bigtts",
        "Vivi",
        "女",
        "官方示例里的 2.0 女声，支持语气指令",
        ["talking", "news", "ads", "teaching"],
    )
]


class VolcengineProvider:
    id = "volcengine"
    label = "豆包语音"
    tag_mode = "strip"
    instruction_note = "风格说明会作为 context_texts 语气指令发给豆包 2.0，不另计费、也不会被念出来。"
    tag_note = "不把 [笑]、[叹气] 当声音事件，会去掉；[停顿] 变成静音。"

    @property
    def configured(self) -> bool:
        return bool(env("VOLCENGINE_API_KEY") or env("VOLC_TTS_API_KEY"))

    async def voices(self) -> list[Voice]:
        voices = list(CATALOG)
        custom = env("VOLCENGINE_SPEAKER")
        if custom and custom not in {voice.id for voice in voices}:
            voices.insert(0, Voice(custom, custom, "", "环境变量里的音色 ID"))
        return voices

    async def synthesize(self, request: SynthRequest) -> SynthResult:
        key = env("VOLCENGINE_API_KEY") or env("VOLC_TTS_API_KEY")
        if not key:
            raise ProviderError("没有 VOLCENGINE_API_KEY。")
        additions: dict = {"disable_markdown_filter": True}
        instruction = (request.style_instruction or "").strip()
        if instruction:
            additions["context_texts"] = [instruction[:200]]
        payload = {
            "req_params": {
                "text": request.text,
                "speaker": request.voice,
                "audio_params": {
                    "format": "mp3",
                    "sample_rate": 24000,
                    "speech_rate": max(-50, min(100, int(request.rate_pct))),
                    "loudness_rate": max(-50, min(100, int(request.volume_pct))),
                    "enable_subtitle": True,
                },
                "additions": json.dumps(additions, ensure_ascii=False),
                "post_process": {"pitch": semitone_from_hz(request.pitch_hz)},
            }
        }
        headers = {
            "X-Api-Key": key,
            "X-Api-Resource-Id": env("VOLCENGINE_RESOURCE_ID", "seed-tts-2.0"),
            "X-Api-Request-Id": str(uuid.uuid4()),
            "Content-Type": "application/json",
        }
        audio = bytearray()
        word_lists: list[list[WordCue]] = []
        async with httpx.AsyncClient(timeout=90) as client:
            async with client.stream("POST", ENDPOINT, headers=headers, json=payload) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", "replace")[:300]
                    raise ProviderError(f"豆包合成失败（{response.status_code}）：{body}")
                async for line in response.aiter_lines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    code = int(event.get("code") or 0)
                    if code not in (0, 20000000):
                        message = event.get("message") or line[:240]
                        raise ProviderError(f"豆包合成失败（{code}）：{message}")
                    encoded = event.get("data")
                    if encoded:
                        audio.extend(base64.b64decode(encoded))
                    words = _words(event)
                    if words:
                        word_lists.append(words)
        if not audio:
            raise ProviderError("豆包没有返回音频。")
        best = max(word_lists, key=lambda items: items[-1].end_ms) if word_lists else []
        return SynthResult(bytes(audio), best, style_applied="context_texts" if instruction else "")


def _words(event: dict) -> list[WordCue]:
    sentence = event.get("sentence") or {}
    raw = sentence.get("words") or []
    cues: list[WordCue] = []
    for item in raw:
        text = str(item.get("word") or "").strip()
        if not text:
            continue
        start = int(float(item.get("startTime") or 0) * 1000)
        end = int(float(item.get("endTime") or 0) * 1000)
        cues.append(WordCue(text, start, max(end, start + 40)))
    return cues
