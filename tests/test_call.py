import numpy as np
import pytest

from wechat_ai import call as C
from wechat_ai.gate import decide

LOUD = (np.sin(np.arange(C.BLOCK) / 4) * 8000).astype(np.int16).tobytes()
QUIET = bytes(C.BLOCK * 2)
NAMES = {"dad": "某人", "mom": "另一位"}


def test_fixed_sentences_pass_the_gate_and_opening_discloses():
    for t in (C.OPENING, C.JOINED, C.HANDOVER, C.CARE, *C.WAITS, C.REPEAT, C.THERE, C.BYE):
        assert decide(recipient="a", incoming="", draft=t, model_tier=1, allowlist=frozenset({"a"})).auto_send
    assert "AI assistant" in C.OPENING and "记下来" in C.OPENING


def test_only_a_voice_call_from_one_listed_name():
    ok = ["某人", "invites you to a voice call"]
    assert C.ringing(ok, NAMES) == "dad" and C.ringing(["某人", "邀请你语音通话"], NAMES) == "dad"
    for lines in (["某人二", ok[1]], ["某人", "invites you to a video call"], ["某人"], ["某人", "另一位", ok[1]],
                  ["陌生人", ok[1]], ["某人", "Group voice call"]):
        assert C.ringing(lines, NAMES) is None


def test_buttons_by_colour():
    im = np.full((400, 600, 3), 40, np.uint8)
    im[300:350, 400:450], im[300:350, 100:150] = (7, 193, 96), (250, 81, 81)
    assert C.button(im, "green") == (424, 324) and C.button(im, "red") == (124, 324)
    assert C.button(np.full((400, 600, 3), 40, np.uint8), "green") is None


def test_ear_waits_for_the_end_and_ignores_clicks():
    ear = C.Ear()
    assert all(ear.feed(b) is None for b in [QUIET] * 50 + [LOUD] * 3 + [QUIET] * 50)
    got = [u for b in [LOUD] * 50 + [QUIET] * 10 + [LOUD] * 50 + [QUIET] * 50 if (u := ear.feed(b))]
    assert len(got) == 1 and len(got[0]) > 100 * len(LOUD)


class Mind:
    def __init__(self, *lines): self.lines, self.spoken = list(lines), []
    def hear(self, pcm): return self.lines[0][0]
    def think(self, said): return C.Line(**dict(zip(("text", "tier", "end"), self.lines.pop(0)[1:])))
    def voice(self, text): self.spoken.append(text); return [QUIET]


class Sound:
    def __init__(self, n): self.blocks, self.out = ([LOUD] * 30 + [QUIET] * 50) * n, 0
    def read(self, timeout): return self.blocks.pop(0) if timeout and self.blocks else None
    def write(self, b): self.out += 1


@pytest.fixture(autouse=True)
def off(tmp_path, monkeypatch): monkeypatch.setattr(C, "PAUSED", tmp_path / "PAUSED")


def run(*lines):
    m, notes = Mind(*lines), []
    C.Call(m, Sound(len(lines)), "a", notify=notes.append).run(C.OPENING)
    return m.spoken, notes


def test_discloses_first_then_answers_then_ends():
    spoken, notes = run(("在忙吗", "他在写实验报告。", 2, False), ("那先这样", "好的，再见。", 1, True))
    assert spoken == [C.OPENING, "他在写实验报告。", "好的，再见。"] and notes == []


@pytest.mark.parametrize("heard,text,tier", [("我给他转账吧", "好的", 1), ("他好吗", "他生病了", 1), ("他能毕业吗", "能", 3), ("在吗", "在", 9)])
def test_held_sentence_is_never_spoken(heard, text, tier):
    spoken, notes = run((heard, text, tier, True), ("好", "再见", 1, True))
    assert text not in spoken and (C.CARE if text == "他生病了" else C.HANDOVER) in spoken and len(notes) == 1


def test_paused_is_silent():
    C.PAUSED.touch(); assert run(("在吗", "在", 1, True))[0] == []


def test_talking_over_it_stops_it():
    m = Mind(("等等", "好，您说。", 1, True)); m.voice = lambda t: [QUIET] * 500
    s = Sound(0); s.read = lambda timeout: s.blocks.pop(0) if s.blocks else None
    c = C.Call(m, s, "a"); c.ear.words = []
    n = {"i": 0}
    def write(b): n["i"] += 1; s.blocks.append(LOUD)
    s.write = write
    c.say("一段很长的话"); assert n["i"] < 60 and c.log[-1]["cut"]


def test_own_voice_streams_retries_and_reports_failure():
    from types import SimpleNamespace as NS
    v = C.OwnVoice.__new__(C.OwnVoice); v.sample, v.words, v.thread = "a", "b", C.ThreadPoolExecutor(1)
    tries = []
    def generate(**kw):
        tries.append(1)
        return iter([NS(audio=np.zeros(C.BLOCK * 3))] * 3 if len(tries) == 2 else [])
    v.model = NS(generate=generate)
    assert len(list(v.voice("好"))) == 9 and len(tries) == 2
    v.model = NS(generate=lambda **kw: iter([]))
    with pytest.raises(RuntimeError): list(v.voice("好"))


def test_fixed_sentences_are_listened_to(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    monkeypatch.setattr(C.config, "STATE", tmp_path)
    heard, texts = [], []
    sp = NS(voice=lambda t: texts.append(t) or [QUIET])
    def hear(pcm): heard.append(1); return "这个这个" if len(heard) == 1 else texts[-1]
    assert len(C.fixed("爸爸", lambda: sp, hear)) == 7 + len(C.WAITS) and len(heard) == 8 + len(C.WAITS)
    C.fixed("爸爸", None, None)  # kept


def test_fillers_do_not_repeat():
    c = C.Call(None, None, "a"); got = [c.filler() for _ in range(50)]
    assert set(got) == set(C.WAITS) and all(a != b for a, b in zip(got, got[1:]))


def test_briefing_reaches_the_call_and_is_optional():
    from types import SimpleNamespace as NS
    k = NS(recent=lambda h: [])
    assert "明天去打球" in C.Mind(None, k, "爸爸", "persuasive", "", None, "明天去打球").rules
    m = C.Mind(None, k, "爸爸", "persuasive", "", None)
    assert "（无）" in m.rules and "{" not in m.rules.replace("{}", "")


def test_phone_answers_only_a_readable_window(monkeypatch, tmp_path):
    p = C.Phone(None, NAMES); im = np.full((400, 600, 3), 40, np.uint8)
    im[300:350, 400:450], im[300:350, 100:150] = (7, 193, 96), (250, 81, 81)
    p.windows = lambda: {7: (300, 200)}
    p.look = lambda *a: (["某人", "invites you to a voice call"], im, 2.0)
    assert p.incoming() == "dad" and p.id == 7
    p.id = None; p.look = lambda *a: (["陌生人", "invites you to a voice call"], im, 2.0)
    assert p.incoming() is None and p.id is None and p.odd == {7}


class Glass:
    """Windows of a small WeChat: id -> (lines, green, red, on this desktop)."""
    def __init__(self, wins, on_click=None): self.wins, self.on_click, self.clicks, self.fronts = wins, on_click, 0, []
    def sleep(self, s): pass
    def front(self, app): self.fronts.append(app); self.wins = {k: (*v[:3], True) for k, v in self.wins.items()}
    def _run(self, what, *a):
        if what == "windows": return "\n".join(f"{k} 300 200" for k, v in self.wins.items() if a or v[3])
        self.clicks += 1; self.on_click(self)


def phone(glass):
    p = C.Phone(glass, NAMES)
    def look(wid, size):
        lines, green, red, _ = glass.wins[wid]; im = np.full((400, 600, 3), 40, np.uint8)
        if green: im[300:350, 400:450] = (7, 193, 96)
        if red: im[300:350, 100:150] = (250, 81, 81)
        return lines, im, 2.0
    p.look = look
    return p


RING = (["某人", "invites you to a voice call"], True, True, True)


def test_accept_follows_the_call_into_its_new_window():
    g = Glass({7: RING}, lambda g: setattr(g, "wins", {9: (["某人", "00:01"], False, True, True)})); p = phone(g)
    assert p.accept("dad") and p.id == 9 and g.clicks == 1


def test_accept_presses_again_but_never_for_someone_else():
    def second(g):
        if g.clicks == 2: g.wins = {7: (["某人"], False, True, True)}
    g = Glass({7: RING}, second); assert phone(g).accept("dad") and g.clicks == 2
    g = Glass({7: RING}, lambda g: None); assert not phone(g).accept("mom") and g.clicks == 0


def test_one_unreadable_frame_does_not_end_the_ringing():
    p = phone(Glass({7: RING})); look, n = p.look, []
    p.look = lambda *a: (_ for _ in ()).throw(RuntimeError()) if not n and not n.append(1) else look(*a)
    assert p.still("dad")


def test_call_on_another_desktop_brings_wechat_here_once():
    g = Glass({7: (*RING[:3], False)}); p = phone(g)
    assert p.incoming() is None; p.uncover(); assert g.fronts == [C.WECHAT] and p.incoming() == "dad"
    g.wins = {7: (*RING[:3], False)}; p.uncover(); assert len(g.fronts) == 1
    g = Glass({7: (["陌生人", RING[0][1]], True, True, False)}); phone(g).uncover(); assert g.fronts == []


def test_title_bar_buttons_do_not_hide_a_connected_call():
    im = np.full((1280, 720, 3), 40, np.uint8)
    im[27:51, 113:137], im[1080:1150, 325:395] = (40, 200, 64), (250, 81, 81)
    assert C.button(im, "green") is None and C.button(im, "red") == (359, 1114)
    assert C.talking(["00:17", "Hang Up"]) and not C.talking(["某人", "Hang Up"]) and not C.talking(["00:17"])


def test_headphones_gone_after_the_call_falls_back_to_the_mac(tmp_path, monkeypatch):
    f, used = tmp_path / "r.json", []
    f.write_text('["ear:input", "ear:output"]'); monkeypatch.setattr(C, "RESTORE", f)
    class S:
        def _run(self, _, *pair):
            if pair[0].startswith("ear"): raise RuntimeError
            used.append(pair)
    C.restore(S()); assert used == [tuple(C.BUILT_IN)] and not f.exists()


def test_reports_when_wechat_uses_another_microphone():
    class S:
        def __init__(self, out): self.out = out
        def _run(self, _): return self.out
    good = f"mic\t{C.UIDS[0]}\nspeaker\t{C.UIDS[1]}\n"
    assert C.wrong_sound(S(good)) == ""
    assert "mic" in C.wrong_sound(S(good.replace(C.UIDS[0], "BuiltIn"))) and "closed" in C.wrong_sound(S(""))


def test_phone_microphone_is_replaced_during_a_call():
    class S:
        now = ["iphone", C.UIDS[1]]
        def _run(self, _, *new): self.now = list(new) or self.now; return "\t".join(self.now)
    s = S(); assert C.keep(s) and s.now == list(C.UIDS) and not C.keep(s)


def test_joins_only_a_call_to_the_named_person():
    see = lambda *lines, green=False: phone(Glass({7: (list(lines), green, True, True)})).dialled("dad")
    assert see("某人", "Waiting", "Hang Up") == "waiting" and see("00:03", "某人", "Hang Up") == "talking"
    assert see("00:03", "陌生人", "Hang Up") is None and see("00:03", "某人") is None and see("某人", "Hang Up", green=True) is None
    assert "AI assistant" in C.JOINED
