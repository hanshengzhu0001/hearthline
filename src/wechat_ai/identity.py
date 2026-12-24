"""Is the chat on screen really this wxid? Compare what is visible with the local database.

Walk back from the newest message. Each text or voice message must appear on screen, in
order, above the one before it; stop at the first that does not. A distinctive text or a time
label equal to that message's minute counts 2, a voice length or short text counts 1. Titles can
repeat, a recent conversation does not.
"""
from __future__ import annotations

import re
import time
from difflib import SequenceMatcher

NEEDED = 4
HEAD = 24  # characters compared per text; enough to be distinctive, short enough to be visible


def norm(s: str) -> str:
    return "".join(re.findall(r"\w", s.lower()))


def _token(m: dict) -> tuple[str, str | int] | None:
    """What a message looks like on screen, or None if it has no readable form."""
    body = str(m.get("content") or "")
    if m.get("type") == "语音":
        ms = re.search(r'voicelength="(\d+)"', body)
        return ("voice", round(int(ms.group(1)) / 1000)) if ms else None
    if m.get("type") == "文本":
        t = norm(re.sub(r"\[[^\[\]]{1,8}\]", "", body))  # [微笑] is drawn as a picture
        return ("text", t[:HEAD]) if t else None
    return None


def _shows(kind: str, want: str | int, lines: list[str], i: int) -> bool:
    if kind == "voice":
        m = re.search(r"(\d{1,3})\s*[\"”“″'’]{1,2}\s*$", lines[i])
        return bool(m) and abs(int(m.group(1)) - want) <= 1
    if len(want) < 4:
        return norm(lines[i]) == want
    seen = norm("".join(lines[i:i + 4]))[:len(want)]  # long messages wrap
    return SequenceMatcher(None, seen, want, autojunk=False).ratio() >= 0.85


def _clock(m: dict) -> str | None:
    return time.strftime("%H:%M", time.localtime(m["create_time"])) if m.get("create_time") else None


def _label(line: str) -> str | None:
    """"10:09" from "10:09" or "Yesterday 10:09". Call lengths and voice lengths are not labels."""
    m = re.fullmatch(r"(?:[^\d:：]{1,12}|[\d/年月日-]{3,11})?\s*(\d{1,2})[:：](\d{2})", line.strip())
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m and "uration" not in line and "时长" not in line else None


def score(newest_first: list[dict], lines: list[str]) -> int:
    """Evidence that `lines` (top to bottom) show this conversation. 0 if its newest message is absent."""
    total, below, strong = 0, len(lines), False
    for m in newest_first:
        tok = _token(m)
        if tok is None:
            # A picture or call has no text to read, but it may have a time label right above it.
            at = next((i for i in range(below - 1, -1, -1) if _label(lines[i])), None)
            if total and at is not None and _label(lines[at]) == _clock(m):
                total, below, strong = total + 2, at, True
            continue
        at = next((i for i in range(below - 1, -1, -1) if _shows(*tok, lines, i)), None)
        if at is None:
            break
        distinctive = tok[0] == "text" and len(tok[1]) >= 6
        total, below, strong = total + (2 if distinctive else 1), at, strong or distinctive
        if at and _label(lines[at - 1]) and _label(lines[at - 1]) == _clock(m):
            total, below, strong = total + 2, at - 1, True
    return total if strong else 0


def matches(newest_first: list[dict], lines: list[str]) -> bool:
    return score(newest_first, lines) >= NEEDED
