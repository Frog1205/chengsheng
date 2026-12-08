"""Split scripts, pauses, and vocal-event tags."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Timed breath. [停顿] is 0.4s; [停顿 0.5秒] / [停顿 500ms] set the length.
PAUSE_RE = re.compile(
    r"\[\s*停顿(?:\s*(\d+(?:\.\d+)?)\s*(ms|毫秒|s|秒)?)?\s*\]",
    re.IGNORECASE,
)
VOCAL_RE = re.compile(r"\[([^\[\]\n]{1,16})\]")

# Breeze TTS 2 Simplified Chinese tags.
# https://docs.breezeblue.ai/guides/audio-tags
BREEZE_TAGS = {
    "笑",
    "轻笑",
    "咯咯笑",
    "哭声",
    "抽泣",
    "呜咽",
    "呻吟",
    "哀号",
    "叹气",
    "惊呼",
    "吸气",
    "呼气",
    "喘息",
    "耳语",
    "喊叫",
    "惨叫",
    "唱歌",
    "哼歌",
    "结巴",
    "清嗓",
    "咳嗽",
    "吸鼻子",
    "咂嘴",
    "啧嘴",
    "打哈欠",
    "打喷嚏",
    "打嗝",
    "打饱嗝",
    "吞咽",
    "干呕",
    "闷哼",
    "冷笑",
    "哼鼻子",
}

# MiniMax speech-2.8 interjections.
# https://platform.minimax.io/docs/api-reference/speech-t2a-http
MINIMAX_TAGS = {
    "笑": "(laughs)",
    "轻笑": "(chuckle)",
    "咯咯笑": "(chuckle)",
    "叹气": "(sighs)",
    "咳嗽": "(coughs)",
    "清嗓": "(clear-throat)",
    "呻吟": "(groans)",
    "喘息": "(pant)",
    "吸气": "(inhale)",
    "呼气": "(exhale)",
    "惊呼": "(gasps)",
    "吸鼻子": "(sniffs)",
    "哼鼻子": "(snorts)",
    "打饱嗝": "(burps)",
    "咂嘴": "(lip-smacking)",
    "哼歌": "(humming)",
    "打喷嚏": "(sneezes)",
}

UI_TAGS = [
    {"token": "[笑]", "label": "笑"},
    {"token": "[轻笑]", "label": "轻笑"},
    {"token": "[叹气]", "label": "叹气"},
    {"token": "[耳语]", "label": "耳语"},
    {"token": "[清嗓]", "label": "清嗓"},
]


@dataclass
class TagReport:
    stripped: int = 0
    mapped: int = 0
    kept: int = 0

    def add(self, other: TagReport) -> None:
        self.stripped += other.stripped
        self.mapped += other.mapped
        self.kept += other.kept


def pause_ms_from(num: str | None, unit: str | None) -> int:
    if not num:
        return 400
    value = float(num)
    unit_norm = (unit or "").lower()
    if unit_norm in {"s", "秒"}:
        ms = int(round(value * 1000))
    elif unit_norm in {"ms", "毫秒"}:
        ms = int(round(value))
    elif "." in num or value <= 3:
        ms = int(round(value * 1000))
    else:
        ms = int(round(value))
    return max(80, min(ms, 5000))


def clamp_pause(ms: int) -> int:
    return max(80, min(int(ms), 5000))


def subtitle_text(text: str) -> str:
    cleaned = PAUSE_RE.sub("", text)
    cleaned = VOCAL_RE.sub("", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s*\n\s*", "", cleaned)
    return cleaned.strip()


def _apply_vocal_tags(text: str, tag_mode: str) -> tuple[str, TagReport]:
    report = TagReport()

    def repl(match: re.Match[str]) -> str:
        name = match.group(1).strip()
        if name.startswith("停顿"):
            return ""
        if tag_mode == "breeze" and name in BREEZE_TAGS:
            report.kept += 1
            return f"[{name}]"
        if tag_mode == "minimax" and name in MINIMAX_TAGS:
            report.mapped += 1
            return f" {MINIMAX_TAGS[name]} "
        report.stripped += 1
        return ""

    spoken = VOCAL_RE.sub(repl, text)
    spoken = re.sub(r"[ \t]{2,}", " ", spoken)
    spoken = re.sub(r"\s+([，。！？、；])", r"\1", spoken)
    return spoken.strip(), report


def speech_runs(text: str, tag_mode: str) -> tuple[list[dict], TagReport]:
    """Turn one segment into speech and silence runs for a provider."""
    report = TagReport()
    runs: list[dict] = []
    position = 0
    for match in PAUSE_RE.finditer(text):
        _append_speech(runs, text[position : match.start()], tag_mode, report)
        runs.append({"kind": "pause", "ms": pause_ms_from(match.group(1), match.group(2))})
        position = match.end()
    _append_speech(runs, text[position:], tag_mode, report)
    return runs, report


def _append_speech(runs: list[dict], raw: str, tag_mode: str, report: TagReport) -> None:
    spoken, piece_report = _apply_vocal_tags(raw, tag_mode)
    report.add(piece_report)
    caption = subtitle_text(raw)
    if spoken:
        runs.append({"kind": "speech", "text": spoken, "subtitle": caption or spoken})
    elif caption:
        runs.append({"kind": "speech", "text": "", "subtitle": caption})


def split_script(text: str) -> list[dict]:
    """Split a pasted script into speech sentences and pause blocks."""
    normalized = text.replace("\r\n", "\n").replace("\u3000", " ").strip()
    if not normalized:
        return []
    segments: list[dict] = []
    position = 0
    for match in PAUSE_RE.finditer(normalized):
        segments.extend(_speech_segments(normalized[position : match.start()]))
        segments.append(
            {"type": "pause", "ms": pause_ms_from(match.group(1), match.group(2))}
        )
        position = match.end()
    segments.extend(_speech_segments(normalized[position:]))
    return [segment for segment in segments if segment["type"] == "pause" or segment.get("text")]


def _speech_segments(chunk: str) -> list[dict]:
    chunk = chunk.strip()
    if not chunk:
        return []
    sentences: list[str] = []
    for paragraph in re.split(r"\n+", chunk):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        parts = re.findall(r"[^。！？!?；;\n]+[。！？!?；;]?", paragraph)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            # A tag sitting after a full stop still belongs to the sentence it follows.
            if sentences and _tags_only(part):
                sentences[-1] = sentences[-1] + part
                continue
            if len(part) > 90:
                sentences.extend(_split_long(part))
            else:
                sentences.append(part)
    return [{"type": "speech", "text": sentence} for sentence in sentences if sentence.strip()]


def _tags_only(text: str) -> bool:
    remaining = VOCAL_RE.sub("", text).strip()
    return not remaining and bool(VOCAL_RE.search(text))


def _split_long(text: str) -> list[str]:
    bits = re.findall(r"[^，,、]+[，,、]?", text)
    packed: list[str] = []
    buffer = ""
    for bit in bits:
        if buffer and len(buffer) + len(bit) > 48:
            packed.append(buffer.strip())
            buffer = bit
        else:
            buffer += bit
    if buffer.strip():
        packed.append(buffer.strip())
    return packed or [text.strip()]


def tag_note(tag_mode: str, report: TagReport) -> str | None:
    if report.kept:
        return f"已保留 {report.kept} 个声音事件标签，交给 Breeze 演绎。"
    if report.mapped:
        return f"已把 {report.mapped} 个标签换成 MiniMax 的语气事件，例如 [笑] → (laughs)。"
    if report.stripped:
        if tag_mode == "edge":
            return f"Edge 不会表演 [笑]、[叹气] 这类标签，已从声音和字幕里去掉 {report.stripped} 处，避免把括号念出来。"
        return f"当前引擎不支持这些声音事件，已去掉 {report.stripped} 个标签，没有念出括号。"
    return None
