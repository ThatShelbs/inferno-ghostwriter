"""How a post's references end: a list of things to explore next, and links to the author's own earlier posts.

Decided by code with no model call, so the ending is not left to chance: left alone, the planner used to put one lonely
link under a "Go deeper" heading. Most posts now end with three to five things to explore, mixed differently each time,
and a post usually links one of the author's own earlier posts when the app knows where they live.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

# The kinds a closing list can hold (they need no sentence to back up).
LIST_KINDS = ("resource", "related_article", "book", "own_post")
# Chance a post ends with a list at all, and how long it is.
LIST_CHANCE = 0.9
LIST_SIZES = (3, 4, 5)
LIST_WEIGHTS = (0.3, 0.4, 0.3)
MIN_LIST = 3
# Chance a post links one of the author's own posts (when the app knows any), and a second one in long reference sets.
OWN_CHANCE = 0.85
SECOND_OWN_FROM = 16

# One is dealt per post so the lists differ: what the mix should cover.
FLAVORS = (
    "one hands-on thing to try, one deeper read, and one video or talk",
    "an article to read next, a tool or package to use, and a book or paper for the long version",
    "one step for a beginner, one deep dive for an expert, and one surprising angle",
    "the official documentation, a practitioner's write-up, and something to build with",
    "a classic everyone in the field cites, a recent piece, and something practical",
    "one thing to read, one to watch, one to try",
)


@dataclass(frozen=True)
class ClosingPlan:
    # Items in the list of things to explore next (0 = no list).
    list_size: int
    # Links to the author's own earlier posts.
    own_slots: int
    flavor: str


def seed_for(title: str, markdown: str) -> str:
    """Changes with the text, so a regenerated post rolls again."""
    return title + "|" + hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:16]


def closing_plan(*, count: int, kinds: list[str], has_own: bool, seed: str) -> ClosingPlan:
    rng = random.Random(seed)
    listable = [k for k in kinds if k in LIST_KINDS and (k != "own_post" or has_own)]
    own = 0
    if has_own and "own_post" in kinds and count > 0 and rng.random() < OWN_CHANCE:
        own = 2 if count >= SECOND_OWN_FROM and rng.random() < 0.5 else 1
    size = 0
    if listable and count >= MIN_LIST and rng.random() < LIST_CHANCE:
        size = rng.choices(LIST_SIZES, weights=LIST_WEIGHTS)[0]
        # The list never takes more than about half the references (a short reference set keeps its inline ones).
        size = max(MIN_LIST, min(size, (count + 1) // 2)) if count >= 2 * MIN_LIST else min(size, count)
    return ClosingPlan(list_size=size, own_slots=min(own, count), flavor=rng.choice(FLAVORS))


def closing_block(plan: ClosingPlan, kinds: list[str], *, listed: int = 0) -> str:
    """The plan prompt's lines on the ending and the author's own posts (``listed`` = items the post's list already has)."""
    lines: list[str] = []
    if plan.list_size and listed:
        lines.append(
            f"- The post already ends with a list of {listed} thing{'s' if listed > 1 else ''} to explore next: add exactly "
            f"{plan.list_size} more `go_deeper` slots to it, covering {plan.flavor}."
        )
    elif listed:
        lines.append("- The post's closing list is long enough: keep new references inline or as blockquotes.")
    elif plan.list_size:
        listable = ", ".join(k for k in LIST_KINDS if k in kinds)
        lines.append(
            f"- End the post with a list of exactly {plan.list_size} things to explore next (`go_deeper` slots), covering "
            f"{plan.flavor}. Mix the kinds ({listable}); never two near-identical items."
        )
    else:
        lines.append("- This post has no closing list: keep every reference inline or as a blockquote.")
    if plan.own_slots:
        lines.append(
            f"- Plan exactly {plan.own_slots} `own_post` slot{'s' if plan.own_slots > 1 else ''}: one of the author's own earlier "
            "posts that fits, worked into a sentence that already touches its subject (`inline`), or else in the list."
        )
    return "\n".join(lines) + "\n"
