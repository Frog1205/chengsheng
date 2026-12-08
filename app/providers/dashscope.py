"""Alibaba Model Studio CosyVoice HTTP API.

Verified against the non-streaming SpeechSynthesizer reference:
POST https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/api/v1/services/audio/tts/SpeechSynthesizer
Authorization: Bearer $DASHSCOPE_API_KEY

Non-streaming responses return output.audio.url (valid about 24 hours).
input.instruction is supported, but system voices require a fixed Chinese
template. Free-form style text is mapped to those templates per preset.
"""

from __future__ import annotations

import base64
import logging

import httpx

from app.config import env
from app.mapping import cosyvoice_pitch, cosyvoice_volume, speed_factor
from app.providers.base import ProviderError, SynthRequest, SynthResult, Voice

log = logging.getLogger("chengsheng.dashscope")

# Instruct strings follow the official voice-list templates, including the final period.
INSTRUCT = {
    "longanhuan": {
        "talking": "你正在进行闲聊对话，你说话的情感是happy。",
        "news": "你正在进行科普知识推广，你说话的情感是neutral。",
        "ads": "你正在进行产品推广，你说话的情感是happy。",
        "teaching": "你正在进行科普知识推广，你说话的情感是neutral。",
    },
    "longanyang": {
        "talking": "你正在进行闲聊互动，你说话的情感是happy。",
        "news": "你正在进行新闻播报，你说话的情感是neutral。",
        "ads": "你正在进行广告促销，你说话的情感是happy。",
        "teaching": "你正在进行新闻播报，你说话的情感是neutral。",
    },
}

CATALOG = [
    Voice("longanhuan", "龙安欢", "女", "欢脱元气，支持场景指令", ["talking", "news", "ads"]),
    Voice("longxiaochun_v3", "龙小淳", "女", "知性、积极", ["teaching"]),
    Voice("longxiaoxia_v3", "龙小夏", "女", "沉稳"),
    Voice("longyingling_v3", "龙应聆", "女", "温和、共情"),
    Voice("longyingtao_v3", "龙应桃", "女", "温柔、淡定"),
    Voice("longyumi_v3", "YUMI", "女", "年轻、正经"),
    Voice("longanyang", "龙安洋", "男", "阳光，支持新闻和广告指令"),
]


def _endpoint() -> str:
    explicit = env("DASHSCOPE_HTTP_BASE_URL")
    if explicit:
        base = explicit.rstrip("/")
        if base.endswith("SpeechSynthesizer"):
            return base
        return base + "/services/audio/tts/SpeechSynthesizer"
    workspace = env("DASHSCOPE_WORKSPACE_ID")
    if workspace:
        return (
            f"https://{workspace}.cn-beijing.maas.aliyuncs.com"
            "/api/v1/services/audio/tts/SpeechSynthesizer"
        )
    return "https://dashscope.aliyuncs.com/api/v1/services/audio/tts/SpeechSynthesizer"


class DashScopeProvider:
    id = "dashscope"
    label = "通义 CosyVoice"
    tag_mode = "strip"
    instruction_note = (
        "CosyVoice 系统音色只接受固定指令格式。场景会自动套用官方模板"
        "（闲聊、科普、产品推广等），自由说明不会原样送进去。"
    )
    tag_note = "不朗读 [笑]、[叹气]，会去掉；[停顿] 变成静音。"

    @property
    def configured(self) -> bool:
        return bool(env("DASHSCOPE_API_KEY"))

    async def voices(self) -> list[Voice]:
        return list(CATALOG)

    async def synthesize(self, request: SynthRequest) -> SynthResult:
        key = env("DASHSCOPE_API_KEY")
        if not key:
            raise ProviderError("没有 DASHSCOPE_API_KEY。")
        if not env("DASHSCOPE_WORKSPACE_ID") and not env("DASHSCOPE_HTTP_BASE_URL"):
            log.info("DASHSCOPE_WORKSPACE_ID is unset; trying the legacy dashscope host")
        model = env("DASHSCOPE_COSYVOICE_MODEL", "cosyvoice-v3-flash")
        payload_input = {
            "text": request.text,
            "voice": request.voice,
            "format": "mp3",
            "sample_rate": 24000,
            "rate": round(speed_factor(request.rate_pct), 3),
            "pitch": cosyvoice_pitch(request.pitch_hz),
            "volume": cosyvoice_volume(request.volume_pct),
        }
        instruction = INSTRUCT.get(request.voice, {}).get(request.preset_id)
        if instruction:
            payload_input["instruction"] = instruction
        body = {"model": model, "input": payload_input}
        url = _endpoint()
        async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
            )
            if response.status_code >= 400:
                raise ProviderError(_http_error(response, url))
            content_type = response.headers.get("content-type", "")
            if content_type.startswith("audio/"):
                return SynthResult(response.content, style_applied=instruction or "")
            try:
                data = response.json()
            except Exception as exc:
                raise ProviderError("通义返回了无法解析的内容。") from exc
            audio = await _audio_from_json(client, data)
            return SynthResult(audio, style_applied=instruction or "")


def _http_error(response: httpx.Response, url: str) -> str:
    message = response.text[:300]
    try:
        payload = response.json()
        message = payload.get("message") or payload.get("code") or message
    except Exception:
        pass
    hint = ""
    if not env("DASHSCOPE_WORKSPACE_ID") and "dashscope.aliyuncs.com" in url:
        hint = " 新账号需要设置 DASHSCOPE_WORKSPACE_ID（北京地域工作空间 ID）。"
    return f"通义合成失败（{response.status_code}）：{message}.{hint}"


async def _audio_from_json(client: httpx.AsyncClient, data: dict) -> bytes:
    output = data.get("output") or {}
    audio = output.get("audio") or {}
    url = audio.get("url")
    if url:
        downloaded = await client.get(url)
        if downloaded.status_code >= 400 or not downloaded.content:
            raise ProviderError("通义返回了音频地址，但下载失败。")
        return downloaded.content
    encoded = audio.get("data")
    if encoded:
        return base64.b64decode(encoded)
    message = data.get("message") or output.get("message") or "响应里没有音频"
    raise ProviderError(f"通义合成失败：{message}")
