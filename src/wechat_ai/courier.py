"""The only module that may send a WeChat message.

Every send passes gate.decide first: tier 3 (and anything the gate doubts) is
never sent here — it is handed back for the owner to approve. Forwards to other
people are tier 3 by construction, so they never auto-send.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .gate import decide
from .screen import NotSafe


INTRO = "我是 Hans 的 AI 助手，替他回您一句。"  # a cloned voice must never pass for a recording


@dataclass
class Sent:
    tier: int
    reasons: tuple[str, ...]
    sent: bool = False
    verified: bool | None = None
    attachments: list[Any] = field(default_factory=list)
    dry_run: bool = False
    card: str = ""
    doc: str = ""


class Courier:
    def __init__(self, sender, allowlist: frozenset[str], *, paused: bool = False):
        self._sender = sender                 # a wechatcli.WeChatSender (or test double)
        self.allowlist = allowlist
        self.paused = paused

    def deliver(self, *, recipient: str, incoming: str, draft: str, model_tier: Any,
                paper: dict | None = None, card: dict | None = None, doc: dict | None = None, voice=None, dry_run: bool = False,
                owner_approved: bool = False) -> Sent:
        """`owner_approved`: the owner has read this exact draft and said yes. `voice` turns text into sound; the
        message then goes as a voice message or not at all: text is not a substitute for someone who asked for none."""
        d = decide(recipient=recipient, incoming=incoming, draft=draft,
                   model_tier=model_tier, allowlist=self.allowlist, paused=self.paused)
        out = Sent(int(d.tier), d.reasons)
        if not d.may_send(owner_approved):
            return out                        # L3 → caller notifies the owner; nothing sent
        if dry_run:
            out.dry_run = True
            return out
        if voice:
            r = self._sender.send_voice(recipient, voice(INTRO + draft))
            out.sent, out.verified = bool(r.get("sent")), r.get("verified")
            return out
        if doc and self._doc(recipient, doc, owner_approved, out):
            try:  # the document is there: a failure now must not send it twice
                r = self._sender.send_text(recipient, doc["note"])
            except Exception as e:
                out.sent, out.verified, out.doc = True, True, f"sent, note failed: {type(e).__name__}"
                return out
            out.sent, out.verified = bool(r.get("sent")), r.get("verified")
            return out
        r = self._sender.send_text(recipient, draft)
        out.sent = bool(r.get("sent"))
        out.verified = r.get("verified")
        if out.sent and paper and paper.get("path") and "error" not in paper:
            out.attachments.append(self._sender.send_file(recipient, paper["path"]))
        if out.sent and card:
            out.card = self._card(recipient, card, owner_approved)
        return out

    def _doc(self, recipient: str, doc: dict, owner_approved: bool, out: Sent) -> bool:
        """Send the document if its words and its note pass the gate. False: send the draft as text instead."""
        d = decide(recipient=recipient, incoming="", draft=doc.get("note", "") and doc["note"] + "\n" + doc.get("text", ""),
                   model_tier=2, allowlist=self.allowlist, paused=self.paused)
        if not d.may_send(owner_approved):
            out.doc = "held: " + ", ".join(d.reasons)
            return False
        try:
            r = self._sender.send_file(recipient, doc["path"])
        except Exception as e:
            out.doc = f"failed: {e if isinstance(e, NotSafe) else type(e).__name__}"
            return False
        out.doc = "sent" if r.get("verified") else "not confirmed"
        return bool(r.get("verified"))

    def _card(self, recipient: str, card: dict, owner_approved: bool) -> str:
        """The words in a picture pass the gate too. The text already sent stands without it."""
        d = decide(recipient=recipient, incoming="", draft=card.get("text", ""), model_tier=2,
                   allowlist=self.allowlist, paused=self.paused)
        if not d.may_send(owner_approved):
            return "held: " + ", ".join(d.reasons)
        try:
            r = self._sender.send_image(recipient, card["path"])
        except Exception as e:
            return f"failed: {e if isinstance(e, NotSafe) else type(e).__name__}"
        return "sent" if r.get("verified") else "not confirmed"
