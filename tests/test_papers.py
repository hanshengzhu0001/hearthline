from types import SimpleNamespace as NS

import pytest
from pypdf import PdfReader, PdfWriter
from wechat_ai.papers import MAX_PAGES, Picked, clean_pages, fetch, prepare


def make(folder, n):
    w = PdfWriter()
    for i in range(n):
        w.add_blank_page(width=100 + i, height=100)
    with (folder / "2501.00001.pdf").open("wb") as f:
        w.write(f)


def client(pages):
    return NS(responses=NS(parse=lambda **_: NS(output_parsed=Picked(pages=pages))))


def test_only_arxiv_ids(tmp_path):
    for bad in ("http://127.0.0.1/a", "../../etc/passwd", "2501.00001/../x", ""):
        with pytest.raises(ValueError):
            fetch(bad, tmp_path)


def test_clean_pages():
    assert clean_pages([9, 3, 3, 0, 99, -1], 10) == [1, 3, 9]
    assert len(clean_pages(list(range(2, 40)), 50)) == MAX_PAGES


def test_short_paper_is_sent_whole(tmp_path):
    make(tmp_path, 5)
    r = prepare(None, "2501.00001", tmp_path)
    assert r["total"] == 5 and r["path"].endswith("2501.00001.pdf")


def test_long_paper_is_cut_to_the_chosen_pages(tmp_path):
    make(tmp_path, 30)
    r = prepare(client([20, 4]), "2501.00001", tmp_path)
    assert r["pages"] == [1, 4, 20]
    assert [int(p.mediabox.width) for p in PdfReader(r["path"]).pages] == [100, 103, 119]
    assert len(PdfReader(tmp_path / "2501.00001.pdf").pages) == 30
