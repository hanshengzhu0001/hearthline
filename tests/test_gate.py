import pytest
from wechat_ai.gate import Tier, decide

DAD = "wxid_dad"


def run(incoming="今天忙什么", draft="今天在做实验", tier=1, to=DAD, **kw):
    return decide(recipient=to, incoming=incoming, draft=draft, model_tier=tier,
                  allowlist=frozenset({DAD}), **kw)


@pytest.mark.parametrize("tier", [1, 2])
def test_ordinary_messages_send(tier):
    assert run(tier=tier).auto_send
    assert run(tier=tier).tier == tier


@pytest.mark.parametrize("text,reason", [
    ("爸爸给你转账了", "money"), ("要用500元", "money"), ("妈妈明天去医院", "health"),
    ("有急事", "safety"), ("签证办好了吗", "legal"), ("什么时候回国", "commitment"),
    ("验证码发我", "secret"),
])
def test_rules_override_the_model(text, reason):
    assert reason in run(incoming=text).reasons
    assert reason in run(draft=text).reasons
    assert not run(incoming=text).auto_send


@pytest.mark.parametrize("kw", [
    {"to": "wxid_other"}, {"paused": True}, {"draft": " "}, {"tier": None},
    {"tier": 0}, {"tier": "low"}, {"tier": Tier.APPROVAL},
])
def test_doubt_means_approval(kw):
    d = run(**kw)
    assert not d.auto_send and d.reasons


@pytest.mark.parametrize("text", ["这篇论文训练了三万步", "考试考完了", "给你发一篇 JEPA 论文"])
def test_everyday_text_is_not_flagged(text):
    assert run(incoming=text).auto_send
