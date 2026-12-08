"""BreezeBlue Breeze TTS 2.

Verified:
POST https://api.breeze.blue/v1/text-to-speech/{voice_id}?output_format=mp3
Header: xi-api-key
Body: text, language_code, instructions, voice_settings.speed / volume / guidance_scale

Chinese audio tags such as [笑] and [叹气] are sent through unchanged.
There is no public default Mandarin voice id; set BREEZE_VOICE_ID or save a
voice on the account. GET /v1/voices lists voices the key can use.
"""

from __future__ import annotations

import logging
from urllib.parse import quote

import httpx

from app.config import env
from app.mapping import breeze_volume, speed_factor
from app.providers.base import ProviderError, SynthRequest, SynthResult, Voice

log = logging.getLogger("chengsheng.breeze")


class BreezeProvider:
    id = "breeze"
    label = "Breeze TTS 2"
    tag_mode = "breeze"
    instruction_note = "风格说明会作为 instructions 原样发给 Breeze（请用中文写），guidance_scale 为 4。"
    tag_note = "支持 [笑]、[叹气]、[轻笑]、[耳语] 等中文声音事件，会原样送进模型。"

    @property
    def configured(self) -> bool:
        return bool(env("BREEZE_API_KEY"))

    async def voices(self) -> list[Voice]:
        voices: list[Voice] = []
        pinned = env("BREEZE_VOICE_ID")
        name = env("BREEZE_VOICE_NAME") or "已配置的音色"
        if pinned:
            voices.append(Voice(pinned, name, "女", "BREEZE_VOICE_ID", ["talking", "news", "ads", "teaching"]))
        try:
            listed = await self._list()
        except Exception as exc:
            log.warning("Breeze list voices failed: %s", exc)
            listed = []
        seen = {voice.id for voice in voices}
        for voice in listed:
            if voice.id not in seen:
                voices.append(voice)
                seen.add(voice.id)
        return voices

    async def _list(self) -> list[Voice]:
        key = env("BREEZE_API_KEY")
        if not key:
            return []
        base = env("BREEZE_API_BASE", "https://api.breeze.blue").rstrip("/")
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                base + "/v1/voices",
                headers={"xi-api-key": key},
                params={"language_code": "zh", "page_size": 50},
            )
        if response.status_code >= 400:
            raise ProviderError(response.text[:200])
        payload = response.json()
        voices = []
        for item in payload.get("voices") or []:
            voice_id = item.get("voice_id") or ""
            if not voice_id:
                continue
            gender_raw = item.get("gender") or ""
            gender = {"female": "女", "male": "男", "neutral": ""}.get(gender_raw, "")
            traits = (item.get("description") or "账户里的中文音色")[:48]
            voices.append(Voice(voice_id, item.get("name") or voice_id, gender, traits))
        return voices

    async def synthesize(self, request: SynthRequest) -> SynthResult:
        key = env("BREEZE_API_KEY")
        if not key:
            raise ProviderError("没有 BREEZE_API_KEY。")
        if not request.voice:
            raise ProviderError("还没有 Breeze 音色。在控制台保存一个中文音色，并设置 BREEZE_VOICE_ID。")
        base = env("BREEZE_API_BASE", "https://api.breeze.blue").rstrip("/")
        voice = quote(request.voice, safe="")
        url = f"{base}/v1/text-to-speech/{voice}?output_format=mp3"
        instruction = (request.style_instruction or "").strip()[:500]
        settings = {
            "speed": round(speed_factor(request.rate_pct), 3),
            "volume": breeze_volume(request.volume_pct),
            "guidance_scale": 4.0 if instruction else 1.0,
        }
        body: dict = {"text": request.text, "language_code": "zh", "voice_settings": settings}
        if instruction:
            body["instructions"] = instruction
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                url,
                headers={"xi-api-key": key, "Content-Type": "application/json"},
                json=body,
            )
        content_type = response.headers.get("content-type", "")
        if response.status_code >= 400 or "json" in content_type or response.content[:1] == b"{":
            detail = response.text[:300]
            try:
                payload = response.json()
                detail = payload.get("detail") or payload.get("error") or detail
            except Exception:
                pass
            raise ProviderError(f"Breeze 合成失败（{response.status_code}）：{detail}")
        if not response.content:
            raise ProviderError("Breeze 没有返回音频。")
        return SynthResult(response.content, style_applied="instructions" if instruction else "")
