"""FFmpeg rendering: stitch kept segments, clean audio, fix colour, burn captions, add music."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .models import Segment


@dataclass
class VideoInfo:
    width: int
    height: int
    duration: float
    rotation: int = 0

    @property
    def display_size(self) -> tuple[int, int]:
        if self.rotation in (90, 270):
            return self.height, self.width
        return self.width, self.height


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} not found. Install FFmpeg first (https://ffmpeg.org).")


def probe(path: Path) -> VideoInfo:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:stream_side_data=rotation:stream_tags=rotate:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    st = data["streams"][0]
    rot = 0
    for sd in st.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    if not rot and "rotate" in st.get("tags", {}):
        rot = int(st["tags"]["rotate"])
    return VideoInfo(int(st["width"]), int(st["height"]),
                     float(data["format"]["duration"]), abs(rot) % 360)


def output_size(info: VideoInfo, vertical: bool) -> tuple[int, int]:
    w, h = info.display_size
    if vertical:
        return 1080, 1920
    # keep aspect, cap the long side at 1920, even numbers for H.264
    scale = min(1.0, 1920 / max(w, h))
    return int(w * scale) // 2 * 2, int(h * scale) // 2 * 2


def build_filter(segments: list[Segment], out_w: int, out_h: int, vertical: bool,
                 captions: Path | None, music: bool, music_volume: float,
                 color: bool, clean_audio: bool) -> str:
    parts = []
    for i, s in enumerate(segments):
        parts.append(f"[0:v]trim=start={s.start:.3f}:end={s.end:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={s.start:.3f}:end={s.end:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.01,afade=t=out:st={max(0, s.duration - 0.01):.3f}:d=0.01[a{i}]")
    joined = "".join(f"[v{i}][a{i}]" for i in range(len(segments)))
    parts.append(f"{joined}concat=n={len(segments)}:v=1:a=1[vc][ac]")

    v = []
    if vertical:
        # crop the centre to 9:16 (no-op for footage that is already vertical)
        v.append("crop='min(iw,ih*9/16)':'min(ih,iw*16/9)'")
    v.append(f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease")
    v.append(f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:color=black")
    if color:
        v.append("eq=contrast=1.06:saturation=1.15:gamma=1.03")
        v.append("unsharp=5:5:0.4")
    if captions is not None:
        v.append(f"subtitles={captions.name}")
    v.append("format=yuv420p")
    parts.append(f"[vc]{','.join(v)}[vout]")

    a = []
    if clean_audio:
        a += ["highpass=f=80", "afftdn=nf=-25", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    a.append("aresample=48000")
    if music:
        parts.append(f"[ac]{','.join(a)},asplit=2[voice][sc]")
        parts.append(f"[1:a]aresample=48000,volume={music_volume}[mus]")
        # duck the music whenever the speaker talks
        parts.append("[mus][sc]sidechaincompress=threshold=0.03:ratio=10:attack=20:release=400[duck]")
        parts.append("[voice][duck]amix=inputs=2:duration=first:normalize=0[aout]")
    else:
        parts.append(f"[ac]{','.join(a)}[aout]")
    return ";\n".join(parts)


def render(src: Path, out: Path, segments: list[Segment], workdir: Path, *,
           vertical: bool, captions: Path | None, music: Path | None,
           music_volume: float = 0.18, color: bool = True, clean_audio: bool = True,
           crf: int = 20, info: VideoInfo | None = None) -> None:
    info = info or probe(src)
    out_w, out_h = output_size(info, vertical)
    graph = build_filter(segments, out_w, out_h, vertical, captions, music is not None,
                         music_volume, color, clean_audio)
    script = workdir / "filter.txt"
    script.write_text(graph, encoding="utf-8")

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats",
           "-i", str(src.resolve())]
    if music is not None:
        cmd += ["-stream_loop", "-1", "-i", str(music.resolve())]
    cmd += ["-filter_complex_script", script.name, "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out.resolve())]
    subprocess.run(cmd, check=True, cwd=workdir)
