from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import __version__
from .captions import write_ass
from .cutter import keep_segments, remap_words
from .models import load_words, save_words
from .render import output_size, probe, render, require_ffmpeg


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="reelcut",
        description="Turn a raw talking-head recording into a finished short video.",
    )
    p.add_argument("--version", action="version", version=f"reelcut {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("edit", help="edit a recording end to end")
    e.add_argument("input", type=Path, help="raw video (mp4, mov, ...)")
    e.add_argument("-o", "--output", type=Path, help="output file (default: <input>_reelcut.mp4)")
    e.add_argument("--vertical", action="store_true", help="output 1080x1920 for Reels/Shorts/TikTok")
    e.add_argument("--max-pause", type=float, default=0.35,
                   help="longest pause to keep, in seconds (default 0.35)")
    e.add_argument("--keep-fillers", action="store_true", help="don't cut um/uh/hmm")
    e.add_argument("--no-captions", action="store_true")
    e.add_argument("--caption-words", type=int, default=3, help="words per caption (default 3)")
    e.add_argument("--no-color", action="store_true", help="skip colour/contrast boost")
    e.add_argument("--no-audio-clean", action="store_true", help="skip denoise + loudness")
    e.add_argument("--music", type=Path, help="background music file (auto-ducked under voice)")
    e.add_argument("--music-volume", type=float, default=0.18)
    e.add_argument("--ai", choices=["none", "claude-cli", "anthropic", "openai"], default="none",
                   help="let an LLM drop retakes and pick a hook (default none)")
    e.add_argument("--ai-model", help="override the model name for --ai")
    e.add_argument("--whisper-model", default="small",
                   help="tiny, base, small, medium, large-v3 (default small)")
    e.add_argument("--language", help="force language code, e.g. en, hi")
    e.add_argument("--transcript", type=Path,
                   help="reuse a saved transcript JSON instead of running Whisper")
    e.add_argument("--save-transcript", type=Path, help="write the Whisper transcript to JSON")
    e.add_argument("--crf", type=int, default=20, help="x264 quality, lower = better (default 20)")
    e.add_argument("--dry-run", action="store_true", help="print the edit plan, don't render")
    return p


def cmd_edit(a: argparse.Namespace) -> int:
    require_ffmpeg()
    src: Path = a.input
    if not src.exists():
        print(f"error: {src} not found", file=sys.stderr)
        return 1
    out = a.output or src.with_name(f"{src.stem}_reelcut.mp4")
    if a.music and not a.music.exists():
        print(f"error: music file {a.music} not found", file=sys.stderr)
        return 1

    info = probe(src)
    print(f"▶ {src.name}: {info.duration:.1f}s, {info.display_size[0]}x{info.display_size[1]}")

    if a.transcript:
        words = load_words(a.transcript)
        print(f"• loaded transcript: {len(words)} words")
    else:
        print(f"• transcribing with Whisper ({a.whisper_model})…")
        from .transcribe import transcribe
        words = transcribe(src, a.whisper_model, a.language)
        print(f"  {len(words)} words")
    if a.save_transcript:
        save_words(words, a.save_transcript)

    segments = keep_segments(words, info.duration, max_pause=a.max_pause,
                             remove_fillers=not a.keep_fillers)
    plan = {}
    if a.ai != "none":
        print(f"• asking AI ({a.ai}) for an edit plan…")
        from .planner import apply_plan
        segments, plan = apply_plan(words, segments, a.ai, a.ai_model)
        if plan.get("drop") or plan.get("hook") is not None:
            print(f"  dropped phrases {plan['drop']}, hook: {plan['hook']}")
        if plan.get("title"):
            print(f"  title idea: {plan['title']}")

    new_len = sum(s.duration for s in segments)
    print(f"• cut {info.duration:.1f}s → {new_len:.1f}s in {len(segments)} pieces "
          f"({100 * (1 - new_len / info.duration):.0f}% removed)")

    if a.dry_run:
        print(json.dumps({"segments": [[round(s.start, 3), round(s.end, 3)] for s in segments],
                          "plan": plan}, indent=2))
        return 0

    with tempfile.TemporaryDirectory(prefix="reelcut_") as tmp:
        work = Path(tmp)
        cap_path = None
        if not a.no_captions:
            w, h = output_size(info, a.vertical)
            cap_path = work / "captions.ass"
            write_ass(remap_words(words, segments), cap_path, w, h, max_words=a.caption_words)
        print("• rendering…")
        render(src, out, segments, work, vertical=a.vertical, captions=cap_path,
               music=a.music, music_volume=a.music_volume, color=not a.no_color,
               clean_audio=not a.no_audio_clean, crf=a.crf, info=info)
    print(f"✓ done: {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "edit":
        return cmd_edit(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
