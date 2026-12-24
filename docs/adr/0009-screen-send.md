# ADR-0009: Screen sending, filehelper only
Status: accepted, 2026-12-24

## Context
WeChat 4.2.1 exposes no accessibility tree, so the wechatcli sender cannot work. A first
coordinate attempt clicked y=92 instead of the search bar at y=28. That is a chat row, and
the search term was sent to a real contact. Nothing checked the open chat before Enter.
Search is also unsafe: for "File Transfer" the first result was an unrelated group.

## Decision
- The sender never opens a chat. The recipient's chat must already be open.
- It reads the chat title by local OCR before typing and again before Enter, checks that the
  input box was empty and then shows the text, and presses Enter only if WeChat is in front.
- Any mismatch stops the send. The database confirms delivery.
- Only filehelper is allowed. A title is not a wxid (ADR-0002), so real contacts need a
  stronger identity check and a new ADR first.

## Consequences
WeChat must be visible and the mouse is used briefly. A pasted text may stay in the input box
after a failed check. A short gap remains between the last title check and Enter.
