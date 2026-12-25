<div align="center">

<img src="docs/img/logo.svg" alt="" width="120">

# Hearthline

### A guarded, **local-first** AI that handles your family chat on WeChat — and never says anything you wouldn't.

*It reads their text, voice, photos and links, drafts a reply grounded in your real life, and refuses to send anything sensitive without you.*

[![tests](https://img.shields.io/badge/tests-133%20passing-brightgreen)](#)
[![python](https://img.shields.io/badge/python-3.12-blue)](#)
[![local-first](https://img.shields.io/badge/data-local--first-success)](#)
[![license](https://img.shields.io/badge/license-MIT-black)](LICENSE)
[![platform](https://img.shields.io/badge/macOS-Apple%20Silicon-lightgrey)](#)

</div>

<p align="center"><img src="docs/img/demo.png" alt="Example chat: three messages from Mom get one reply; a question about money is held for the owner" width="460"></p>

<p align="center"><img src="docs/img/hearthline.png" alt="Hearthline" width="860"></p>

---

## 🤔 Why

Your parents message you every day. You love them; you're also buried in work. The lazy fix — point an LLM at the chat and let it autoreply — is a **terrible** idea: it will cheerfully wire money, confirm a flight, reassure them about a health scare, or hallucinate your week. The hard part was never generating text. **The hard part is knowing when a machine must shut up and tap you on the shoulder.**

Hearthline is built around that line.

## ✨ What makes it different

- 🛡️ **Guardrail-first autonomy.** Every outgoing message passes one gate. The model proposes a risk tier; deterministic rules can only ever *raise* it, never lower it. Money, health, safety, visa/legal, big commitments, credentials, or any recipient not on your allowlist → **it stops and asks you.** The model is never trusted to decide it's safe.
- 🎙️ **The first open decoder for WeChat 4.2.x Opus voice** (`#!OPUS_RAW_V1`), alongside legacy `#!SILK_V3`. Existing tools decode SILK only — so they go deaf the moment WeChat ships a new client. Hearthline transcribes both.
- 📚 **Grounded, not hallucinated.** Replies are answered from a local full-text index of *your own work* (research notes, resume, coursework). House rule: **may omit bad news, may never invent a fact.** A direct question about something omitted escalates to you.
- 👀 **Shadow mode.** Before it can send a single message, it runs as a pure observer: it drafts, labels risk, and writes to a local log you review. Autonomy is opt-in, per tier, after you've seen it behave.
- 📄 **Paper-aware.** Dad sends a hype article? It pulls the real arXiv PDF and, if it's long, **trims it to the pages that matter** (abstract, method, equations, results, limits) before discussing method and math.
- 🔒 **Local-first.** Your chat database, keys and knowledge index stay on your Mac. To draft a reply, the recent chat, its photos and voice, and matching notes go to OpenAI under your own key. No Hearthline server, no telemetry.

## 📊 How it compares

> Columns reflect each project's own docs as of Dec 2026. Hearthline focuses on *safety + multimodal understanding*, not just reply generation.

| Capability | 🏡 **Hearthline** | wechatcli | WeChat-MCP | Generic LLM auto-reply |
|---|:---:|:---:|:---:|:---:|
| Reads encrypted local DB (no scraping the screen) | ✅ | ✅ | ❌ (UI only) | ❌ |
| Voice: **WeChat 4.2.x Opus** | ✅ | ❌ | ❌ | ❌ |
| Voice: legacy SILK | ✅ | ✅ | ❌ | ❌ |
| Image understanding (vision) | ✅ | ❌ | ❌ | ~ |
| Links + **arXiv paper fetch & auto-trim** | ✅ | ❌ | ❌ | ❌ |
| **Risk-tiered send gate (rules override the model)** | ✅ | ❌ | ❌ | ❌ |
| Grounded in *your* work, never fabricates | ✅ | ❌ | ❌ | ~ |
| **Shadow mode** (draft → human review → zero-send) | ✅ | ❌ | ❌ | ❌ |
| **Matches on-screen messages to the recipient's DB history before Enter** (beyond a name check) | ✅ 🧪 | ❌ | ❌ | ❌ |
| Background send (no stolen focus) | ~ only while WeChat is visible | ✅ | ❌ | ~ |
| Chat database stays on your Mac (drafting uses your own OpenAI key) | ✅ | ✅ | ✅ | ~ |
| Daily report from your notes as a PDF: progress table, one checked paper, formulas, chart, links | ✅ | ❌ | ❌ | ❌ |
| Paper explained on one picture: each formula beside its step, symbol table, chart | ✅ | ❌ | ❌ | ❌ |
| Answers voice calls, every sentence gated, AI disclosed first | 🧪 simulated only | ❌ | ❌ | ❌ |

> 🧪 Sending is experimental. WeChat 4.2.1 on our test Mac exposes no accessibility tree, so Hearthline posts events to the WeChat process and checks the window by local OCR. The mouse is never moved. If WeChat is hidden, it comes forward for a few seconds once you are idle, then your app returns ([ADR-0011](docs/adr/0011-live-sending.md)).

## 🧠 How it works

```
WeChat local DB ──decrypt(read-only)──▶ understand ──▶ draft (grounded in your work)
   voice→Opus/SILK→transcribe                │                      │ reply + risk tier
   image→vision                              │                      ▼
   link/article→fetch   paper→arXiv+trim     │             ┌─────────────────┐
                                             └────────────▶│   gate.decide   │
                                                           └───┬─────────┬───┘
                                                     tier 1–2  │         │  tier 3
                                                    auto-send ◀┘         └▶ ask you
```

### What it reads, and when it talks

**Before each reply it reads the last 30 messages of that chat.** Everything they sent since your side last spoke is handled together and gets one reply, not one reply per message. New voice messages are transcribed, and new photos (up to 6) and links are opened. Older ones in the 30 count as context only: it sees that there was a photo or voice message, not what was in it.

**Text turns**

1. **Wait.** It starts only after the chat has been quiet for 45 seconds, because people send several short messages in a row.
2. **Draft.** One reply for the whole batch, then the gate.
3. **Look again.** If anything new arrived while it was drafting, or you replied yourself, the draft is dropped. New messages start again from step 1.
4. **Check the chat.** Before Enter, what is on screen must match that person's recent messages in the database (up to 40 are compared).
5. **Stop.** Once your side has spoken, it waits for them. The daily report is the one message it starts by itself.

It sends one person at most 6 messages an hour. After that it asks you.

**Call turns** (tested in simulation, not yet on a real call)

- It lets the phone ring first (`ring_seconds`), so you can answer. Then it says it is an AI assistant.
- About 0.9 seconds of silence means they have finished. If an answer takes longer than 2.5 seconds, it says a short filler such as "let me think".
- If they talk over it, it stops and listens.
- After about 24 seconds of silence it asks if they are still there. After 12 more it says goodbye and hangs up. A call lasts 20 minutes at most.

Every behaviour is an [ADR](docs/adr/). The gate is the one chokepoint — [`gate.py`](src/wechat_ai/gate.py) — and nothing else is allowed to send.

## 🚀 Quick start (one script)

```bash
git clone https://github.com/<you>/hearthline && cd hearthline
./setup.sh            # deps, venv, config, knowledge index — all of it
```

Then, once (keys live only on your Mac, 0600):

```bash
./setup.sh keys       # guides you through a one-time key extraction
PYTHONPATH=src .venv/bin/python -m wechat_ai.shadow --watch   # observe, draft, send nothing
PYTHONPATH=src .venv/bin/python -m wechat_ai.live --watch     # sends tier 1-2 by itself, asks you about tier 3
PYTHONPATH=src .venv/bin/python -m wechat_ai.live --approve mom   # read a tier 3 draft, then send exactly that or not
PYTHONPATH=src .venv/bin/python -m wechat_ai.call --rehearse      # talk to the call assistant without WeChat (needs .[calls])
PYTHONPATH=src .venv/bin/python -m wechat_ai.call --watch         # answer listed callers (needs BlackHole 2ch + 16ch)
touch "$HOME/Library/Application Support/wechat_ai/PAUSED"        # stop all sending
```

Optional: write what a person may hear from you this week (plans, news, and what you *don't* know yet) in `STATE/briefing/<role>.md`. Replies and calls to that person use it when asked.

Requirements: macOS on Apple Silicon, WeChat 4.2.x, an OpenAI API key. `setup.sh` checks the rest.

## 🧯 The safety model

| Tier | Meaning | Default |
|---|---|---|
| **1** | small talk | auto |
| **2** | substantive, factual | auto |
| **3** | money · health · safety · visa/legal · big commitments · credentials · unknown recipient · *model unsure* | **you approve** |

The final tier is `max(model's label, rule label)`. Doubt always resolves upward. ~5% of messages are meant to reach you; it's a target you measure, not a quota.

## ⚖️ Ethics & scope

Hearthline is a **personal** tool for your **own** account and your **own** family, on your **own** machine. It decrypts only your local data. It is built to *reduce* deception, not enable it: the gate blocks the exact categories a scam would target, and a voice call opens by saying it's an AI assistant. **Don't** point it at anyone who hasn't agreed, don't use it to impersonate someone to a third party, and keep a human in the loop. You are responsible for how you use it, and for your platform's terms.

## 🙏 Built on

Local WeChat decryption uses [wechatCLI](https://github.com/xiaoyumuxi/wechatCLI) (Apache-2.0). Opus decoding uses [libopus](https://opus-codec.org/). The Opus/SILK container parser, the gate, grounded drafting, paper trimming and shadow mode are Hearthline's.

## 📜 License

MIT — see [LICENSE](LICENSE).
