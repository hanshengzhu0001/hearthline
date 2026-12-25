from datetime import date

from wechat_ai.card import Card, Step
from wechat_ai.digest import Day, Item, html, links


def test_links_come_from_the_id_and_the_paper():
    assert links("2601.00001", "Code: https://github.com/a/b. and github.com/a/b") == [
        ("论文主页", "https://arxiv.org/abs/2601.00001"), ("论文 PDF", "https://arxiv.org/pdf/2601.00001"), ("文中代码", "https://github.com/a/b")]


def test_page_has_table_and_links_and_escapes():
    card = Card(title_zh="题", title="T", one_line="一", problem="难", analogy="比", limits=[], remember="记", result=None,
                steps=[Step(name="步", plain="说", latex="x", source="公式 (1)", reading="x", terms=[])])
    out = html(date(2026, 1, 2), Day(items=[Item(what="<b>", meaning="好", status="计划")], paper_question="你看呢？"), card, "2601.00001", [("论文主页", "https://arxiv.org/abs/2601.00001")])
    assert "1月2日学业小结" in out and "&lt;b&gt;" in out and 'class="plan"' in out and 'href="https://arxiv.org/abs/2601.00001"' in out and "你看呢？" in out
