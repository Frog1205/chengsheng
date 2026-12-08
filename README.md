# 澄声

A Chinese voiceover studio for video creators. The interface is Simplified Chinese. It is meant for four kinds of videos: 真人口播, 新闻科普, 产品广告, and 教学视频. Each preset sets a default voice, speaking rate, pitch, and a style note, so the read sounds like a person rather than a neutral TTS demo.

One process serves the page and the API. Microsoft Edge neural voices work with no API key. The other engines stay hidden until their key is set.

## Run locally

Python 3.12 and ffmpeg are required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8787
```

Open http://127.0.0.1:8787

History and audio live in `DATA_DIR` (default `./data`). That folder is gitignored.

To regenerate the four preset samples and check that the MP3 decodes and the SRT lines up:

```bash
python scripts/verify_edge.py http://127.0.0.1:8787
```

## What you can do

- Pick a scene. It fills the voice, rate, pitch, and the style note. Your script stays if you have already edited it.
- Paste a script and split it into sentences. Preview or redo one sentence. Move or delete lines.
- Insert a breath (`[停顿]`, `[停顿 0.5秒]`, `[停顿 500ms]`) or a vocal tag such as `[笑]` and `[叹气]`.
- Audition a voice with the current sliders.
- Generate the full read as MP3 and WAV, plus an SRT file. Timings follow the WAV, which is concatenated from PCM, so a breath is a real gap and not a guessed duration.
- Recent renders stay in the list on this machine.

Edge’s current service rejects custom SSML, including `mstts:express-as` style and role. A scene is therefore the voice plus rate, pitch, and volume. Sending the style tag was tried and returned no audio, so it is not sent.

## Environment variables

Copy `.env.example` to `.env`. Never commit real keys.

| Variable | Engine | Required |
| --- | --- | --- |
| none | 微软 Edge | Always on. Needs outbound access to Microsoft’s speech service. |
| `DASHSCOPE_API_KEY` | 通义 CosyVoice | Yes, to show the engine. |
| `DASHSCOPE_WORKSPACE_ID` | 通义 CosyVoice | Yes for the current Beijing host `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com`. |
| `DASHSCOPE_HTTP_BASE_URL` | 通义 CosyVoice | Optional full override of the API base. |
| `DASHSCOPE_COSYVOICE_MODEL` | 通义 CosyVoice | Optional. Default `cosyvoice-v3-flash`. |
| `VOLCENGINE_API_KEY` | 豆包语音 | Yes. `VOLC_TTS_API_KEY` is accepted as an alias. |
| `VOLCENGINE_RESOURCE_ID` | 豆包语音 | Optional. Default `seed-tts-2.0`. |
| `VOLCENGINE_SPEAKER` | 豆包语音 | Optional extra speaker id from the console. |
| `MINIMAX_API_KEY` | MiniMax | Yes. |
| `MINIMAX_API_BASE` | MiniMax | Optional. Default `https://api.minimaxi.com`. International keys use `https://api.minimax.io`. |
| `MINIMAX_MODEL` | MiniMax | Optional. Default `speech-2.8-hd`. |
| `BREEZE_API_KEY` | Breeze TTS 2 | Yes. |
| `BREEZE_VOICE_ID` | Breeze TTS 2 | Needed to synthesize, unless the key can already list a Mandarin voice. |
| `BREEZE_VOICE_NAME` | Breeze TTS 2 | Optional label for that id. |
| `BREEZE_API_BASE` | Breeze TTS 2 | Optional. Default `https://api.breeze.blue`. |
| `DATA_DIR` | storage | Optional. Default `./data`. |
| `PORT` | server | Optional. Default `8787`. Railway sets this. |

## Providers

| Provider | Status | Notes |
| --- | --- | --- |
| 微软 Edge | Working, no key | `edge-tts` 7.x. Chinese neural voices. Style SSML is not sent: the service rejects it. `[笑]` / `[叹气]` are removed so they are not read aloud. `[停顿]` becomes silence. |
| 通义 CosyVoice | Implemented | `POST /api/v1/services/audio/tts/SpeechSynthesizer`. Non-streaming audio is downloaded from `output.audio.url`. System voices only accept the fixed instruction templates from the voice list, so a scene is mapped to those sentences (for 龙安欢 / 龙安洋) instead of sending free text. Voices that do not support Instruct get rate, pitch, and volume only. |
| 豆包语音 | Implemented | `POST https://openspeech.bytedance.com/api/v3/tts/unidirectional` with `X-Api-Key` and `X-Api-Resource-Id: seed-tts-2.0`. The style note is sent as `context_texts` inside `additions`, matching the official Python sample. The built-in speaker is the documented female voice `zh_female_vv_uranus_bigtts`. Paste another console id with `VOLCENGINE_SPEAKER`. |
| MiniMax | Implemented | `POST /v1/t2a_v2`, hex MP3. `[笑]` becomes `(laughs)`, `[叹气]` becomes `(sighs)`, and the other interjections MiniMax documents are mapped the same way. Scene wording picks `emotion` (`calm` or `happy`, plus 悲伤 / 生气 / 惊讶 when the style note says so). |
| Breeze TTS 2 | Implemented | `POST /v1/text-to-speech/{voice_id}` with `xi-api-key`. Chinese tags such as `[笑]` and `[叹气]` are sent through. The style note is the `instructions` field, with `guidance_scale` 4 and `language_code` `zh`. There is no shared default voice; set `BREEZE_VOICE_ID` or save a Mandarin voice on the account. `GET /v1/voices?language_code=zh` fills the picker. |

No endpoint in this repo is invented. If a response shape from one of the paid APIs drifts, the error is shown in the page banner.

## Deploy

The Dockerfile installs ffmpeg and runs uvicorn as a non-root user. Audio goes to `/data`.

```bash
docker build -t chengsheng .
docker run --rm -p 8787:8787 -e DATA_DIR=/data -v chengsheng-data:/data chengsheng
```

On Railway, create a service from this repo (it reads `railway.toml` and the Dockerfile), set `PORT` is automatic, and add the keys above as variables. Mount a volume at `/data` if renders should survive a redeploy. Health check: `/api/health`.

Edge TTS still needs the container to reach the public Microsoft speech endpoint. The paid engines are skipped until their variables exist, so a deploy with an empty environment is a usable Edge studio.

## Subtitles

SRT is UTF-8 with a BOM, which 剪映 and most editors accept. Cues come from Edge word boundaries when the service sends them, packed into lines of about 18 characters, then fitted to the measured length of that sentence. Other engines get one cue per sentence. Pauses are silent gaps, not subtitle text.
