"""SRT cues aligned to measured audio."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Cue:
    start_ms: int
    end_ms: int
    text: str


def group_words(words: list[tuple[int, int, str]], max_chars: int = 20) -> list[Cue]:
    """Pack word timings into subtitle lines a viewer can read."""
    groups: list[list[tuple[int, int, str]]] = []
    buffer: list[tuple[int, int, str]] = []
    count = 0
    for start, end, text in words:
        token = text.strip()
        if not token:
            continue
        buffer.append((start, end, text))
        count += len(token)
        ended = token.endswith(tuple("。！？!?，,、；;"))
        if count >= max_chars or (ended and count >= 10):
            groups.append(buffer)
            buffer = []
            count = 0
    if buffer:
        groups.append(buffer)
    while len(groups) >= 2:
        tail = "".join(piece[2] for piece in groups[-1]).strip()
        prev = "".join(piece[2] for piece in groups[-2]).strip()
        if len(tail) <= 4 and len(prev) + len(tail) <= max_chars + 8:
            groups[-2].extend(groups[-1])
            groups.pop()
        else:
            break

    cues: list[Cue] = []
    for group in groups:
        text = "".join(piece[2] for piece in group)
        text = " ".join(text.split())
        if not text:
            continue
        start = group[0][0]
        end = max(group[-1][1], start + 120)
        cues.append(Cue(start, end, text))
    return _separate(cues)


def fit_cues(cues: list[Cue], duration_ms: int) -> list[Cue]:
    if not cues or duration_ms <= 0:
        return []
    end = max(cue.end_ms for cue in cues)
    if end > duration_ms + 40 and end > 0:
        scale = duration_ms / end
        cues = [
            Cue(int(cue.start_ms * scale), int(cue.end_ms * scale), cue.text) for cue in cues
        ]
    fitted: list[Cue] = []
    for cue in cues:
        start = max(0, min(cue.start_ms, duration_ms))
        end = max(start + 80, min(max(cue.end_ms, start + 80), duration_ms))
        if cue.text.strip() and end > start:
            fitted.append(Cue(start, end, cue.text.strip()))
    return _separate(fitted)


def shift_cues(cues: list[Cue], offset_ms: int) -> list[Cue]:
    return [Cue(cue.start_ms + offset_ms, cue.end_ms + offset_ms, cue.text) for cue in cues]


def build_srt(cues: list[Cue]) -> str:
    blocks: list[str] = []
    index = 1
    for cue in cues:
        text = cue.text.strip()
        if not text or cue.end_ms <= cue.start_ms:
            continue
        blocks.append(
            f"{index}\n{_format_ms(cue.start_ms)} --> {_format_ms(cue.end_ms)}\n{text}\n"
        )
        index += 1
    if not blocks:
        return ""
    return "\n".join(blocks) + "\n"


def _separate(cues: list[Cue]) -> list[Cue]:
    if not cues:
        return []
    ordered = sorted(cues, key=lambda cue: (cue.start_ms, cue.end_ms))
    fixed: list[Cue] = []
    for cue in ordered:
        start = cue.start_ms
        end = cue.end_ms
        if fixed and start < fixed[-1].end_ms:
            fixed[-1].end_ms = max(fixed[-1].start_ms + 80, start)
        if end <= start:
            end = start + 120
        fixed.append(Cue(start, end, cue.text))
    return fixed


def _format_ms(ms: int) -> str:
    ms = max(0, int(ms))
    hours = ms // 3_600_000
    minutes = (ms % 3_600_000) // 60_000
    seconds = (ms % 60_000) // 1000
    millis = ms % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"
