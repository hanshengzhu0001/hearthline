import time
from wechat_ai.identity import _label, matches, score


def text(s): return {"type": "文本", "content": s}
def voice(ms): return {"type": "语音", "content": f'<msg><voicemsg voicelength="{ms}"/></msg>'}


DB = [text("今天的会议改到下午三点了"), {"type": "系统消息", "content": "x"}, voice(6100), text("记得带上那本蓝色封面的书")]
SCREEN = ["09:20", "记得带上那本蓝色封面的书", '•)) 6"', "10:09", "今天的会议改到下午三点了"]


def test_same_chat(): assert matches(DB, SCREEN)
def test_small_ocr_error(): assert matches(DB, [*SCREEN[:-1], "今天的会议改到下午二点了"])
def test_wrapped_text(): assert matches(DB, [*SCREEN[:-1], "今天的会议改", "到下午三点了"])
def test_other_chat(): assert score(DB, ["周末去打球吗", "可以的，几点", '8"']) == 0
def test_newest_not_visible(): assert not matches(DB, SCREEN[:-1])
def test_wrong_order(): assert not matches(DB, SCREEN[::-1])
def test_one_shared_message_is_not_enough(): assert not matches(DB, ["别的内容", SCREEN[-1]])
def test_voice_lengths_alone_are_not_enough():
    assert not matches([voice(n * 1000) for n in (6, 7, 5, 16, 8)], ['8"', '16"', '5"', '7"', '6"'])
def test_empty(): assert not matches([], SCREEN) and not matches(DB, [])


def at(clock, m):
    return m | {"create_time": time.mktime(time.strptime("2026-12-24 " + clock, "%Y-%m-%d %H:%M"))}


VOICES = [at("09:21", voice(6000)), at("09:20", voice(7000)), at("08:54", {"type": "图片", "content": "x"}), at("08:54", voice(8000))]


def test_voices_and_pictures_with_time_labels():
    assert matches(VOICES, ["08:54", '8"', "Yesterday 09:20", '7"', '6"'])
    assert matches(VOICES, ["08:54", "09:20", '7"', '6"'])  # only a picture under 08:54


def test_wrong_time_labels_do_not_help():
    assert not matches(VOICES, ["08:55", '8"', "09:25", '7"', '6"'])


def test_call_length_is_not_a_time():
    assert _label("Duration: 28:56") is None and _label("通话时长 08:54") is None and _label("昨天 8:54") == "08:54"
