"""Provider registry. Unconfigured engines stay out of the picker."""

from __future__ import annotations

from app.providers.base import ProviderError
from app.providers.breeze import BreezeProvider
from app.providers.dashscope import DashScopeProvider
from app.providers.edge import EdgeProvider
from app.providers.minimax import MiniMaxProvider
from app.providers.volcengine import VolcengineProvider

ALL = [
    EdgeProvider(),
    DashScopeProvider(),
    VolcengineProvider(),
    MiniMaxProvider(),
    BreezeProvider(),
]


def configured_providers():
    return [provider for provider in ALL if provider.configured]


def get_provider(provider_id: str):
    for provider in ALL:
        if provider.id == provider_id:
            if not provider.configured:
                raise ProviderError(f"{provider.label} 还没有配置密钥。")
            return provider
    raise ProviderError("没有这个配音引擎。")


async def meta_providers() -> tuple[list[dict], list[str]]:
    visible = []
    hidden = []
    for provider in ALL:
        if not provider.configured:
            hidden.append(provider.label)
            continue
        voices = await provider.voices()
        visible.append(
            {
                "id": provider.id,
                "label": provider.label,
                "tagMode": provider.tag_mode,
                "instructionNote": provider.instruction_note,
                "tagNote": provider.tag_note,
                "voices": [voice.public() for voice in voices],
            }
        )
    return visible, hidden
