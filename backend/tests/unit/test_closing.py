from __future__ import annotations

from inferno_ghostwriter.writer.closing import FLAVORS, MIN_LIST, closing_block, closing_plan

KINDS = ["source", "quote", "resource", "related_article", "book", "own_post"]


def test_the_roll_is_stable_per_seed_and_varies_across_posts() -> None:
    assert closing_plan(count=10, kinds=KINDS, has_own=True, seed="a") == closing_plan(count=10, kinds=KINDS, has_own=True, seed="a")
    plans = [closing_plan(count=10, kinds=KINDS, has_own=True, seed=str(i)) for i in range(600)]
    sizes = [p.list_size for p in plans]
    # Most posts end with a list of three to five things; a few keep every reference inline.
    assert set(sizes) == {0, 3, 4, 5} and 0.8 < sum(1 for s in sizes if s) / len(sizes) < 0.97
    # Most link one of the author's own posts, and the mix line changes from post to post.
    assert 0.75 < sum(1 for p in plans if p.own_slots) / len(plans) < 0.95
    assert {p.flavor for p in plans} == set(FLAVORS)


def test_limits() -> None:
    for i in range(200):
        short = closing_plan(count=4, kinds=KINDS, has_own=True, seed=str(i))
        assert short.list_size in (0, 3, 4) and short.own_slots <= 1
        assert closing_plan(count=10, kinds=KINDS, has_own=False, seed=str(i)).own_slots == 0
        assert closing_plan(count=30, kinds=KINDS, has_own=True, seed=str(i)).own_slots <= 2
        # A list needs a kind that can sit in one.
        assert closing_plan(count=10, kinds=["source", "quote"], has_own=True, seed=str(i)).list_size == 0
    assert all(closing_plan(count=MIN_LIST - 1, kinds=KINDS, has_own=False, seed=str(i)).list_size == 0 for i in range(50))


def test_block_wording() -> None:
    plan = closing_plan(count=10, kinds=KINDS, has_own=True, seed="7")
    text = closing_block(plan, KINDS)
    if plan.list_size:
        assert f"exactly {plan.list_size} things to explore next" in text and plan.flavor in text
    if plan.own_slots:
        assert "`own_post`" in text
    assert "already ends with a list of 2" in closing_block(plan.__class__(3, 0, "x"), KINDS, listed=2)
    assert "long enough" in closing_block(plan.__class__(0, 0, "x"), KINDS, listed=4)
