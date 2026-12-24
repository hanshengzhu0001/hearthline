"""Live mode: draft like shadow mode, then send tier 1-2 through Courier. Tier 3 only notifies the owner.

Stop it at once:  touch "~/Library/Application Support/wechat_ai/PAUSED"
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from collections import defaultdict, deque

from . import config
from .courier import Courier
from .screen import NotSafe, ScreenSender
from .shadow import QUIET_SECONDS, build

PAUSED = config.STATE / "PAUSED"
PER_HOUR = 6  # per person; more than this looks like a loop, so ask


def notify(text: str) -> None:
    """A macOS notification. Never contains chat text."""
    subprocess.run(["osascript", "-e", f'display notification "{text}" with title "Hearthline"'], capture_output=True)


class Live:
    def __init__(self, shadow, courier: Courier, notify=notify, now=time.time):
        self.shadow, self.courier, self.notify, self.now = shadow, courier, notify, now
        self.times: dict[str, deque] = defaultdict(deque)

    def step(self, role: str) -> str:
        rec = self.shadow.run_once(role)
        if not rec or not rec["needs_reply"] or not rec["reply"].strip():
            return "nothing to send"
        if rec["tier"] >= 3 or rec["forward"] or rec["paper"]:
            return self._ask(role, "needs you")  # forwards and files are not automated
        user, sent = self.shadow.ids[role], self.times[role]
        while sent and self.now() - sent[0] > 3600:
            sent.popleft()
        if len(sent) >= PER_HOUR:
            return self._ask(role, "hourly limit reached")
        if self.shadow.db.get_messages(user, limit=1)[0]["sort_seq"] != rec["seq"]:
            return "new message arrived, draft dropped"
        self.courier.paused = PAUSED.exists()
        try:
            r = self.courier.deliver(recipient=user, incoming=rec["incoming"], draft=rec["reply"], model_tier=rec["tier"])
        except NotSafe as e:
            return self._ask(role, f"not sent: {e}")
        if not r.sent:
            return self._ask(role, "needs you")
        sent.append(self.now())
        return "sent" if r.verified else self._ask(role, "sent, delivery not confirmed")

    def _ask(self, role: str, why: str) -> str:
        self.notify(f"{role}: {why}")
        return why


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--watch", action="store_true", help="keep running; without it, one pass")
    ap.add_argument("--role", action="append", help="only this contact (repeatable)")
    args = ap.parse_args()
    shadow = build()
    people = {shadow.ids[r]: c.name for r, c in shadow.people.items()}
    live = Live(shadow, Courier(ScreenSender(shadow.db, people=people), frozenset(people)))
    done: dict[str, int] = {}
    while True:
        for role in args.role or list(shadow.ids):
            try:
                last = shadow.db.get_messages(shadow.ids[role], limit=1)
                if not last or last[0]["sort_seq"] == done.get(role) or PAUSED.exists():
                    continue
                if time.time() - last[0]["create_time"] < QUIET_SECONDS:
                    continue
                result = live.step(role)
                if not result.startswith("new message"):
                    done[role] = last[0]["sort_seq"]
                print(f"{role}: {result}", flush=True)
            except Exception as e:
                if not args.watch:
                    raise
                print(f"{role}: {type(e).__name__}", file=sys.stderr, flush=True)
        if not args.watch:
            return
        time.sleep(10)


if __name__ == "__main__":
    main()
