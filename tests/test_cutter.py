from reelcut.captions import chunk, write_ass
from reelcut.cutter import keep_segments, phrases, remap_words
from reelcut.models import Segment, Word
from reelcut.planner import _cut_out, parse_plan


def W(t, s, e):
    return Word(t, s, e)


WORDS = [
    W("Hello", 0.5, 0.9), W("everyone.", 0.95, 1.4),
    W("um", 1.6, 1.9),
    W("Today", 3.5, 3.8), W("we", 3.85, 3.95), W("talk.", 4.0, 4.4),
]


def test_long_pause_and_filler_removed():
    segs = keep_segments(WORDS, 5.0)
    kept = sum(s.duration for s in segs)
    assert kept < 2.5
    for s in segs:  # the filler must not be inside any kept span
        assert not (s.start < 1.75 < s.end)
    assert len(segs) == 2


def test_keep_fillers_option():
    segs = keep_segments(WORDS, 5.0, remove_fillers=False, max_pause=0.5)
    assert any(s.start <= 1.75 <= s.end for s in segs)


def test_remap_is_contiguous():
    segs = keep_segments(WORDS, 5.0)
    rw = remap_words(WORDS, segs)
    assert [w.text for w in rw] == ["Hello", "everyone.", "Today", "we", "talk."]
    total = sum(s.duration for s in segs)
    assert rw[-1].end <= total + 1e-6
    assert all(b.start >= a.start for a, b in zip(rw, rw[1:]))


def test_phrases_split():
    assert len(phrases(WORDS)) == 2


def test_parse_plan_validates():
    p = parse_plan('blah {"drop":[1, 9], "hook": 1, "title": "Hi"}', 3)
    assert p["drop"] == [1] and p["hook"] is None and p["title"] == "Hi"


def test_cut_out():
    out = _cut_out([Segment(0, 10)], [(2, 3), (5, 6)])
    assert [(s.start, s.end) for s in out] == [(0, 2), (3, 5), (6, 10)]


def test_captions(tmp_path):
    assert len(chunk(WORDS[:2] + WORDS[3:], 3)) == 2
    p = tmp_path / "c.ass"
    write_ass(WORDS, p, 1080, 1920)
    txt = p.read_text()
    assert "Dialogue:" in txt and "HELLO" in txt
