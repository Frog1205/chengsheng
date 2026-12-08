"""Render one segment or a whole voiceover."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone

from app.audio import concat_wavs, mp3_to_wav, silence_wav, wav_duration_ms, wav_to_mp3
from app.presets import preset_by_id
from app.providers.base import ProviderError, SynthRequest, WordCue
from app.providers.registry import get_provider
from app.storage import Store
from app.subtitles import Cue, build_srt, fit_cues, group_words, shift_cues
from app.textutil import TagReport, clamp_pause, speech_runs, subtitle_text, tag_note


AUDITION_TEXT = "你好，我是这个音色。你听，这句话还自然吗？"


class Rendered:
    def __init__(self, wav: Path, mp3: Path, duration_ms: int, srt: str, notes: list[str], style: str):
        self.wav = wav
        self.mp3 = mp3
        self.duration_ms = duration_ms
        self.srt = srt
        self.notes = notes
        self.style = style


async def render_segments(
    store: Store,
    *,
    provider_id: str,
    voice: str,
    voice_name: str,
    rate_pct: int,
    pitch_hz: int,
    volume_pct: int,
    style_instruction: str,
    preset_id: str,
    segments: list[dict],
    job_id: str | None = None,
    title: str = "",
    script: str = "",
    persist: bool = False,
) -> dict:
    provider = get_provider(provider_id)
    if not any(segment.get("type") == "speech" and (segment.get("text") or "").strip() for segment in segments):
        raise ProviderError("还没有可以念的句子。")
    work = store.tmp_dir / (job_id or store.new_id())
    work.mkdir(parents=True, exist_ok=True)
    pieces: list[Path] = []
    cues: list[Cue] = []
    report = TagReport()
    styles: list[str] = []
    cursor = 0
    index = 0
    for segment in segments:
        if segment.get("type") == "pause":
            wav_path = work / f"{index:03d}.wav"
            silence_wav(wav_path, clamp_pause(int(segment.get("ms") or 400)))
            cursor += wav_duration_ms(wav_path)
            pieces.append(wav_path)
            index += 1
            continue
        runs, piece_report = speech_runs(segment.get("text") or "", provider.tag_mode)
        report.add(piece_report)
        if not runs:
            continue
        for run in runs:
            wav_path = work / f"{index:03d}.wav"
            if run["kind"] == "pause":
                silence_wav(wav_path, int(run["ms"]))
                cursor += wav_duration_ms(wav_path)
                pieces.append(wav_path)
                index += 1
                continue
            spoken = (run.get("text") or "").strip()
            caption = (run.get("subtitle") or "").strip()
            if not spoken:
                if caption:
                    # Tags were the whole line. Leave a short breath instead of speaking the brackets.
                    silence_wav(wav_path, 360)
                    cursor += wav_duration_ms(wav_path)
                    pieces.append(wav_path)
                    index += 1
                continue
            result = await provider.synthesize(
                SynthRequest(
                    text=spoken,
                    voice=voice,
                    rate_pct=rate_pct,
                    pitch_hz=pitch_hz,
                    volume_pct=volume_pct,
                    style_instruction=style_instruction,
                    preset_id=preset_id,
                )
            )
            if result.style_applied:
                styles.append(result.style_applied)
            mp3_path = wav_path.with_suffix(".mp3")
            mp3_path.write_bytes(result.audio)
            mp3_to_wav(mp3_path, wav_path)
            duration = wav_duration_ms(wav_path)
            local = _cues_for_piece(result.words, caption or spoken, duration)
            cues.extend(shift_cues(local, cursor))
            cursor += duration
            pieces.append(wav_path)
            index += 1

    if not pieces:
        raise ProviderError("拆完之后没有可以合成的内容。")

    if persist:
        store.audio_dir.mkdir(parents=True, exist_ok=True)
        wav_out = store.audio_dir / f"{job_id}.wav"
        mp3_out = store.audio_dir / f"{job_id}.mp3"
    else:
        wav_out = work / "mix.wav"
        mp3_out = work / "mix.mp3"
    duration_ms = concat_wavs(pieces, wav_out)
    wav_to_mp3(wav_out, mp3_out)
    srt = build_srt(fit_cues(cues, duration_ms))
    note = tag_note(provider.tag_mode, report)
    notes = [note] if note else []
    style = styles[0] if styles else ""
    audio_url = ""
    if persist and job_id:
        audio_url = f"/api/history/{job_id}/audio?format=mp3"
    else:
        public_mp3 = store.tmp_dir / f"{work.name}.mp3"
        shutil.copyfile(mp3_out, public_mp3)
        audio_url = f"/api/tmp/{public_mp3.name}"
    shutil.rmtree(work, ignore_errors=True)
    if persist and job_id:
        store.save_job(
            {
                "id": job_id,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "title": title or _title(script, segments),
                "preset_id": preset_id,
                "provider": provider_id,
                "voice_id": voice,
                "voice_name": voice_name,
                "rate_pct": rate_pct,
                "pitch_hz": pitch_hz,
                "volume_pct": volume_pct,
                "style_instruction": style_instruction,
                "script": script,
                "duration_ms": duration_ms,
                "srt": srt,
                "notes": "\n".join(notes),
            }
        )
    return {
        "id": job_id,
        "durationMs": duration_ms,
        "srt": srt,
        "notes": notes,
        "styleApplied": style,
        "wav": str(wav_out),
        "mp3": str(mp3_out),
        "audioUrl": audio_url,
    }


def _cues_for_piece(words: list[WordCue], caption: str, duration_ms: int) -> list[Cue]:
    if words:
        grouped = group_words([(word.start_ms, word.end_ms, word.text) for word in words])
        return fit_cues(grouped, duration_ms)
    text = subtitle_text(caption) or caption.strip()
    if not text:
        return []
    return [Cue(0, max(duration_ms, 80), text)]


def _title(script: str, segments: list[dict]) -> str:
    source = script.strip()
    if not source:
        for segment in segments:
            if segment.get("type") == "speech" and (segment.get("text") or "").strip():
                source = segment["text"].strip()
                break
    source = subtitle_text(source) or source
    source = source.replace("\n", " ")
    return source[:28] + ("…" if len(source) > 28 else "")


async def resolve_voice_name(provider_id: str, voice_id: str) -> str:
    provider = get_provider(provider_id)
    for voice in await provider.voices():
        if voice.id == voice_id:
            return voice.name
    return voice_id


async def cached_audition(store: Store, payload: dict) -> Path:
    provider = get_provider(payload["provider"])
    key_src = json.dumps(
        {
            "provider": payload["provider"],
            "voice": payload["voice"],
            "rate": payload["rate_pct"],
            "pitch": payload["pitch_hz"],
            "volume": payload["volume_pct"],
            "preset": payload["preset_id"],
            "style": payload.get("style_instruction") or "",
            "text": AUDITION_TEXT,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    digest = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:24]
    mp3_path = store.cache_dir / f"{digest}.mp3"
    if mp3_path.exists() and mp3_path.stat().st_size > 800:
        return mp3_path
    result = await provider.synthesize(
        SynthRequest(
            text=AUDITION_TEXT,
            voice=payload["voice"],
            rate_pct=payload["rate_pct"],
            pitch_hz=payload["pitch_hz"],
            volume_pct=payload["volume_pct"],
            style_instruction=payload.get("style_instruction") or "",
            preset_id=payload.get("preset_id") or "talking",
        )
    )
    mp3_path.write_bytes(result.audio)
    return mp3_path


def default_voice(provider_id: str, preset_id: str) -> str:
    return preset_by_id(preset_id)["voices"].get(provider_id, "")


def safe_tmp_name(name: str) -> Path | None:
    if len(name) != 20 or not name.endswith(".mp3"):
        return None
    stem = name[:-4]
    if not all(char in "0123456789abcdef" for char in stem):
        return None
    return Path(name)
