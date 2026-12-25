# ADR-0015: Answer voice calls sentence by sentence
Status: accepted, 2026-12-24. Implements ADR-0005. Not yet tried on a real WeChat call.

## Decision
- Only incoming voice calls, only from roles in `[calls]`, only after the owner had time to answer. The window
  must show exactly one listed name, the words for a voice call, and a green and a red button. It never dials.
- Speech to text, a draft, `gate.decide()`, then speech. A speech-to-speech model answers faster but cannot be
  checked before it is heard. A held sentence is replaced by "Hans has to answer that himself", and the owner is told.
- The voice may be the owner's, cloned on this Mac (Qwen3-TTS 0.6B through MLX) from one recording of theirs.
  The recording is not sent to a cloning service. The first sentence always says it is Hans's AI assistant and
  that notes are kept; asked directly, it says so again.
- WeChat hears BlackHole 2ch and plays into BlackHole 16ch. The Mac's sound devices are switched for the call and
  put back after, also at the next start following a crash. The transcript stays in STATE/calls.
- The owner may write STATE/briefing/ROLE.md: plans, people and news this person may hear, and what is not known.
  Calls and text replies to that person use it, when asked. It is never in the repo.
- While a draft takes longer than 2.5 s, one of several short phrases is said, never the same one twice running.

## Observed
On an 8 GB M1: about 1 s to first sound, 0.9 s of work per second of speech, 3.6 GB at peak, so the model is loaded
while it rings and dropped after. A simulated call with a stock voice as the caller had gaps of 2-4 s before answers.

## Assumed
The look of the call window comes from strings in WeChat's own program, not from a real call. If it differs, the
call is left ringing. A caller is known only by name, because the window shows no wxid.
OpenAI retires `gpt-4o-mini-tts`, the stock voice, on 2027-01-06.

## Update, 2026-12-25: first real call missed
Observed: the caller was recognised, but the assistant gave up while the phone still rang for about 25 s.
Likely causes: the voice was loaded before answering, one unreadable frame ended the attempt, and a ringing window on
another desktop was invisible. Now the opening plays from disk while the voice loads, four bad looks in a row are
needed to give up, WeChat is brought forward once for a call on another desktop, and the green button is
pressed until a connected window is seen. Not yet confirmed on a real call.
Held health topics get a warmer sentence than other held topics.

Second real call, same day: green was pressed and the call connected, but the green button in the window's title bar was
taken for the accept button, so the assistant stayed silent. Title bars are now ignored and a running timer
with "Hang Up" counts as connected. Sound on a real call is still unconfirmed.

Sound check, same day: on a third call the assistant spoke, but it is not known whether the caller heard it. Offline, WeChat's
voice input transcribed the cloned voice from the virtual microphone correctly. During a call the default
devices are now checked every two seconds and set back if macOS switches to a phone or headset, and the owner is told
if WeChat has another microphone open. Hung window captures are cut off after 4 s and repeated.
