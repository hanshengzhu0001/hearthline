"""Live mode: draft like shadow mode, then send tier 1-2 through Courier. Tier 3 only notifies the owner.

  python -m wechat_ai.live --watch         keep running
  python -m wechat_ai.live --approve mom   read the waiting draft, then send it or not
  touch "~/Library/Application Support/wechat_ai/PAUSED"   stop sending at once
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from . import config
from .courier import Courier
from .screen import NotSafe, ScreenSender
from .shadow import DRAFTS, QUIET_SECONDS, build

PAUSED = config.STATE / "PAUSED"
PER_HOUR = 6  # per person; more than this looks like a loop, so ask
REPORTS = config.STATE / "reports.json"  # role -> last day reported
CATCH_UP = 12  # hours after the set time in which a missed report (locked screen) is still sent
TRIES = 3     # per incoming message, then ask


class Retry(RuntimeError):
    """Not sent because of the screen, not the content."""


def notify(text: str) -> None:
    """A macOS notification. Never contains chat text."""
    text = text.replace("\\", "").replace('"', "")
    subprocess.run(["osascript", "-e", f'display notification "{text}" with title "Hearthline"'], capture_output=True)


def report_day(now: datetime, hour: int | None) -> date | None:
    """The day to report on, if a report is due now. A morning hour reports on the day before."""
    if hour is None:
        return None
    start = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if start > now:
        start -= timedelta(days=1)
    if now - start >= timedelta(hours=CATCH_UP):
        return None
    return start.date() - timedelta(days=1) if hour < 12 else start.date()


def reported() -> dict[str, str]:
    return json.loads(REPORTS.read_text()) if REPORTS.exists() else {}


def mark(role: str, day: str | None) -> None:
    REPORTS.write_text(json.dumps(reported() | {role: day}))


@contextmanager
def lock(name: str, wait: bool):
    """One watcher at a time, and one send at a time."""
    with open(config.STATE / f"{name}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        yield


def last_draft(role: str) -> dict | None:
    if not DRAFTS.exists():
        return None
    recs = [json.loads(x) for x in DRAFTS.read_text(encoding="utf-8").splitlines()]
    return next((r for r in reversed(recs) if r["role"] == role), None)


class Live:
    def __init__(self, shadow, courier: Courier, notify=notify, now=time.time, speak=None):
        self.shadow, self.courier, self.notify, self.now = shadow, courier, notify, now
        self.speak = speak  # text -> sound, for people who get voice messages
        self.times: dict[str, deque] = defaultdict(deque)

    def _newest(self, role: str) -> int:
        return self.shadow.db.get_messages(self.shadow.ids[role], limit=1)[0]["sort_seq"]

    def step(self, role: str) -> str:
        rec = self.shadow.run_once(role)
        if not rec or not rec["needs_reply"] or not rec["reply"].strip():
            return "nothing to send"
        if rec["tier"] >= 3 or rec["forward"] or rec["paper"]:
            return self._ask(role, "needs you")  # forwards and files are not automated
        sent = self.times[role]
        while sent and self.now() - sent[0] > 3600:
            sent.popleft()
        if len(sent) >= PER_HOUR:
            return self._ask(role, "hourly limit reached")
        if self._newest(role) != rec["seq"]:
            return "new message arrived, draft dropped"
        return self._deliver(role, rec)

    def report(self, role: str, day: date) -> str:
        """Send the daily report. Marked before sending, so a crash can lose one but never repeat one."""
        before = reported().get(role)
        rec = self.shadow.report(role, day)
        mark(role, day.isoformat())
        if not rec["needs_reply"] or not rec["reply"].strip():
            return self._ask(role, "no report, nothing in the notes")
        if rec["tier"] >= 3 or rec["forward"] or rec["paper"]:
            return self._ask(role, "report needs you")
        if self._newest(role) != rec["seq"]:
            mark(role, before)
            return "new message arrived, report postponed"
        try:
            return "report " + self._deliver(role, rec)
        except Retry:
            mark(role, before)
            raise

    def approve(self, role: str, rec: dict) -> str:
        """Send the exact draft the owner has just read."""
        if self._newest(role) != rec["seq"]:
            return "new message arrived, draft is out of date"
        return self._deliver(role, rec, owner_approved=True)

    def _deliver(self, role: str, rec: dict, **kw) -> str:
        self.courier.paused = PAUSED.exists()
        if self.speak and role in config.voice_replies() and rec.get("kind") != "report":
            kw["voice"] = self.speak
        try:
            r = self.courier.deliver(recipient=self.shadow.ids[role], incoming=rec["incoming"], draft=rec["reply"],
                                     model_tier=rec["tier"], card=rec.get("card"), doc=rec.get("doc"), **kw)
        except NotSafe as e:
            raise Retry(str(e)) from e
        if not r.sent:
            return self._ask(role, "needs you")
        self.times[role].append(self.now())
        if r.card and r.card != "sent":
            self._ask(role, "reply sent, picture " + r.card)
        if r.doc and r.doc != "sent":
            print(f"{role}: document {r.doc}", flush=True)
            self._ask(role, "report sent, but check the PDF")
        elif r.doc:
            return "sent as PDF" if r.verified else self._ask(role, "sent, delivery not confirmed")
        return "sent" + (" with picture" if r.card == "sent" else "") if r.verified else self._ask(role, "sent, delivery not confirmed")

    def _ask(self, role: str, why: str) -> str:
        self.notify(f"{role}: {why}")
        return why


def skip_past(roles, now: datetime) -> None:
    """The first report is the next one due, not one for a day before reports were switched on."""
    day = report_day(now, config.report_hour()) or now.date() - timedelta(days=1)
    for role in roles:
        if config.report_hour() is not None and role not in reported():
            mark(role, day.isoformat())


def watch(live: Live, once: bool) -> None:
    shadow, screen = live.shadow, live.courier._sender.screen
    tries: dict[tuple, int] = defaultdict(int)
    done: dict[str, int] = {}
    for role in shadow.ids:  # a draft already waiting for the owner must not change under them
        rec = last_draft(role)
        if rec and rec["tier"] >= 3:
            done[role] = rec["seq"]
    skip_past(shadow.ids, datetime.now())
    while True:
        for role, user in shadow.ids.items():
            seq = None
            try:
                last = shadow.db.get_messages(user, limit=1)
                if not last or last[0]["sort_seq"] == done.get(role) or PAUSED.exists():
                    continue
                if time.time() - last[0]["create_time"] < QUIET_SECONDS or screen.state()["locked"]:
                    continue
                seq = last[0]["sort_seq"]
                with lock("send", wait=True):
                    result = live.step(role)
                if not result.startswith("new message"):
                    done[role] = seq
            except Exception as e:
                result = f"{type(e).__name__}: {e}" if isinstance(e, Retry) else type(e).__name__
                if seq is not None:
                    tries[role, seq] += 1
                    if tries[role, seq] >= TRIES:
                        done[role] = seq
                        live.notify(f"{role}: could not reply, needs you")
            if result != "nothing to send" or once:
                print(time.strftime("%m-%d %H:%M:%S"), role, result, flush=True)
        day = report_day(datetime.now(), config.report_hour())
        for role, user in shadow.ids.items() if day and not PAUSED.exists() else ():
            try:
                last = shadow.db.get_messages(user, limit=1)
                if reported().get(role) == day.isoformat() or not last or screen.state()["locked"]:
                    continue
                # Answer first: no cheerful report on top of a message that still waits.
                rec, seq = last_draft(role), last[0]["sort_seq"]
                if last[0].get("sender_username") != shadow.me and (
                        done.get(role) != seq or (rec and rec["seq"] == seq and rec["tier"] >= 3)):
                    continue
                with lock("send", wait=True):
                    result = live.report(role, day)
            except Exception as e:
                result = f"report {type(e).__name__}"
                tries[role, day] += 1
                if tries[role, day] >= TRIES:
                    mark(role, day.isoformat())
                    live.notify(f"{role}: report could not be sent")
            print(time.strftime("%m-%d %H:%M:%S"), role, result, flush=True)
        if once:
            return
        time.sleep(10)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--watch", action="store_true", help="keep running; without it, one pass")
    ap.add_argument("--approve", metavar="ROLE", help="show the newest draft for ROLE and ask before sending it")
    args = ap.parse_args()
    os.umask(0o077)
    shadow = build()
    people = {shadow.ids[r]: c.name for r, c in shadow.people.items()}
    from .call import spoken
    speak = lambda text: spoken(shadow.brain.client, text)
    live = Live(shadow, Courier(ScreenSender(shadow.db, people=people), frozenset(people)), speak=speak)
    if args.approve:
        rec = last_draft(args.approve)
        if not rec or not rec["reply"].strip():
            raise SystemExit("no draft waiting")
        print(rec["reply"])
        if rec.get("doc"):
            print("\nas this PDF:", rec["doc"]["path"], "\nwith this note:", rec["doc"]["note"])
        elif rec.get("card"):
            print("\nand this picture:", rec["card"]["path"])
        if input("\nSend exactly this? [y/N] ").strip().lower() != "y":
            raise SystemExit("not sent")
        with lock("send", wait=True):
            print(live.approve(args.approve, rec))
        return
    try:
        with lock("watch", wait=False):
            watch(live, once=not args.watch)
    except BlockingIOError:
        raise SystemExit("already running")


if __name__ == "__main__":
    main()
