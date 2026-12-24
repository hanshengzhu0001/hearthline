# ADR-0010: Match visible messages before sending to a person
Status: accepted, 2026-12-24. Extends ADR-0002 and ADR-0009.

## Context
On WeChat 4.2.1 the screen shows a name, not a wxid, and names can repeat.

## Decision
- The title must match, and the visible messages must match the newest ones stored for that wxid,
  in order, starting from the newest text or voice message.
- A text of six or more characters counts 2; a shorter text or a voice length counts 1. A send
  needs 4 points and at least one such longer text.
- The check runs before typing and again before Enter.
- `ScreenSender` accepts only filehelper unless the caller passes `people`. No code does yet.

## Observed
Read-only, on two real chats: the right person scored 11 and 12, every wrong pairing scored 0
and was refused. Nothing was typed. No send to a person has been tried.

## Consequences
It refuses when the chat is scrolled up, or shows mostly images, calls or voice.
About a second passes between the last check and Enter, so a chat switched in that gap is not caught.
