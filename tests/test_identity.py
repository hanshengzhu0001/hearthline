from wechat_ai.identity import matches, score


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
