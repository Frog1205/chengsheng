"""Generate the four scene presets through the running server and check the files."""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787"


def post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def get(path: str) -> bytes:
    with urllib.request.urlopen(BASE + path, timeout=60) as response:
        return response.read()


def mean_volume(path: Path) -> float:
    completed = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise SystemExit(f"{path} did not decode:\n{completed.stderr}")
    for line in completed.stderr.splitlines():
        if "mean_volume:" in line:
            return float(line.split("mean_volume:")[1].split("dB")[0].strip())
    raise SystemExit(f"no mean_volume for {path}")


def main() -> None:
    meta = json.loads(get("/api/meta").decode("utf-8"))
    edge = next(item for item in meta["providers"] if item["id"] == "edge")
    voice_ids = {voice["id"] for voice in edge["voices"]}
    out_dir = Path("data/verify")
    out_dir.mkdir(parents=True, exist_ok=True)
    for preset in meta["presets"]:
        voice = preset["voices"]["edge"]
        if voice not in voice_ids:
            raise SystemExit(f"{preset['id']} voice {voice} missing from Edge catalog")
        segments = post("/api/split", {"text": preset["sample"]})["segments"]
        body = {
            "provider": "edge",
            "voice": voice,
            "rate_pct": preset["ratePct"],
            "pitch_hz": preset["pitchHz"],
            "volume_pct": preset["volumePct"],
            "style_instruction": preset["style"],
            "preset_id": preset["id"],
            "segments": segments,
        }
        print(f"generating {preset['id']} with {voice}…", flush=True)
        result = post("/api/generate", body)
        mp3 = out_dir / f"{preset['id']}.mp3"
        wav = out_dir / f"{preset['id']}.wav"
        srt_path = out_dir / f"{preset['id']}.srt"
        mp3.write_bytes(get(result["audioUrl"]))
        wav.write_bytes(get(result["wavUrl"]))
        srt_path.write_bytes(get(result["srtUrl"]))
        volume = mean_volume(mp3)
        cues = [block for block in srt_path.read_text(encoding="utf-8-sig").strip().split("\n\n") if block.strip()]
        if volume < -45:
            raise SystemExit(f"{preset['id']} looks silent ({volume} dB)")
        if result["durationMs"] < 1500:
            raise SystemExit(f"{preset['id']} is too short: {result['durationMs']} ms")
        if len(cues) < 2:
            raise SystemExit(f"{preset['id']} srt has too few cues:\n{srt_path.read_text(encoding='utf-8-sig')}")
        last_line = cues[-1].splitlines()[1]
        end = last_line.split(" --> ")[1]
        print(
            f"  ok {preset['id']}: {result['durationMs']} ms, {len(cues)} cues, "
            f"ends {end}, mean {volume:.1f} dB, style {result['styleApplied'] or 'plain'}"
        )
        print(f"  notes: {result['notes']}")
    print("all four presets decoded and have sensible srt timings")


if __name__ == "__main__":
    main()
