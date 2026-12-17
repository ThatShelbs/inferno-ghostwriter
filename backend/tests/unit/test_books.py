from __future__ import annotations

import pytest

from inferno_ghostwriter.writer.books import (
    AFFILIATE,
    NON_AFFILIATE,
    clean_book_url,
    clean_tag,
    final_url,
    is_affiliate,
    is_book_link,
    label_book_link,
)
from inferno_ghostwriter.writer.references import finish_book_link
from inferno_ghostwriter.writer.schemas import ReferenceEdit

STRANGER = "https://www.amazon.com/Some-Book-Title/dp/1492041130/ref=sr_1_1?tag=stranger-20&keywords=x"


def test_found_amazon_links_lose_strangers_codes_and_gain_the_authors_tag() -> None:
    assert clean_book_url(STRANGER) == "https://www.amazon.com/dp/1492041130"
    assert final_url(STRANGER, tag="", pasted=False) == "https://www.amazon.com/dp/1492041130"
    assert final_url(STRANGER, tag="me-20", pasted=False) == "https://www.amazon.com/dp/1492041130?tag=me-20"
    assert final_url("https://www.amazon.co.uk/gp/product/B00ABCDEFG?psc=1", tag="me-21", pasted=False).endswith("/dp/B00ABCDEFG?tag=me-21")
    # A publisher's page never gets a tag; tracking codes go.
    publisher = "https://publisher.example/books/charts?utm_source=x&aff=99&edition=2"
    assert final_url(publisher, tag="me-20", pasted=False) == "https://publisher.example/books/charts?edition=2"
    # A link the author pasted stays exactly as it is.
    assert final_url(STRANGER, tag="me-20", pasted=True) == STRANGER


def test_labels_are_true_and_appear_once() -> None:
    assert is_affiliate("https://www.amazon.com/dp/1492041130?tag=me-20") and not is_affiliate("https://www.amazon.com/dp/1492041130")
    assert is_affiliate("https://amzn.to/3abc")
    old = "https://publisher.example/b?utm_source=x"
    text = f"Read [Charts]({old}) (affiliate link), then try it."
    new = final_url(old, tag="", pasted=False)
    assert label_book_link(text, old, new) == f"Read [Charts]({new}) {NON_AFFILIATE}, then try it."
    tagged = "https://www.amazon.com/dp/1492041130?tag=me-20"
    assert label_book_link("- [Charts](x) — the classic.", "x", tagged) == f"- [Charts]({tagged}) {AFFILIATE} — the classic."
    assert is_book_link("book", "https://publisher.example", False) and is_book_link("quote", STRANGER, False)
    assert is_book_link("quote", "https://publisher.example", True) and not is_book_link("source", "https://docs.example", False)


def test_finish_book_link_rewrites_checked_fields() -> None:
    edit = ReferenceEdit(slot="r1", find="", replace="", url="", title="", speaker="", quote="", book_link=True)
    fields = {"replace": f'> "Words." — [A Person]({STRANGER})', "url": STRANGER, "title": "t", "speaker": "A Person", "quote": "Words."}
    out = finish_book_link("quote", edit, fields, tag="me-20")
    assert out["url"] == "https://www.amazon.com/dp/1492041130?tag=me-20"
    assert out["replace"] == f'> "Words." — [A Person]({out["url"]}) {AFFILIATE}'
    plain = {**fields, "url": "https://docs.example/a", "replace": "[docs](https://docs.example/a)"}
    edit.book_link = False
    assert finish_book_link("source", edit, plain, tag="me-20") == plain


@pytest.mark.parametrize("tag", ["me-20", "my.tag_1", ""])
def test_clean_tag_accepts(tag: str) -> None:
    assert clean_tag(f" {tag} ") == tag


@pytest.mark.parametrize("tag", ["has space", "x" * 41, "a&b"])
def test_clean_tag_refuses(tag: str) -> None:
    with pytest.raises(ValueError):
        clean_tag(tag)
