import pytest
from wechat_ai.brain import plain
from wechat_ai.shadow import article, pending, resolve


class DB:
    def __init__(self, rows): self.rows = rows
    def search_contact(self, _): return self.rows


def test_resolve_needs_exactly_one_exact_match():
    a, b = {"username": "a", "remark": "妈"}, {"username": "b", "nick_name": "妈2"}
    assert resolve(DB([a, b]), "妈") == "a"
    for rows in ([], [b], [a, {"username": "c", "nick_name": "妈"}]):
        with pytest.raises(SystemExit):
            resolve(DB(rows), "妈")


def test_pending_stops_at_my_last_message():
    rows = [{"sender_username": s, "n": n} for s, n in (("mom", 4), ("mom", 3), ("me", 2), ("mom", 1))]
    assert [m["n"] for m in pending(rows, "me")] == [3, 4]


def test_only_wechat_articles_are_fetched():
    assert article("http://127.0.0.1/x") == "" and article("https://mp.weixin.qq.com.evil.com/x") == ""


def test_plain_links():
    s = plain("**结论**。([arxiv.org](https://arxiv.org/abs/1?utm_source=openai)) 再见 ([a](https://arxiv.org/abs/1))")
    assert "[" not in s and "*" not in s and s.count("https://arxiv.org/abs/1") == 1 and "utm" not in s


def test_style_presets_exist():
    from wechat_ai.brain import STYLE
    assert {"persuasive", "reassuring"} <= set(STYLE)
