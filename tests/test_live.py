from types import SimpleNamespace

import pytest
from wechat_ai import live as L
from wechat_ai.courier import Courier
from wechat_ai.screen import NotSafe


class Sender:
    def __init__(self, fail=False): self.sent, self.fail = [], fail
    def send_text(self, to, text):
        if self.fail: raise NotSafe("changed")
        self.sent.append((to, text)); return {"sent": True, "verified": True}


def make(tmp_path, monkeypatch, newest=5, fail=False, **rec):
    monkeypatch.setattr(L, "PAUSED", tmp_path / "PAUSED")
    base = {"needs_reply": True, "reply": "好的", "tier": 1, "forward": None, "paper": None, "incoming": "在吗", "seq": 5}
    shadow = SimpleNamespace(ids={"dad": "wxid_x"}, run_once=lambda role: base | rec,
                             db=SimpleNamespace(get_messages=lambda u, limit: [{"sort_seq": newest}]))
    notes, sender = [], Sender(fail)
    return L.Live(shadow, Courier(sender, frozenset({"wxid_x"})), notes.append), sender, notes


def test_low_risk_is_sent(tmp_path, monkeypatch):
    live, s, notes = make(tmp_path, monkeypatch)
    assert live.step("dad") == "sent" and s.sent == [("wxid_x", "好的")] and notes == []


@pytest.mark.parametrize("rec", [dict(tier=3), dict(forward={"to": "a"}), dict(paper={"path": "a"}),
                                 dict(incoming="帮我转账500")])
def test_owner_is_asked(rec, tmp_path, monkeypatch):
    live, s, notes = make(tmp_path, monkeypatch, **rec)
    live.step("dad"); assert s.sent == [] and len(notes) == 1


def test_stale_draft_is_dropped(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch, newest=6); live.step("dad"); assert s.sent == []


def test_paused(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch); L.PAUSED.touch(); live.step("dad"); assert s.sent == []


def test_failed_check_can_be_retried(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch, fail=True)
    with pytest.raises(L.Retry): live.step("dad")
    assert s.sent == []


REC = {"reply": "好的", "tier": 3, "incoming": "什么时候毕业", "seq": 5}


def test_owner_approval_sends_the_exact_draft(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch)
    assert live.approve("dad", REC) == "sent" and s.sent == [("wxid_x", "好的")]


def test_approval_does_not_cover_new_messages_or_pause(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch, newest=6); live.approve("dad", REC); assert s.sent == []
    live, s, _ = make(tmp_path, monkeypatch); L.PAUSED.touch(); live.approve("dad", REC); assert s.sent == []


def test_watch_gives_up_after_three_tries(tmp_path, monkeypatch):
    live, _, notes = make(tmp_path, monkeypatch, fail=True)
    live.shadow.db.get_messages = lambda u, limit: [{"sort_seq": 5, "create_time": 0}]
    live.courier._sender.screen = SimpleNamespace(state=lambda: {"locked": False})
    monkeypatch.setattr(L.config, "STATE", tmp_path); monkeypatch.setattr(L, "DRAFTS", tmp_path / "none")
    calls = []
    def sleep(s):
        calls.append(s)
        if len(calls) == 6: raise KeyboardInterrupt
    monkeypatch.setattr(L.time, "sleep", sleep)
    drafts = []; run = live.shadow.run_once
    live.shadow.run_once = lambda r: drafts.append(r) or run(r)
    with pytest.raises(KeyboardInterrupt): L.watch(live, once=False)
    assert len(drafts) == 3 and notes == ["dad: could not reply, needs you"]


def test_hourly_limit(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch)
    for _ in range(9): live.step("dad")
    assert len(s.sent) == L.PER_HOUR
