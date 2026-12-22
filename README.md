# ReelCut 🎬

Turn a raw phone recording of yourself talking into a finished short video, with one command.

```bash
reelcut edit talk.mp4 --vertical --music lofi.mp3 --ai claude-cli
```

What it does:

- **Cuts ums and pauses.** Local Whisper transcribes with word timings, then filler words (um, uh, hmm…) and pauses longer than 0.35 s are removed.
- **AI edit plan (optional).** An LLM reads the transcript, drops false starts and retakes, picks the strongest line as the hook and suggests a title. It can use your existing **Claude subscription** through the Claude Code CLI, or the Anthropic or OpenAI API.
- **Captions.** Bold, burned-in captions, 3 words at a time, with the word being spoken highlighted.
- **Audio cleanup.** High-pass filter, FFT denoise and loudness normalisation to −16 LUFS, the usual target for social platforms.
- **Colour fix.** A gentle contrast, saturation and sharpness boost.
- **Music.** Loops your track under the video and ducks it automatically whenever you speak.
- **Vertical mode.** Centre-crops to 1080×1920 for Reels, Shorts and TikTok.

Everything runs on your machine. No uploads.

## Install

Requirements: Python 3.9+ and [FFmpeg](https://ffmpeg.org/download.html).

```bash
# macOS:   brew install ffmpeg
# Ubuntu:  sudo apt install ffmpeg
# Windows: winget install ffmpeg

git clone https://github.com/<your-username>/reelcut.git
cd reelcut
pip install -e .
```

The first run downloads the Whisper model (`small` is about 460 MB).

## Usage

```bash
# basic: cut ums/pauses, clean audio, fix colour, add captions
reelcut edit talk.mp4

# Reels/Shorts with background music
reelcut edit talk.mp4 --vertical --music track.mp3

# let Claude drop retakes and pick a hook (uses your Claude Code login)
reelcut edit talk.mp4 --vertical --ai claude-cli

# or with an API key
export ANTHROPIC_API_KEY=...
reelcut edit talk.mp4 --ai anthropic

# preview the cut list without rendering
reelcut edit talk.mp4 --dry-run
```

| Option | What it does |
|---|---|
| `-o out.mp4` | Output path (default `<input>_reelcut.mp4`) |
| `--vertical` | 1080×1920 centre crop |
| `--max-pause 0.35` | Longest pause to keep, in seconds |
| `--keep-fillers` | Don't cut um/uh |
| `--no-captions` / `--caption-words 3` | Caption control |
| `--no-color` / `--no-audio-clean` | Skip those steps |
| `--music file --music-volume 0.18` | Background music, auto-ducked |
| `--ai none\|claude-cli\|anthropic\|openai` | AI edit plan backend |
| `--ai-model name` | Override the model |
| `--whisper-model small` | `tiny`, `base`, `small`, `medium` or `large-v3` |
| `--language en` | Force the transcription language |
| `--save-transcript t.json` / `--transcript t.json` | Save a transcript, or reuse one and skip Whisper |
| `--crf 20` | Video quality (lower is better) |

Only use music you have the rights to.

## How it works

```
video ─► Whisper (word timestamps) ─► cutter: drop fillers + long pauses
                                          │
                                  (optional) LLM plan: drop retakes, move hook first
                                          │
                     captions.ass ◄── remap word times onto the new timeline
                                          │
     FFmpeg: trim+concat ─► crop/scale ─► colour ─► captions ─► denoise+loudnorm ─► music duck
```

| File | Role |
|---|---|
| `reelcut/transcribe.py` | faster-whisper with word timestamps |
| `reelcut/cutter.py` | Keep/cut decisions and timeline remapping |
| `reelcut/planner.py` | LLM edit plan (Claude CLI, Anthropic, OpenAI) |
| `reelcut/captions.py` | ASS caption generation with word highlight |
| `reelcut/render.py` | FFmpeg filter graph and render |
| `reelcut/cli.py` | Command-line interface |

## Development

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
