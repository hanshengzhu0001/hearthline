# ADR-0017: Voice replies, and calls when WeChat picks its own microphone
Status: accepted, 2026-12-25. Extends ADR-0015.

## Observed
- In a real call WeChat ignored the default microphone. It opened an iPhone's, then the Mac's own, never BlackHole. The
  caller most likely heard nothing.
- Voice messages and voice input do follow the default. A sentence recorded and played back came through word for word.
- The Mac's microphone hears the Mac's speakers well enough for a word-for-word transcription.

## Decision
- Calls stay on BlackHole only, at the owner's request; a speaker route was built, used on one call and removed. WeChat had
  BlackHole 16ch open in every call, so the assistant now speaks into 16ch and listens on 2ch.
- `--join`: the owner dials and the assistant speaks once that person answers. The opening says so.
- People listed in `[voice_replies]` get replies as voice messages in the owner's cloned voice. Each one starts by saying an AI
  assistant is speaking. If it cannot be sent, the owner is told; text is not sent instead.
- A recording is sent only if WeChat listens to the virtual microphone and the open chat is the recipient.

## Not confirmed
Sound in either direction on a real call.
