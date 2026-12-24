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


@dataclass
class Sent:
    tier: int
    reasons: tuple[str, ...]
    sent: bool = False
    verified: bool | None = None
    attachments: list[Any] = field(default_factory=list)
    dry_run: bool = False
    card: str = ""


class Courier:
    def __init__(self, sender, allowlist: frozenset[str], *, paused: bool = False):
        self._sender = sender                 # a wechatcli.WeChatSender (or test double)
        self.allowlist = allowlist
        self.paused = paused

    def deliver(self, *, recipient: str, incoming: str, draft: str, model_tier: Any,
                paper: dict | None = None, card: dict | None = None, dry_run: bool = False,
                owner_approved: bool = False) -> Sent:
        """`owner_approved`: the owner has read this exact draft and said yes."""
        d = decide(recipient=recipient, incoming=incoming, draft=draft,
                   model_tier=model_tier, allowlist=self.allowlist, paused=self.paused)
        out = Sent(int(d.tier), d.reasons)
        if not d.may_send(owner_approved):
            return out                        # L3 → caller notifies the owner; nothing sent
        if dry_run:
            out.dry_run = True
            return out
        r = self._sender.send_text(recipient, draft)
        out.sent = bool(r.get("sent"))
        out.verified = r.get("verified")
        if out.sent and paper and paper.get("path") and "error" not in paper:
            out.attachments.append(self._sender.send_file(recipient, paper["path"]))
        if out.sent and card:
            out.card = self._card(recipient, card, owner_approved)
        return out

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
