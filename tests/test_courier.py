import pytest
from wechat_ai.courier import Courier
from wechat_ai.gate import Tier

ME = "filehelper"
ALLOW = frozenset({ME})


class FakeSender:
    def __init__(self): self.calls = []
    def send_text(self, to, text): self.calls.append(("text", to, text)); return {"sent": True, "verified": True}
    def send_image(self, to, path): self.calls.append(("image", to, path)); return {"verified": True}
    def send_file(self, to, path): self.calls.append(("file", to, path)); return {"sent": True}


def courier(**kw): return Courier(FakeSender(), ALLOW, **kw)


def test_tier1_2_send():
    c = courier()
    r = c.deliver(recipient=ME, incoming="在吗", draft="在的", model_tier=1)
    assert r.sent and r.tier == 1 and r.verified is True
    assert c._sender.calls == [("text", ME, "在的")]


def test_tier3_never_sends():
    c = courier()
    r = c.deliver(recipient=ME, incoming="帮我转账500", draft="好", model_tier=1)
    assert not r.sent and r.tier == 3 and "money" in r.reasons
    assert c._sender.calls == []


def test_unknown_recipient_blocked():
    r = courier().deliver(recipient="wxid_stranger", incoming="hi", draft="hi", model_tier=1)
    assert not r.sent and "recipient_not_allowlisted" in r.reasons


def test_paused_blocks_all():
    r = courier(paused=True).deliver(recipient=ME, incoming="在吗", draft="在", model_tier=1)
    assert not r.sent and "paused" in r.reasons


def test_dry_run_decides_but_does_not_send():
    c = courier()
    r = c.deliver(recipient=ME, incoming="在吗", draft="在", model_tier=2, dry_run=True)
    assert r.dry_run and not r.sent and c._sender.calls == []


def test_paper_attached_only_on_send():
    c = courier()
    r = c.deliver(recipient=ME, incoming="发我论文", draft="给你", model_tier=2,
                  paper={"path": "/tmp/p.pdf", "pages": [1, 2]})
    assert r.sent and ("file", ME, "/tmp/p.pdf") in c._sender.calls
    c2 = courier()
    r2 = c2.deliver(recipient=ME, incoming="发我论文", draft="给你", model_tier=2,
                    paper={"error": "ValueError"})
    assert not any(k == "file" for k, *_ in c2._sender.calls)  # failed fetch → tier3 via shadow, no file here


def test_words_in_a_picture_pass_the_gate():
    c = courier()
    send = lambda t: c.deliver(recipient=ME, incoming="在吗", draft="在", model_tier=1, card={"path": "a.png", "text": t})
    assert send("损失函数").card == "sent" and c._sender.calls[-1][0] == "image"
    assert send("请转账").card.startswith("held") and c._sender.calls[-1][0] == "text"
