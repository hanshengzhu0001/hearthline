# ADR-0011: Live sending to people, with one-frame proof
Status: accepted, 2026-12-24. Replaces the "never opens a chat" and "filehelper only" parts of
ADR-0009 and extends ADR-0010.

## Context
The owner approved automatic sending for tiers 1-2. The earlier sender left about a second between
the last check and Enter, refused scrolled-up or voice-heavy chats, and took over the mouse.

Observed on 4.2.1: a WeChat window hidden in another space accepts events posted to its process but
does not repaint, so a capture of it can show the wrong chat.

## Decision
- Events go to the WeChat process only. The real mouse does not move.
- If WeChat is visible, it is used where it is. If it is hidden, wait for three idle seconds, bring
  it forward, send, and return to the previous app.
- Title, messages and the typed text must be in one captured frame. The typed text proves the frame
  is fresh. Just before Enter a new capture must match that frame's title and input box.
- WeChat keeps drafts per chat, so a switch after typing should leave the text behind (assumed).
- The sender opens the chat from the visible list and scrolls to the newest message.
- A time label equal to a message's minute counts 2 as evidence, which helps voice and pictures.
- `wechat_ai.live` sends tiers 1-2. Tier 3, forwards and files only notify the owner. A PAUSED file
  stops it; six messages per person per hour is the limit; an outdated draft is dropped.

## Observed
Three sends confirmed in the database: two to filehelper (one from hidden) and one tier 2 reply to a
person. Each filehelper send took 5 to 6 seconds. Both real chats recovered after being scrolled up.

## Consequences
- The gap before Enter is now very short, not zero.
- Fully hidden sending is not possible while WeChat is full screen in another space.
- It refuses if the person is not in the visible part of the chat list, or if there is too little evidence.
- Line breaks become spaces, because typing one could send half a message.
