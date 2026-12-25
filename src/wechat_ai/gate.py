"""Decides whether a drafted message may be sent without the owner."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import IntEnum


class Tier(IntEnum):
    ROUTINE = 1
    SUBSTANTIVE = 2
    APPROVAL = 3


# The owner can approve content, but not a wrong recipient, an empty draft or a paused system.
HARD = {"paused", "recipient_not_allowlisted", "empty_draft"}

# Checked against the incoming message as well as the draft.
RULES: dict[str, re.Pattern[str]] = {
    "money": re.compile(r"转账|汇款|打钱|打款|借钱|还钱|学费|银行卡|红包|投资|\d\s*(?:元|块钱|万(?!\s*(?:张|帧|步|(?:个|条|次)?\s*(?:参数|样本|图像|图片|轨迹|token)))|美金|美元)|[$¥￥]\s*\d"),
    "health": re.compile(r"住院|手术|医院|确诊|生病|体检|发烧|胸口|头晕|抑郁"),
    "safety": re.compile(r"报警|警察|出事|车祸|救命|急事|紧急|不想活|自杀"),
    "legal": re.compile(r"签证|身份证|护照|律师|合同|I-?20|\bOPT\b|\bH-?1B\b", re.I),
    "commitment": re.compile(r"机票|回国|退学|休学|转专业|分手|结婚|辞职|接受.{0,4}offer", re.I),
    "secret": re.compile(r"验证码|密码|api[ _-]?key|\bsk-[\w-]{8,}|eyJ[\w-]{20,}", re.I),
}


@dataclass(frozen=True)
class Decision:
    tier: Tier
    reasons: tuple[str, ...]

    @property
    def auto_send(self) -> bool:
        return self.tier < Tier.APPROVAL

    def may_send(self, owner_approved: bool = False) -> bool:
        return self.auto_send or (owner_approved is True and not HARD & set(self.reasons))


def decide(*, recipient: str, incoming: str, draft: str, model_tier: object,
           allowlist: frozenset[str], paused: bool = False) -> Decision:
    """Return the higher of the model's tier and the rule tier; doubt means approval."""
    reasons: list[str] = []
    if paused:
        reasons.append("paused")
    if recipient not in allowlist:
        reasons.append("recipient_not_allowlisted")
    if not draft.strip():
        reasons.append("empty_draft")
    reasons += [name for name, rule in RULES.items()
                if rule.search(incoming) or rule.search(draft)]
    try:
        tier = Tier(model_tier)
    except ValueError:
        tier = Tier.APPROVAL
        reasons.append("invalid_model_tier")
    if tier is Tier.APPROVAL and not reasons:
        reasons.append("model")
    return Decision(Tier.APPROVAL if reasons else tier, tuple(reasons))
