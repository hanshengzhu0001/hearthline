"""The only module that may send a WeChat message.

Every send passes gate.decide first: tier 3 (and anything the gate doubts) is
never sent here — it is handed back for the owner to approve. Forwards to other
people are tier 3 by construction, so they never auto-send.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .gate import decide


@dataclass
class Sent:
    tier: int
    reasons: tuple[str, ...]
    sent: bool = False
    verified: bool | None = None
    attachments: list[Any] = field(default_factory=list)
    dry_run: bool = False


class Courier:
    def __init__(self, sender, allowlist: frozenset[str], *, paused: bool = False):
        self._sender = sender                 # a wechatcli.WeChatSender (or test double)
        self.allowlist = allowlist
        self.paused = paused

    def deliver(self, *, recipient: str, incoming: str, draft: str, model_tier: Any,
                paper: dict | None = None, dry_run: bool = False,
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
        return out
