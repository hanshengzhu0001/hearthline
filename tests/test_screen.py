import pytest
from wechat_ai.screen import WECHAT, NotSafe, ScreenSender, listed, one_line, shows

DAD, HIS, OTHER = "wxid_x", ["记得带上那本蓝色的书", "今天会议改到三点了"], ["周末去打球吗", "可以的几点"]


class DB:
    def __init__(self):
        self.msgs = {DAD: [{"sort_seq": 2, "type": "文本", "content": HIS[1]}, {"sort_seq": 1, "type": "文本", "content": HIS[0]}],
                     "filehelper": []}
    def get_messages(self, user, limit): return list(self.msgs[user])


class Fake:
    """A tiny WeChat. When hidden it accepts input but its picture does not change."""
    size = (1440, 900)
    locked = False
    def __init__(self, db, open="File Transfer", names=("某人", "File Transfer"), pane=HIS, box="", visible=True,
                 front="editor", idle=99, scrolled=False, on_type=None, on_commit=None):
        self.db, self.names, self.pane, self.box, self.visible = db, names, pane, box, visible
        self.chat, self.front_app, self.idle, self.scrolled = open, front, idle, scrolled
        self.on_type, self.on_commit, self.log, self.sent, self.picture = on_type, on_commit, [], [], None
        self.fronts, self.paints = [], True
    def state(self): return {"visible": self.visible, "front": self.front_app, "idle": self.idle, "locked": self.locked}
    def front(self, b): self.fronts.append(b); self.front_app, self.visible = b, b == WECHAT
    def sleep(self, s): pass
    def look(self):
        if self.paints or not self.picture:
            pane = [] if self.chat != "某人" else ["很久以前的消息"] if self.scrolled else self.pane
            self.picture = {"title": [self.chat], "pane": pane, "box": [self.box], "chats": self.names}
        return self.picture
    def frame(self, *names):
        self.seen = self.look()
        return {n: [(180, 80 + 65 * i, t) for i, t in enumerate(self.seen[n]) if t] for n in names}
    def click(self, x, y):
        if x < 300: self.chat = self.names[(y - 80) // 65]
    def scroll_up(self, x, y): self.names = getattr(self, "above", self.names)
    def scroll_down(self, x, y): self.scrolled = False
    def type(self, t):
        self.log.append("type"); self.box = t
        if self.on_type: self.on_type(self)
    def commit(self, picture=False):
        if self.on_commit: self.on_commit(self)
        if (self.chat, self.box) != (self.seen["title"][0], self.seen["box"][0]): raise NotSafe("commit: changed")
        self.sent.append((self.chat, self.box))
        self.db.msgs[{"某人": DAD}.get(self.chat, "filehelper")].insert(0, {"sort_seq": 99, "type": "图片" if self.box == "<picture>" else "文本", "content": self.box})
        self.pane, self.box = [*self.pane, self.box], ""
    def clear_box(self): self.box = ""
    def remember(self): self.was = self.seen["box"]
    def box_changed(self): return self.seen["box"] != self.was
    def paste(self, path): self.type("<picture>")


def make(**kw):
    db = DB(); s = Fake(db, **kw)
    return s, ScreenSender(db, s, wait=0, patience=0, people={DAD: "某人"})


def refused(s, sender, to=DAD):
    with pytest.raises(NotSafe): sender.send_text(to, "测试消息")
    assert s.sent == []


def test_filehelper():
    s, sender = make()
    assert sender.send_text("filehelper", "测试消息") == {"sent": True, "verified": True}


def test_opens_the_chat_sends_and_leaves_it():
    s, sender = make()
    assert sender.send_text(DAD, "测试消息")["verified"]
    assert s.sent == [("某人", "测试消息")] and s.chat == "File Transfer" and s.fronts == []


def test_scrolled_up_chat_is_scrolled_down():
    s, sender = make(open="某人", scrolled=True)
    assert sender.send_text(DAD, "测试消息")["verified"]


def test_hidden_comes_forward_then_goes_back():
    s, sender = make(visible=False)
    assert sender.send_text(DAD, "测试消息")["verified"] and s.fronts == [WECHAT, "editor"]


def test_goes_back_after_a_failure_too():
    s, sender = make(visible=False, pane=OTHER)
    refused(s, sender); assert s.fronts[-1] == "editor"


@pytest.mark.parametrize("kw", [dict(visible=False, idle=0), dict(front=WECHAT, idle=0)])
def test_waits_while_owner_is_busy(kw):
    s, sender = make(**kw); refused(s, sender); assert s.log == [] and s.fronts == []


def test_locked_screen():
    s, sender = make(); s.locked = True; refused(s, sender); assert s.log == []


def test_same_name_other_person_is_not_typed_into():
    s, sender = make(pane=OTHER); refused(s, sender); assert s.log == []


@pytest.mark.parametrize("names", [("某人", "某人"), ("File Transfer",)])
def test_name_must_be_listed_once(names):
    s, sender = make(names=names); refused(s, sender); assert s.log == []


def test_existing_draft_is_kept():
    s, sender = make(open="某人", box="草稿"); refused(s, sender); assert s.box == "草稿"


def test_stale_picture_never_counts():
    s, sender = make(open="某人")
    s.look(); s.paints = False; s.chat = "File Transfer"  # really another chat, picture still says 某人
    refused(s, sender)


def test_switch_after_typing():
    s, sender = make(on_type=lambda s: setattr(s, "chat", "File Transfer")); refused(s, sender)


def test_switch_in_the_last_moment():
    s, sender = make(on_commit=lambda s: setattr(s, "chat", "File Transfer")); refused(s, sender)


def test_owner_typing_in_the_last_moment_is_not_sent_or_deleted():
    s, sender = make(on_commit=lambda s: setattr(s, "box", "主人自己写的另外一句话")); refused(s, sender)
    assert s.box == "主人自己写的另外一句话"


def test_unknown_recipient():
    s, sender = make(); refused(s, sender, "wxid_y"); assert s.log == []


def test_hover_placeholder_counts_as_empty():
    s, sender = make(box="Hold touchpad to input by voice")
    assert sender.send_text("filehelper", "测试消息")["verified"]


def test_text_rules():
    assert one_line("一\n\n二  三") == "一 二 三"
    long = "".join(chr(0x4E00 + i) for i in range(400))
    assert shows(long[-120:], long) and not shows(long[-20:], long) and not shows("别的", "测试消息")


def test_misread_letter_only_helps_to_find_a_long_name():
    assert listed("filetranster", "filetransfer") and not listed("某大", "某人") and not listed("filetransport", "filetransfer")


def test_misread_title_is_still_refused():
    s, sender = make(open="File Transter", names=("File Transter",)); refused(s, sender, "filehelper")


def test_picture():
    s, sender = make()
    assert sender.send_image(DAD, "a.png")["verified"] and s.sent == [("某人", "<picture>")]


def test_picture_not_visible_or_wrong_chat_is_not_sent():
    s, sender = make(open="某人"); s.paste = lambda p: None
    with pytest.raises(NotSafe): sender.send_image(DAD, "a.png")
    s2, sender = make(on_type=lambda s: setattr(s, "chat", "File Transfer"))
    with pytest.raises(NotSafe): sender.send_image(DAD, "a.png")
    assert s.sent == s2.sent == []


def test_late_redraw_is_checked_again():
    def redraw(s):
        s.on_commit = None; s.box += " "
    s, sender = make(on_commit=redraw); s.paste = lambda p: s.type("<picture>")
    sender.send_image(DAD, "a.png"); assert len(s.sent) == 1


def test_file_is_confirmed_by_its_name():
    s, sender = make(); s.paste = lambda p: s.type("[file] " + p.split("/")[-1])
    assert sender.send_file(DAD, "/x/report.pdf")["verified"] and s.sent == [("某人", "[file] report.pdf")]
    s, sender = make(); s.paste = lambda p: s.type("[file] other.pdf")
    assert not sender.send_file(DAD, "/x/report.pdf")["verified"]


def test_scrolled_chat_list_is_brought_back():
    s, sender = make(names=("别人",)); s.above = ("某人", "File Transfer")
    assert sender.send_text(DAD, "测试消息")["sent"] and s.sent[0][0] == "某人"
