"""澄声 HTTP service."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import data_dir
from app.presets import public_presets
from app.providers.base import ProviderError
from app.providers.registry import get_provider, meta_providers
from app.storage import Store
from app.studio import cached_audition, render_segments, resolve_voice_name, safe_tmp_name
from app.textutil import UI_TAGS, split_script

STATIC = Path(__file__).resolve().parent / "static"


class SegmentIn(BaseModel):
    type: str
    text: str = ""
    ms: int = 400


class SplitIn(BaseModel):
    text: str = Field(default="", max_length=8000)


class SynthIn(BaseModel):
    provider: str = "edge"
    voice: str
    rate_pct: int = Field(default=0, ge=-40, le=40)
    pitch_hz: int = Field(default=0, ge=-12, le=12)
    volume_pct: int = Field(default=0, ge=-40, le=40)
    style_instruction: str = Field(default="", max_length=500)
    preset_id: str = "talking"
    segments: list[SegmentIn] = Field(default_factory=list)


class AuditionIn(BaseModel):
    provider: str = "edge"
    voice: str
    rate_pct: int = Field(default=0, ge=-40, le=40)
    pitch_hz: int = Field(default=0, ge=-12, le=12)
    volume_pct: int = Field(default=0, ge=-40, le=40)
    style_instruction: str = Field(default="", max_length=500)
    preset_id: str = "talking"


def _store() -> Store:
    return app.state.store


def _fail(exc: Exception) -> HTTPException:
    status = 400 if isinstance(exc, ProviderError) else 500
    return HTTPException(status_code=status, detail=str(exc))


def _segments(items: list[SegmentIn]) -> list[dict]:
    if not items:
        raise HTTPException(status_code=400, detail="还没有句子。先把文稿拆开。")
    if len(items) > 80:
        raise HTTPException(status_code=400, detail="一次最多 80 句。长稿可以分成两次。")
    cleaned = []
    total = 0
    for item in items:
        if item.type not in {"speech", "pause"}:
            raise HTTPException(status_code=400, detail="句子类型不对。")
        if item.type == "pause":
            cleaned.append({"type": "pause", "ms": max(80, min(item.ms, 5000))})
            continue
        text = item.text.strip()
        if not text:
            continue
        if len(text) > 800:
            raise HTTPException(status_code=400, detail="有一句话超过 800 字，先拆开再生成。")
        total += len(text)
        cleaned.append({"type": "speech", "text": text})
    if total > 5000:
        raise HTTPException(status_code=400, detail="整篇超过 5000 字。配音台一次处理这么多会不稳定。")
    if not any(segment["type"] == "speech" for segment in cleaned):
        raise HTTPException(status_code=400, detail="还没有可以念的句子。")
    return cleaned


def _check_voice(voice: str) -> str:
    voice = voice.strip()
    if not voice or len(voice) > 180 or any(char in voice for char in "\n\r"):
        raise HTTPException(status_code=400, detail="音色 ID 不合法。")
    return voice


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.store = Store(data_dir())
    application.state.store.cleanup_tmp()
    yield


app = FastAPI(title="澄声", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/api/meta")
async def meta():
    providers, hidden = await meta_providers()
    return {
        "presets": public_presets(),
        "providers": providers,
        "hidden": hidden,
        "tags": UI_TAGS,
    }


@app.post("/api/split")
async def split(body: SplitIn):
    segments = split_script(body.text)
    if not segments:
        raise HTTPException(status_code=400, detail="没有拆出句子。贴一段文稿再试。")
    return {"segments": segments}


@app.post("/api/preview")
async def preview(body: SynthIn):
    segments = _segments(body.segments)
    if len(segments) != 1:
        raise HTTPException(status_code=400, detail="试听一次只念一句。")
    try:
        voice = _check_voice(body.voice)
        rendered = await render_segments(
            _store(),
            provider_id=body.provider,
            voice=voice,
            voice_name=await resolve_voice_name(body.provider, voice),
            rate_pct=body.rate_pct,
            pitch_hz=body.pitch_hz,
            volume_pct=body.volume_pct,
            style_instruction=body.style_instruction,
            preset_id=body.preset_id,
            segments=segments,
            persist=False,
        )
    except ProviderError as exc:
        raise _fail(exc) from exc
    except Exception as exc:
        raise _fail(ProviderError(f"试听失败：{exc}")) from exc
    return {
        "audioUrl": rendered["audioUrl"],
        "durationMs": rendered["durationMs"],
        "notes": rendered["notes"],
        "styleApplied": rendered["styleApplied"],
    }


@app.post("/api/audition")
async def audition(body: AuditionIn):
    try:
        voice = _check_voice(body.voice)
        path = await cached_audition(
            _store(),
            {
                "provider": body.provider,
                "voice": voice,
                "rate_pct": body.rate_pct,
                "pitch_hz": body.pitch_hz,
                "volume_pct": body.volume_pct,
                "style_instruction": body.style_instruction,
                "preset_id": body.preset_id,
            },
        )
    except ProviderError as exc:
        raise _fail(exc) from exc
    except Exception as exc:
        raise _fail(ProviderError(f"试听失败：{exc}")) from exc
    return FileResponse(path, media_type="audio/mpeg")


@app.post("/api/generate")
async def generate(body: SynthIn):
    segments = _segments(body.segments)
    store = _store()
    job_id = store.new_id()
    script = "\n".join(
        segment["text"] if segment["type"] == "speech" else f"[停顿 {segment['ms']}ms]"
        for segment in segments
    )
    try:
        voice = _check_voice(body.voice)
        get_provider(body.provider)
        voice_name = await resolve_voice_name(body.provider, voice)
        rendered = await render_segments(
            store,
            provider_id=body.provider,
            voice=voice,
            voice_name=voice_name,
            rate_pct=body.rate_pct,
            pitch_hz=body.pitch_hz,
            volume_pct=body.volume_pct,
            style_instruction=body.style_instruction,
            preset_id=body.preset_id,
            segments=segments,
            job_id=job_id,
            script=script,
            persist=True,
        )
    except ProviderError as exc:
        raise _fail(exc) from exc
    except Exception as exc:
        raise _fail(ProviderError(f"合成失败：{exc}")) from exc
    return {
        "id": job_id,
        "title": _store().get_job(job_id)["title"],
        "durationMs": rendered["durationMs"],
        "srt": rendered["srt"],
        "notes": rendered["notes"],
        "styleApplied": rendered["styleApplied"],
        "audioUrl": f"/api/history/{job_id}/audio?format=mp3",
        "wavUrl": f"/api/history/{job_id}/audio?format=wav",
        "srtUrl": f"/api/history/{job_id}/srt",
    }


@app.get("/api/history")
async def history():
    return {"items": _store().list_jobs()}


@app.delete("/api/history/{job_id}")
async def delete_history(job_id: str):
    if not _store().delete_job(job_id):
        raise HTTPException(status_code=404, detail="找不到这条记录。")
    return {"ok": True}


@app.get("/api/history/{job_id}/audio")
async def history_audio(
    job_id: str,
    format: str = Query(default="mp3", pattern="^(mp3|wav)$"),
    download: int = 0,
):
    job = _store().get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="找不到这条记录。")
    path = _store().audio_dir / f"{job_id}.{format}"
    if not path.exists():
        raise HTTPException(status_code=404, detail="音频文件不在了。")
    filename = f"{job['title']}.{format}"
    headers = _download_headers(filename, bool(download))
    media = "audio/mpeg" if format == "mp3" else "audio/wav"
    return FileResponse(path, media_type=media, headers=headers)


@app.get("/api/history/{job_id}/srt")
async def history_srt(job_id: str):
    job = _store().get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="找不到这条记录。")
    filename = f"{job['title']}.srt"
    # BOM helps 剪映 and Windows editors treat the file as UTF-8.
    payload = job["srt"].encode("utf-8-sig")
    headers = _download_headers(filename, True)
    headers["Content-Type"] = "application/x-subrip; charset=utf-8"
    return Response(content=payload, headers=headers, media_type="application/x-subrip")


@app.get("/api/tmp/{name}")
async def tmp_audio(name: str):
    safe = safe_tmp_name(name)
    if safe is None:
        raise HTTPException(status_code=404, detail="找不到试听。")
    path = _store().tmp_dir / safe.name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="试听已经过期，再点一次。")
    return FileResponse(path, media_type="audio/mpeg")


def _download_headers(filename: str, download: bool) -> dict[str, str]:
    if not download:
        return {}
    ascii_name = "voiceover" + Path(filename).suffix
    return {
        "Content-Disposition": (
            f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
        )
    }
