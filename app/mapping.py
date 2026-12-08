"""Map the shared slider values onto each provider's scale."""

from __future__ import annotations


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def speed_factor(rate_pct: int) -> float:
    """1.0 is the voice's natural pace. +10 means ten percent faster."""
    return clamp(1 + rate_pct / 100, 0.5, 2.0)


def edge_rate(rate_pct: int) -> str:
    return f"{int(rate_pct):+d}%"


def edge_pitch(pitch_hz: int) -> str:
    return f"{int(pitch_hz):+d}Hz"


def edge_volume(volume_pct: int) -> str:
    return f"{int(volume_pct):+d}%"


def semitone_from_hz(pitch_hz: int) -> int:
    """Edge sliders are in hertz. MiniMax and 豆包 expect a small semitone step."""
    return int(clamp(round(pitch_hz / 3), -12, 12))


def cosyvoice_pitch(pitch_hz: int) -> float:
    return round(clamp(1 + pitch_hz / 40, 0.5, 2.0), 3)


def cosyvoice_volume(volume_pct: int) -> int:
    return int(clamp(round(50 + volume_pct * 0.5), 0, 100))


def breeze_volume(volume_pct: int) -> float:
    return round(clamp(1 + volume_pct / 100, 0.05, 2.0), 3)
