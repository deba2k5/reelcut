"""Decide which parts of the recording to keep: drop filler words and long pauses."""

from __future__ import annotations

import re

from .models import Segment, Word

FILLERS = {
    "um", "umm", "ummm", "uh", "uhh", "uhm", "er", "erm", "ah", "ahh",
    "hmm", "hm", "mm", "mmm", "mhm",
}


def normalize(text: str) -> str:
    return re.sub(r"[^a-z']", "", text.lower())


def is_filler(word: Word) -> bool:
    return normalize(word.text) in FILLERS


def keep_segments(
    words: list[Word],
    duration: float,
    max_pause: float = 0.35,
    pad: float = 0.08,
    remove_fillers: bool = True,
    min_segment: float = 0.15,
) -> list[Segment]:
    """Build the list of spans to keep.

    Each spoken (non-filler) word becomes a span padded by `pad` seconds. Spans whose gap is
    at most `max_pause` are merged, so natural short pauses survive and long ones are cut down.
    """
    spoken = [w for w in words if not (remove_fillers and is_filler(w))]
    if not spoken:
        return [Segment(0.0, duration)]

    spans: list[Segment] = []
    for w in spoken:
        s = max(0.0, w.start - pad)
        e = min(duration, w.end + pad)
        if spans and s - spans[-1].end <= max_pause:
            spans[-1].end = max(spans[-1].end, e)
        else:
            spans.append(Segment(s, e))

    # Never let a removed filler leak back in through padding.
    if remove_fillers:
        fillers = [w for w in words if is_filler(w)]
        spans = _subtract(spans, fillers)

    return [s for s in spans if s.duration >= min_segment]


def _subtract(spans: list[Segment], fillers: list[Word]) -> list[Segment]:
    out: list[Segment] = []
    for sp in spans:
        pieces = [Segment(sp.start, sp.end)]
        for f in fillers:
            nxt: list[Segment] = []
            for p in pieces:
                if f.end <= p.start or f.start >= p.end:
                    nxt.append(p)
                    continue
                if f.start > p.start:
                    nxt.append(Segment(p.start, f.start))
                if f.end < p.end:
                    nxt.append(Segment(f.end, p.end))
            pieces = nxt
        out.extend(pieces)
    return out


def phrases(words: list[Word], gap: float = 0.6) -> list[list[Word]]:
    """Group words into phrases at long pauses or sentence ends (used by the AI planner)."""
    groups: list[list[Word]] = []
    for w in words:
        if is_filler(w):
            continue
        if (
            not groups
            or w.start - groups[-1][-1].end > gap
            or groups[-1][-1].text.rstrip().endswith((".", "?", "!"))
        ):
            groups.append([w])
        else:
            groups[-1].append(w)
    return groups


def remap_words(words: list[Word], segments: list[Segment]) -> list[Word]:
    """Move word timings from the original video onto the edited timeline (segments in
    output order). Words that were cut are dropped."""
    out: list[Word] = []
    offset = 0.0
    for seg in segments:
        for w in words:
            mid = (w.start + w.end) / 2
            if seg.start <= mid < seg.end and not is_filler(w):
                s = offset + max(w.start, seg.start) - seg.start
                e = offset + min(w.end, seg.end) - seg.start
                out.append(Word(w.text, s, max(e, s + 0.05)))
        offset += seg.duration
    return out
