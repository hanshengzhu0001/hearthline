# ADR-0013: Daily report and paper discussion
Status: accepted, 2026-12-24. Extends ADR-0004 and ADR-0011.

## Decision
- With `[daily_report] hour` set, the watcher sends each contact one summary of the day, drafted only
  from notes changed that day. No notes means no report, and the owner is told. Off by default.
- It passes the same gate and screen checks. If the screen is locked at that hour, it is sent after
  unlocking, up to 12 hours late. It waits while a message from that person needs the owner.
- Contacts with the "persuasive" style also get one paper or repo from links they shared: goal, method,
  formula, results, limits, and the link to the owner's work. The model must check the original first
  and must not claim the owner read, ran or reproduced something unless the notes say so.

## Consequences
The model does the source check, so a wrong detail is still possible. Forwarded chats are not used as topics.
