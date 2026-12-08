"""Shared provider types."""

from __future__ import annotations

from dataclasses import dataclass, field


class ProviderError(RuntimeError):
    pass


@dataclass
class WordCue:
    text: str
    start_ms: int
    end_ms: int


@dataclass
class Voice:
    id: str
    name: str
    gender: str
    traits: str
    recommended: list[str] = field(default_factory=list)

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "gender": self.gender,
            "traits": self.traits,
            "recommended": self.recommended,
        }


@dataclass
class SynthRequest:
    text: str
    voice: str
    rate_pct: int
    pitch_hz: int
    volume_pct: int
    style_instruction: str
    preset_id: str


@dataclass
class SynthResult:
    audio: bytes
    words: list[WordCue] = field(default_factory=list)
    style_applied: str = ""
