"""Screen sender for WeChat builds without an accessibility tree. Used only by Courier.

Enter is pressed only when one captured frame shows, together, the recipient's name, messages
matching that wxid's database history (ADR-0010) and the text just typed. The text proves the
frame is fresh: a hidden WeChat stops painting, so its old picture must never count (ADR-0011).
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from difflib import SequenceMatcher
from pathlib import Path

from . import config
from .identity import matches, norm

WECHAT = "com.tencent.xinWeChat"
TITLES = {"filehelper": {"File Transfer", "文件传输助手"}}
# Shown in an empty input box on hover.
PLACEHOLDERS = {"", *(norm(f"Hold {d} to input by voice") for d in ("mouse", "touchpad"))}
SIDEBAR, HEADER, INPUT_TOP, INPUT_BOTTOM = 300, 52, 142, 55  # points, measured on 4.2.1
IDLE = 3.0  # seconds without owner input before WeChat may come to the front

Row = tuple[int, int, str]  # x, y, text


class NotSafe(RuntimeError):
    """A check failed; Enter was not pressed."""


def regions(w: int, h: int) -> dict[str, tuple[int, int, int, int]]:
    return {"title": (SIDEBAR + 5, 5, 400, HEADER - 10),
            "pane": (SIDEBAR + 5, HEADER, w - SIDEBAR - 20, h - HEADER - INPUT_TOP - 5),
            "box": (SIDEBAR + 12, h - INPUT_TOP, w - SIDEBAR - 30, INPUT_TOP - INPUT_BOTTOM),
            "chats": (115, HEADER + 3, 140, h - HEADER - 5)}


def one_line(text: str) -> str:
    """Typing a newline could send half a message, so a draft is sent as one paragraph."""
    return " ".join(text.split())


def shows(box: str, text: str) -> bool:
    """The input box shows `text`, or its end when it is too long to fit."""
    seen, want = norm(box), norm(text)
    if len(seen) < min(len(want), 60) * 0.9:
        return False
    return SequenceMatcher(None, seen, want[-len(seen):], autojunk=False).ratio() >= 0.9


def listed(seen: str, name: str) -> bool:
    """For choosing a row to open, not for identity: long names may have one misread letter."""
    return seen == name or (len(name) >= 8 and len(seen) == len(name) and sum(a != b for a, b in zip(seen, name)) == 1)


class Screen:
    """The real screen. Tests use a double with the same methods."""

    def __init__(self):
        src = Path(__file__).with_name("screen_helper.swift")
        self.bin = config.STATE / "screen_helper"
        self._dir = tempfile.TemporaryDirectory()  # one frame, overwritten, removed on exit
        self.png = f"{self._dir.name}/frame.png"
        self.size = (0, 0)
        if not self.bin.exists() or self.bin.stat().st_mtime < src.stat().st_mtime:
            subprocess.run(["swiftc", "-O", str(src), "-o", str(self.bin)], check=True, timeout=180)
            self.state()
            self.frame("title", timeout=90)  # the first recognition loads the model

    def _run(self, *args, stdin: str | None = None, timeout: float = 20) -> str:
        r = subprocess.run([str(self.bin), *map(str, args)], input=stdin, capture_output=True, text=True, timeout=timeout)
        if r.returncode:  # never include the arguments: they may hold chat text
            raise NotSafe(f"{args[0]}: {r.stderr.strip()[:120]}")
        return r.stdout

    def state(self) -> dict:
        _, w, h, on, front, idle, locked = self._run("state").split()
        self.size = (int(w), int(h))
        return {"visible": on == "1", "front": front, "idle": float(idle), "locked": locked == "1"}

    def frame(self, *names: str, timeout: float = 20) -> dict[str, list[Row]]:
        """Capture once and read the named regions from that single frame."""
        for last in (False, False, True):  # a capture sometimes hangs; asking again works
            try:
                self._run("cap", self.png, timeout=4)
                break
            except subprocess.TimeoutExpired:
                if last:
                    raise NotSafe("cap: no picture of the window") from None
        rs = regions(*self.size)
        out: dict[str, list[Row]] = {n: [] for n in names}
        for line in self._run("ocr", self.png, self.size[0], *(v for n in names for v in rs[n]), timeout=timeout).splitlines():
            n, x, y, t = line.split("\t", 3)
            out[names[int(n)]].append((int(x), int(y), t))
        return out

    def remember(self) -> None:
        shutil.copy(self.png, self.png + ".before")

    def box_changed(self) -> bool:
        """Did the input box change visibly between remember() and the last frame?"""
        return int(self._run("differs", self.png + ".before", self.png, self.size[0], *regions(*self.size)["box"])) > 2000

    def commit(self, picture: bool = False) -> None:
        """Press Enter if title and input box still look like the last frame."""
        rs = regions(*self.size)
        self._run("commit", self.png, self.size[0], *rs["title"], *rs["box"], 3000 if picture else 400)

    def click(self, x: int, y: int) -> None: self._run("click", x, y)
    def scroll_down(self, x: int, y: int) -> None: self._run("scroll", x, y, -2000)
    def scroll_up(self, x: int, y: int) -> None: self._run("scroll", x, y, 2000)
    def type(self, text: str) -> None: self._run("type", stdin=text)
    def paste(self, path: str) -> None: self._run("paste", path)
    def front(self, bundle: str) -> None: self._run("front", bundle)
    def sleep(self, s: float) -> None: time.sleep(s)

    def clear_box(self) -> None:
        self._run("key", 0, "cmd")
        self._run("key", 51)


class ScreenSender:
    def __init__(self, db, screen=None, wait: float = 15, people: dict[str, str] | None = None, patience: float = 300):
        """`people` maps wxid to displayed name. `patience`: how long to wait for the owner to be idle."""
        self.db, self.screen, self.wait, self.patience = db, screen or Screen(), wait, patience
        self.titles = TITLES | {wxid: {name} for wxid, name in (people or {}).items()}

    @contextmanager
    def _visible(self):
        """Use WeChat where it is if it is on screen; else bring it forward briefly and go back after."""
        s, end = self.screen, time.time() + self.patience
        while True:
            st = s.state()
            if st["locked"]:
                raise NotSafe("screen is locked")
            # Not in front but visible: the owner is working elsewhere and is not disturbed.
            if (st["visible"] and st["front"] != WECHAT) or st["idle"] >= IDLE:
                break
            if time.time() >= end:
                raise NotSafe("owner is busy")
            s.sleep(1)
        if st["visible"]:
            yield
            return
        s.front(WECHAT)
        s.sleep(0.8)
        try:
            yield
        finally:
            s.front(st["front"])
            s.sleep(1.5)  # while spaces slide, WeChat looks visible but cannot be captured

    def _is(self, to: str, f: dict[str, list[Row]]) -> bool:
        if norm("".join(t for *_, t in f["title"])) not in {norm(t) for t in self.titles[to]}:
            return False
        return to in TITLES or matches(self.db.get_messages(to, limit=40), [t for *_, t in f["pane"]])

    def open(self, to: str) -> None:
        """Show the recipient's newest messages, or raise. Clicks and scrolls, never types."""
        s, want = self.screen, {norm(t) for t in self.titles[to]}
        w, h = s.size
        for attempt in range(3):
            f = s.frame("title", "pane")
            if self._is(to, f):
                return
            if norm("".join(t for *_, t in f["title"])) not in want:
                rows = [(x, y) for x, y, t in s.frame("chats")["chats"] if any(listed(norm(t), n) for n in want)]
                if len(rows) != 1:
                    if attempt == 2:
                        raise NotSafe("recipient is not listed exactly once")
                    seen = None
                    for _ in range(0 if rows else 15):  # the owner may have scrolled the chat list
                        s.scroll_up(180, h // 2)
                        s.sleep(0.3)
                        now = [t for *_, t in s.frame("chats")["chats"]]
                        if now == seen or any(listed(norm(t), n) for t in now for n in want):
                            break
                        seen = now
                    s.sleep(0.8)  # the window may still be drawing
                    continue
                s.click(*rows[0])
                s.sleep(0.7)
            s.scroll_down((SIDEBAR + w) // 2, h // 2)  # it may be scrolled up
            s.sleep(0.5)
        if not self._is(to, s.frame("title", "pane")):
            raise NotSafe("open chat is not the recipient")

    def send_text(self, to: str, text: str) -> dict:
        text = one_line(text)
        if not norm(text):
            raise NotSafe("text cannot be checked on screen")
        s = self.screen
        return self._send(to, lambda: s.type(text),
                          lambda f: shows("".join(t for *_, t in f["box"]), text),
                          lambda m: one_line(str(m.get("content") or "")) == text)

    def send_image(self, to: str, path: str) -> dict:
        """The box is empty before; a visible change after pasting proves the frame is fresh."""
        s = self.screen
        return self._send(to, lambda: s.paste(path), lambda f: s.box_changed(),
                          lambda m: str(m.get("type")) == "图片", picture=True)

    def send_voice(self, to: str, pcm: bytes) -> dict:
        """Record a voice message from the virtual microphone. It is sent only if WeChat listens to that microphone
        and the open chat is still the recipient; otherwise the recording is cancelled."""
        from . import call
        if to not in self.titles:
            raise NotSafe("recipient not supported on screen")
        if call.RESTORE.exists():
            raise NotSafe("a call is using the sound devices")
        s = self.screen
        with self._visible():
            self.open(to)
            if norm("".join(t for *_, t in s.frame("box")["box"])) not in PLACEHOLDERS:
                raise NotSafe("input box is not empty")
            before = {m["sort_seq"] for m in self.db.get_messages(to, limit=30)}
            w, h = s.size
            started = sent = False
            try:
                call.route(s, call.UIDS[::-1])  # recorded from 16ch, a voice message came out about 30 times too quiet
                s.sleep(0.5)
                with call.Sound(None, call.EAR) as sound:
                    s.click(w - 101, h - 34)
                    started = True
                    s.sleep(0.8)
                    if f"mic\t{call.UIDS[1]}" not in s._run("using"):
                        raise NotSafe("WeChat is not listening to the virtual microphone")
                    for block in call.blocks([pcm]):
                        sound.write(block)
                    s.sleep(0.4)
                    if not self._is(to, s.frame("title", "pane")):
                        raise NotSafe("open chat is not the recipient")
                    s.click(w - 42, h - 38)
                    sent = True
            finally:
                if started and not sent:
                    s.click(w - 244, h - 38)
                call.restore(s)
            verified = self._arrived(to, lambda m: str(m.get("type")) == "语音", before)
            if "mic\t" in s._run("using"):
                s.click(w - 244, h - 38)  # never leave a recording running
            return {"sent": True, "verified": verified}

    def send_file(self, to: str, path: str) -> dict:
        """Pasted like a picture; the database must then show a file with this name."""
        s, name = self.screen, Path(path).name
        return self._send(to, lambda: s.paste(path), lambda f: s.box_changed(),
                          lambda m: name in str(m.get("content") or ""), picture=True)

    def _send(self, to: str, put, shown, mine, picture: bool = False) -> dict:
        if to not in self.titles:
            raise NotSafe("recipient not supported on screen")
        s = self.screen
        with self._visible():
            self.open(to)
            if norm("".join(t for *_, t in s.frame("box")["box"])) not in PLACEHOLDERS:
                raise NotSafe("input box is not empty")
            before = {m["sort_seq"] for m in self.db.get_messages(to, limit=30)}
            w, h = s.size
            s.click((SIDEBAR + w) // 2, h - INPUT_TOP + 35)
            s.sleep(0.3)
            s.frame("box")
            s.remember()
            put()
            for attempt in range(3):  # a picture may still be drawing; every attempt repeats every check
                s.sleep(0.4 + 0.6 * attempt)
                f = s.frame("title", "pane", "box")
                ready = shown(f)
                try:
                    if not ready:
                        raise NotSafe("input box does not show the message")
                    if not self._is(to, f):
                        raise NotSafe("open chat is not the recipient")
                    s.commit(picture)
                    break
                except NotSafe as e:
                    if str(e) == "commit: changed" and attempt < 2:
                        continue
                    # Remove our own draft, but only from a box that still shows it.
                    if ready and shown(s.frame("box")):
                        s.clear_box()
                    raise
            verified = self._arrived(to, mine, before)
            if to != "filehelper":
                try:  # do not leave a parent's chat open under the owner's keyboard
                    self.open("filehelper")
                except NotSafe:
                    pass
            return {"sent": True, "verified": verified}

    def _arrived(self, to: str, mine, before: set) -> bool:
        """The database, not the screen, says whether it arrived."""
        end = time.time() + self.wait
        while True:
            if any(m["sort_seq"] not in before and mine(m)
                   for m in self.db.get_messages(to, limit=30)):
                return True
            if time.time() >= end:
                return False
            self.screen.sleep(0.5)
