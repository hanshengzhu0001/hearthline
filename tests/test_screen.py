import pytest
from wechat_ai.screen import NotSafe, ScreenSender


class DB:
    def __init__(self): self.msgs = [{"sort_seq": 1, "content": "测试消息"}]
    def get_messages(self, user, limit): return list(self.msgs)


class FakeScreen:
    def __init__(self, db, titles=("File Transfer",), box="", garble=False, focus=True):
        self.db, self.titles, self.box, self.garble, self.focus = db, list(titles), box, garble, focus
        self.typed = self.entered = False
    def activate(self): pass
    def window(self): return 0, 0, 1440, 900
    def click(self, x, y): assert x > 300 and 758 < y < 845
    def read(self, x, y, w, h):
        if y < 60:
            return self.titles.pop(0) if len(self.titles) > 1 else self.titles[0]
        return self.box
    def paste(self, text): self.typed, self.box = True, "别的" if self.garble else text; return True
    def enter(self):
        if self.focus:
            self.entered = True
            self.db.msgs.append({"sort_seq": 99, "content": self.box})
        return self.focus


def make(**kw):
    db = DB(); s = FakeScreen(db, **kw)
    return s, ScreenSender(db, s, wait=0)


def test_sends_and_verifies():
    s, sender = make()
    assert sender.send_text("filehelper", "测试消息") == {"sent": True, "verified": True}
    assert s.entered


def test_wrong_chat_is_never_typed_into():
    s, sender = make(titles=("别人",))
    with pytest.raises(NotSafe): sender.send_text("filehelper", "测试消息")
    assert not s.typed and not s.entered


@pytest.mark.parametrize("kw", [dict(titles=("File Transfer", "别人")), dict(box="草稿"),
                                dict(garble=True), dict(focus=False)])
def test_any_failed_check_stops_enter(kw):
    s, sender = make(**kw)
    with pytest.raises(NotSafe): sender.send_text("filehelper", "测试消息")
    assert not s.entered


def test_other_recipients_unsupported():
    s, sender = make()
    with pytest.raises(NotSafe): sender.send_text("wxid_someone", "测试消息")
    assert not s.typed


def test_hover_placeholder_counts_as_empty():
    s, sender = make(box="Hold mouse to input by voice")
    assert sender.send_text("filehelper", "测试消息")["verified"]


class PersonScreen(FakeScreen):
    """One pane per check: the chat may change after the text is pasted."""
    panes: list
    def read(self, x, y, w, h):
        if y == 52:
            return self.panes.pop(0) if len(self.panes) > 1 else self.panes[0]
        return super().read(x, y, w, h)


RIGHT, OTHER = "记得带上那本蓝色的书\n今天会议改到三点了", "周末去打球吗\n可以的几点"


def person(*panes):
    db = DB()
    db.msgs = [{"sort_seq": 2, "type": "文本", "content": "今天会议改到三点了"},
               {"sort_seq": 1, "type": "文本", "content": "记得带上那本蓝色的书"}]
    s = PersonScreen(db, titles=("某人",)); s.panes = list(panes)
    return s, ScreenSender(db, s, wait=0, people={"wxid_x": "某人"})


def test_person_needs_matching_messages():
    s, sender = person(RIGHT)
    assert sender.send_text("wxid_x", "测试消息")["verified"]


def test_same_title_other_conversation_is_not_typed_into():
    s, sender = person(OTHER)
    with pytest.raises(NotSafe): sender.send_text("wxid_x", "测试消息")
    assert not s.typed


def test_chat_switch_after_paste_stops_enter():
    s, sender = person(RIGHT, OTHER)
    with pytest.raises(NotSafe): sender.send_text("wxid_x", "测试消息")
    assert s.typed and not s.entered
