"""Burned-in captions as an ASS file: a few words at a time, current word highlighted."""

from __future__ import annotations

from pathlib import Path

from .models import Word


def _ts(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _esc(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


def chunk(words: list[Word], max_words: int = 3, max_gap: float = 0.5) -> list[list[Word]]:
    groups: list[list[Word]] = []
    for w in words:
        if (
            not groups
            or len(groups[-1]) >= max_words
            or w.start - groups[-1][-1].end > max_gap
            or groups[-1][-1].text.endswith((".", "?", "!", ","))
        ):
            groups.append([w])
        else:
            groups[-1].append(w)
    return groups


def write_ass(words: list[Word], path: Path, width: int, height: int,
              max_words: int = 3, highlight: str = "&H0000E5FF&") -> None:
    """highlight is an ASS colour in &HBBGGRR& order (default: warm yellow)."""
    font_size = int(min(width, height) * 0.075)
    margin_v = int(height * (0.22 if height > width else 0.10))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{max(3, font_size // 12)},2,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for group in chunk(words, max_words):
        texts = [_esc(w.text.upper()) for w in group]
        for i, w in enumerate(group):
            start = w.start
            end = group[i + 1].start if i + 1 < len(group) else w.end + 0.15
            parts = [
                f"{{\\c{highlight}}}{t}{{\\c&H00FFFFFF&}}" if j == i else t
                for j, t in enumerate(texts)
            ]
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{' '.join(parts)}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
