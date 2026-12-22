"""Optional AI edit plan: an LLM reads the transcript and picks retakes to drop and a hook.

Backends (pick with --ai):
  claude-cli : your Claude subscription via the Claude Code CLI (`claude -p`)
  anthropic  : Anthropic API, needs ANTHROPIC_API_KEY
  openai     : OpenAI API, needs OPENAI_API_KEY
  none       : skip (default)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request

from .cutter import phrases
from .models import Segment, Word

PROMPT = """You are editing a short talking-head video for social media.
Below is the transcript split into numbered phrases.

Tasks:
1. "drop": phrases to remove. Remove false starts, retakes (when the speaker repeats a
   sentence, keep only the LAST good take), "wait let me start again" moments, and clear
   off-topic rambling. Do not remove content the video needs.
2. "hook": the index of ONE phrase that would make the strongest opening line, or null
   if the original opening is already good.
3. "title": a short catchy title (max 8 words).

Reply with ONLY a JSON object like:
{"drop": [3, 4], "hook": 7, "title": "..."}

Transcript:
"""


def build_prompt(groups: list[list[Word]]) -> str:
    lines = [f"[{i}] " + " ".join(w.text for w in g) for i, g in enumerate(groups)]
    return PROMPT + "\n".join(lines)


def _ask_claude_cli(prompt: str, model: str | None) -> str:
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("Claude Code CLI not found. Install it or use --ai anthropic.")
    cmd = [exe, "-p", prompt, "--output-format", "text"]
    if model:
        cmd += ["--model", model]
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=300).stdout


def _post(url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers}
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def _ask_anthropic(prompt: str, model: str | None) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("Set ANTHROPIC_API_KEY to use --ai anthropic.")
    data = _post(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": key, "anthropic-version": "2023-06-01"},
        {
            "model": model or os.environ.get("REELCUT_ANTHROPIC_MODEL", "claude-haiku-5-5"),
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        },
    )
    return "".join(b.get("text", "") for b in data.get("content", []))


def _ask_openai(prompt: str, model: str | None) -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("Set OPENAI_API_KEY to use --ai openai.")
    data = _post(
        "https://api.openai.com/v1/chat/completions",
        {"authorization": f"Bearer {key}"},
        {
            "model": model or os.environ.get("REELCUT_OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        },
    )
    return data["choices"][0]["message"]["content"]


BACKENDS = {"claude-cli": _ask_claude_cli, "anthropic": _ask_anthropic, "openai": _ask_openai}


def parse_plan(text: str, n: int) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("AI reply had no JSON object")
    plan = json.loads(m.group(0))
    drop = sorted({int(i) for i in plan.get("drop", []) if 0 <= int(i) < n})
    hook = plan.get("hook")
    hook = int(hook) if isinstance(hook, (int, float)) and 0 <= int(hook) < n else None
    if hook in drop:
        hook = None
    return {"drop": drop, "hook": hook, "title": str(plan.get("title", "")).strip()}


def apply_plan(words: list[Word], segments: list[Segment], backend: str,
               model: str | None = None, log=print) -> tuple[list[Segment], dict]:
    groups = phrases(words)
    if len(groups) < 2:
        return segments, {"drop": [], "hook": None, "title": ""}

    try:
        reply = BACKENDS[backend](build_prompt(groups), model)
        plan = parse_plan(reply, len(groups))
    except Exception as e:  # AI is a bonus; never fail the whole edit because of it
        log(f"  ! AI plan skipped: {e}")
        return segments, {"drop": [], "hook": None, "title": ""}

    def span(g: list[Word]) -> tuple[float, float]:
        return g[0].start, g[-1].end

    dropped = [span(groups[i]) for i in plan["drop"]]
    kept = _cut_out(segments, dropped)

    if plan["hook"] is not None:
        hs, he = span(groups[plan["hook"]])
        hook_segs = [Segment(max(s.start, hs - 0.05), min(s.end, he + 0.1))
                     for s in kept if s.end > hs and s.start < he]
        rest = _cut_out(kept, [(hs - 0.05, he + 0.1)])
        kept = hook_segs + rest

    return [s for s in kept if s.duration >= 0.15], plan


def _cut_out(segments: list[Segment], ranges: list[tuple[float, float]]) -> list[Segment]:
    out = []
    for seg in segments:
        pieces = [Segment(seg.start, seg.end)]
        for a, b in ranges:
            nxt = []
            for p in pieces:
                if b <= p.start or a >= p.end:
                    nxt.append(p)
                    continue
                if a > p.start:
                    nxt.append(Segment(p.start, a))
                if b < p.end:
                    nxt.append(Segment(b, p.end))
            pieces = nxt
        out.extend(pieces)
    return out
