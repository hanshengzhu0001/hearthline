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


def test_failed_check_notifies(tmp_path, monkeypatch):
    live, _, notes = make(tmp_path, monkeypatch, fail=True); live.step("dad"); assert "changed" in notes[0]


def test_hourly_limit(tmp_path, monkeypatch):
    live, s, _ = make(tmp_path, monkeypatch)
    for _ in range(9): live.step("dad")
    assert len(s.sent) == L.PER_HOUR
