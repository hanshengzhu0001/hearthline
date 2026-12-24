from html import unescape

import pytest
from wechat_ai.card import Card, Result, Score, Step, Term, numbers_found, page, text_of


def result(*vals):
    return Result(metric="mIoU", meaning="m", higher_is_better=True, unit="%", source="表 1", takeaway="t",
                  scores=[Score(name=f"n{i}", name_zh="中", value=v, is_this_paper=i == 0) for i, v in enumerate(vals)])


def make(latex=r"\mathcal{L} = D(M) + \lambda D(C)", title="<script>x</script>"):
    return Card(title_zh=title, title="T", one_line="o", problem="p", analogy="a", limits=["l"], remember="r", result=result("46.69", "33.04"),
                steps=[Step(name="s", plain="p", latex=latex, source="公式 (1)", reading="r", terms=[Term(latex=r"\lambda", meaning="系数")])])


def test_numbers_must_be_in_the_paper():
    text = "ours 46.69 33.04 1,234 146.70"
    assert numbers_found(result("46.69", "33.04"), text) and numbers_found(result("1234", "33.04"), text)
    for bad in (("46.7", "33.04"), ("46.70", "33.04"), ("46", "33.04"), ("46.69",), ("n/a", "33.04")):
        assert not numbers_found(result(*bad), text)


def test_page_has_real_math_and_escapes_text():
    h = page(make(), "2501.00001")
    assert h.count("<math") == 2 and "<script>x" not in h and "λ" in unescape(h)


def test_unknown_command_is_refused():
    with pytest.raises(Exception): page(make(latex=r"\foo{x}"), "2501.00001")


def test_gate_sees_every_word():
    t = text_of(make())
    assert all(x in t for x in ("mIoU", "46.69", "系数", "公式 (1)"))
