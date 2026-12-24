# ADR-0012: Owner approval of tier 3, and the watcher
Status: accepted, 2026-12-24. Extends ADR-0003 and ADR-0011.

## Decision
- `live --approve ROLE` prints the newest draft and sends exactly that text after a "y". It still goes
  through `gate.decide`. Approval covers content only: a wrong recipient, an empty draft, a paused
  system or a newer message still stops it.
- `live --watch` runs one instance. It does nothing while the screen is locked, and gives up on a
  message after three failed tries and notifies the owner. A waiting draft is not redrafted.
- The watcher runs in the owner's session, not as a login item. macOS grants screen and
  accessibility access per app, so it ends when that app or the Mac stops.

## Observed
With SIP enabled again and after a restart, the database was still readable with the saved keys,
and an approved tier 3 reply was sent and confirmed.
