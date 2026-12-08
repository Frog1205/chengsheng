"""Decode, silence, concat, and measure speech as PCM so timings stay honest."""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path


class AudioError(RuntimeError):
    pass


def run_ffmpeg(args: list[str]) -> None:
    try:
        completed = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", *args],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise AudioError("没有找到 ffmpeg，无法拼接音频。") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "ffmpeg 失败").strip()
        raise AudioError(detail[-500:])


def mp3_to_wav(mp3_path: Path, wav_path: Path) -> None:
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(mp3_path),
            "-ar",
            "24000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ]
    )


def silence_wav(wav_path: Path, ms: int) -> None:
    seconds = max(ms, 1) / 1000
    run_ffmpeg(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=24000:cl=mono",
            "-t",
            f"{seconds:.3f}",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ]
    )


def wav_duration_ms(wav_path: Path) -> int:
    with wave.open(str(wav_path), "rb") as handle:
        rate = handle.getframerate() or 24000
        return int(round(handle.getnframes() / rate * 1000))


def concat_wavs(paths: list[Path], dest: Path) -> int:
    if not paths:
        raise AudioError("没有可拼接的音频。")
    frames: list[bytes] = []
    params = None
    for path in paths:
        with wave.open(str(path), "rb") as handle:
            if params is None:
                params = handle.getparams()
            elif handle.getparams()[:3] != params[:3]:
                raise AudioError("音频参数不一致，无法拼接。")
            frames.append(handle.readframes(handle.getnframes()))
    with wave.open(str(dest), "wb") as handle:
        handle.setparams(params)
        for chunk in frames:
            handle.writeframes(chunk)
    return wav_duration_ms(dest)


def wav_to_mp3(wav_path: Path, mp3_path: Path) -> None:
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(wav_path),
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "128k",
            "-ar",
            "24000",
            "-ac",
            "1",
            str(mp3_path),
        ]
    )


def assert_playable(path: Path) -> None:
    try:
        completed = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-f", "null", "-"],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise AudioError("没有找到 ffmpeg。") from exc
    if completed.returncode != 0:
        raise AudioError((completed.stderr or "音频无法解码").strip()[-400:])
