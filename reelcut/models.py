from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Segment:
    """A span of the ORIGINAL video to keep, in seconds."""

    start: float
    end: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


def save_words(words: list[Word], path: Path) -> None:
    path.write_text(json.dumps([asdict(w) for w in words], indent=2), encoding="utf-8")


def load_words(path: Path) -> list[Word]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Word(str(d["text"]), float(d["start"]), float(d["end"])) for d in data]
