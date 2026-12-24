"""Screen sender for WeChat builds without an accessibility tree. Used only by Courier.

It never picks a chat. The right chat must already be open, and its title is read
from the screen before typing and again before Enter. Any mismatch stops the send.
Titles are not unique, so for a person the visible messages must also match that wxid's
newest messages in the local database (ADR-0010). filehelper needs only the title (ADR-0009).
"""
from __future__ import annotations

import subprocess
import tempfile
import time
from difflib import SequenceMatcher
from pathlib import Path

from . import config
from .identity import matches, norm

TITLES = {"filehelper": {"File Transfer", "文件传输助手"}}
PLACEHOLDER = "Hold mouse to input by voice"  # shown in an empty box on hover
SIDEBAR, HEADER, INPUT_TOP, INPUT_BOTTOM = 300, 52, 142, 55  # points, measured on 4.2.1


class NotSafe(RuntimeError):
    """A check failed; Enter was not pressed."""


def _run(*cmd: str, **kw) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20, **kw)
    if r.returncode:  # the command itself may hold chat text, so report only its name
        raise NotSafe(f"{Path(cmd[0]).name}: {r.stderr.strip()[:200]}")
    return r.stdout


class Screen:
    """The real screen. Tests use a double with the same methods."""

    def __init__(self):
        src = Path(__file__).with_name("screen_helper.swift")
        self.bin = config.STATE / "screen_helper"
        if not self.bin.exists() or self.bin.stat().st_mtime < src.stat().st_mtime:
            subprocess.run(["swiftc", str(src), "-o", str(self.bin)], check=True, timeout=120)

    def _script(self, body: str) -> str:
        return _run("osascript", "-e", f'tell application "System Events"\n{body}\nend tell').strip()

    def activate(self) -> None:
        _run("osascript", "-e", 'tell application "WeChat" to activate')
        time.sleep(0.6)

    def window(self) -> tuple[int, int, int, int]:
        v = self._script('tell process "WeChat" to get {position, size} of window 1')
        return tuple(int(x) for x in v.split(","))

    def read(self, x: int, y: int, w: int, h: int) -> str:
        with tempfile.TemporaryDirectory() as d:  # screenshots are not kept
            p = f"{d}/r.png"
            _run("screencapture", "-x", f"-R{x},{y},{w},{h}", p)
            return _run(str(self.bin), "ocr", p).strip()

    def click(self, x: int, y: int) -> None:
        _run(str(self.bin), "click", str(x), str(y))
        time.sleep(0.4)

    def _key(self, action: str) -> bool:
        """Press a key only if WeChat is in front at that moment."""
        return self._script('set appName to name of first process whose frontmost is true\n'
                            'if appName is "WeChat" then\n'
                            f'{action}\nreturn "ok"\nend if') == "ok"

    def paste(self, text: str) -> bool:
        env = {"LC_ALL": "en_US.UTF-8", "PATH": "/usr/bin:/bin"}
        old = _run("pbpaste", env=env)
        _run_in = lambda s: subprocess.run(["pbcopy"], input=s, text=True, check=True, env=env)
        _run_in(text)
        try:
            ok = self._key('keystroke "v" using command down')
            time.sleep(0.8)
            return ok
        finally:
            _run_in(old)

    def enter(self) -> bool:
        return self._key("key code 36")


class ScreenSender:
    def __init__(self, db, screen=None, wait: float = 15, people: dict[str, str] | None = None):
        """`people` maps wxid to displayed name. Empty by default: only filehelper can be sent to."""
        self.db, self.screen, self.wait = db, screen or Screen(), wait
        self.titles = TITLES | {wxid: {name} for wxid, name in (people or {}).items()}

    def check(self, to: str, x: int, y: int, w: int, h: int) -> None:
        """Raise unless the open chat is `to`. Reads only."""
        if self.screen.window() != (x, y, w, h):
            raise NotSafe("window moved")
        seen = self.screen.read(x + SIDEBAR + 5, y + 5, 400, HEADER - 10)
        if norm(seen) not in {norm(t) for t in self.titles[to]}:
            raise NotSafe("open chat is not the recipient")
        if to not in TITLES:
            pane = self.screen.read(x + SIDEBAR + 5, y + HEADER, w - SIDEBAR - 20, h - HEADER - INPUT_TOP - 5)
            if not matches(self.db.get_messages(to, limit=30), pane.splitlines()):
                raise NotSafe("visible messages do not match the recipient")

    def send_text(self, to: str, text: str) -> dict:
        if to not in self.titles:
            raise NotSafe("recipient not supported on screen")
        if not norm(text):
            raise NotSafe("text cannot be checked on screen")
        s = self.screen
        s.activate()
        x, y, w, h = s.window()
        box = (x + SIDEBAR + 12, y + h - INPUT_TOP, w - SIDEBAR - 30, INPUT_TOP - INPUT_BOTTOM)
        self.check(to, x, y, w, h)
        if norm(s.read(*box)) not in {"", norm(PLACEHOLDER)}:
            raise NotSafe("input box is not empty")
        before = {m["sort_seq"] for m in self.db.get_messages(to, limit=30)}
        s.click(box[0] + box[2] // 2, box[1] + box[3] // 2)
        if not s.paste(text):
            raise NotSafe("WeChat lost focus")
        if SequenceMatcher(None, norm(s.read(*box)), norm(text), autojunk=False).ratio() < 0.9:
            raise NotSafe("input box does not show the text")
        self.check(to, x, y, w, h)
        if not s.enter():
            raise NotSafe("WeChat lost focus")
        end = time.time() + self.wait
        while True:  # the database, not the screen, says whether it arrived
            if any(m["sort_seq"] not in before and str(m.get("content") or "").strip() == text.strip()
                   for m in self.db.get_messages(to, limit=30)):
                return {"sent": True, "verified": True}
            if time.time() >= end:
                return {"sent": True, "verified": False}
            time.sleep(1)

    def send_file(self, to: str, path: str) -> dict:
        raise NotSafe("files are not supported on screen")
