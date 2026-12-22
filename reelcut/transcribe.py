from __future__ import annotations

from pathlib import Path

from .models import Word


def transcribe(video: Path, model_size: str = "small", language: str | None = None) -> list[Word]:
    """Word-level transcript with local Whisper (faster-whisper). Runs offline after the
    first model download."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:  # pragma: no cover
        raise SystemExit(
            "faster-whisper is not installed. Run: pip install faster-whisper"
        ) from e

    model = WhisperModel(model_size, device="auto", compute_type="auto")
    segments, _info = model.transcribe(
        str(video),
        language=language,
        word_timestamps=True,
        vad_filter=False,  # we want to SEE the pauses so we can cut them ourselves
        # Ask Whisper to keep disfluencies instead of silently cleaning them up.
        initial_prompt="Umm, let me think like, hmm... Okay, so, uh, here's what I, I saw.",
    )
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append(Word(text, float(w.start), float(w.end)))
    return words
