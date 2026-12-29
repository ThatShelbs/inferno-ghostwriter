"""Humanizing: the author's paragraphs, texture, the twin test, the detector models and the humanize loop."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from inferno_ghostwriter.authenticity import AuthorProfile, analyze, blend
from inferno_ghostwriter.authenticity.compare import Trial, compare_edits, damage
from inferno_ghostwriter.authenticity.detector_worker import ai_label_index, assign_tokens, join_spans
from inferno_ghostwriter.authenticity.light_detector import light_result
from inferno_ghostwriter.authenticity.local_detector import (
    FakeDetector,
    author_range,
    detector_input,
    detector_report,
    model_score,
    status,
)
from inferno_ghostwriter.authenticity.locate import find_source
from inferno_ghostwriter.authenticity.passages import anchor_passages, author_passages, section_anchors, split_paragraphs, tagged
from inferno_ghostwriter.authenticity.texture import author_texture, measure_texture, monotone_runs, texture_report
from inferno_ghostwriter.authenticity.twin import Pair, TwinVerdict, TwinVerdicts, build_pairs, pair_score, score_pairs
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import DEMO_HUMANIZE, FakeLLM
from inferno_ghostwriter.prompts import raw
from inferno_ghostwriter.writer.humanize import MAX_TRIES, Humanized, humanize, humanize_post, targets
from inferno_ghostwriter.writer.pipeline import author_material_check, format_author_material
from inferno_ghostwriter.writer.schemas import TextEdit

AUTHOR_POST = """# Pie Charts Are Lame

*A rant, with charts.*

I made a pie chart in 2019 and my VP asked which slice was bigger. I did not know either. We stared at it for a full minute.

## Why we keep doing this

Pie charts feel friendly. They look like dessert, they fit on a slide, and nobody ever got fired for making one in a meeting.

But the eye is bad at angles. Ask anyone to rank five slices and you will get five answers, three of them confident and wrong.

{{image:hero}}

## What to do instead

Here is the fix:

- sort your bars
- label the ends

Sort the bars. Put the biggest one on top. Label the end of each bar so nobody has to squint at an axis to find out what you meant.

```python
df.sort_values("share").plot.barh()
```

Honestly, I think the pie chart should be retired. Bars are boring, and boring is exactly what you want when the CFO is reading.

Go sort something.
"""

DRAFT = """# Bars Beat Pies

*Why your charts should stop looking like dessert.*

Data visualization is an important aspect of communication in modern organizations and teams.

## The problem

Pie charts are a common choice for showing parts of a whole in a business setting. They are widely used across many industries and teams. They are often chosen because they look friendly and simple. They can make comparisons difficult for the readers who view them. Their angles are hard to compare accurately and consistently.

## The fix

Bar charts provide a more effective alternative for the comparison of categories. Sorting the bars helps the reader see the ranking at a glance and reduces cognitive load significantly.

In conclusion, choosing the right visualization is essential for effective communication.
"""  # noqa: E501 - prose paragraphs, as the writer produces them


def test_paragraphs_skip_structure_and_tag_roles() -> None:
    paragraphs = split_paragraphs(AUTHOR_POST)
    texts = [p.text for p in paragraphs]
    assert texts[0].startswith("I made a pie chart")  # the subtitle and title are not prose
    assert not any("sort_values" in t or t.startswith("{{") or t.startswith("- ") for t in texts)
    roles = dict((p.text[:12], role) for p, role in tagged(AUTHOR_POST))
    assert roles["I made a pie"] == "opener"
    assert roles["Here is the "] == "list_intro"
    assert roles["Honestly, I "] == "opinion"
    assert roles["Go sort some"] == "closer"
    assert paragraphs[1].heading == "Why we keep doing this" and paragraphs[1].section == 0


def test_anchor_passages_match_role_and_topic() -> None:
    passages = author_passages([("Pie charts", AUTHOR_POST)])
    found = anchor_passages("sorting bars and labels", passages, ("explain", "story", "opinion"), k=1)
    assert found and "Sort the bars" in found[0].text
    block = section_anchors("A confession about a chart", [("Bars", "sort them")], "Go do it", passages)
    assert '<part name="opening">' in block and '<part name="closing">' in block and "<author_paragraph" in block
    assert section_anchors("hook", [], "close", []) == ""


def test_texture_finds_monotone_runs_and_generic_sentences() -> None:
    assert monotone_runs([10, 11, 12, 10, 30, 5, 6]) == [(0, 4)]
    author = author_texture([AUTHOR_POST] * 6)
    assert author is not None and author.specificity > 0
    report = texture_report(DRAFT, author)
    assert report.score < 100
    ids = {g.id for g in report.gaps if g.penalty > 0}
    assert "monotony" in ids or "length_mix" in ids
    assert report.outliers and all(o["quote"] and o["reason"] for o in report.outliers)
    assert "- " in report.text()
    # Too little text to judge: no penalty.
    assert texture_report("# T\n\nShort.", author).score == 100
    assert measure_texture([]).sentences == 0


def test_twin_scores_pairs_against_the_authors_paragraphs() -> None:
    passages = author_passages([("Pie charts", AUTHOR_POST)])
    pairs = build_pairs(DRAFT, passages, 4)
    assert pairs and all(p.author.text != p.draft for p in pairs)
    assert build_pairs(DRAFT, passages, 4)[0].draft_is_a == pairs[0].draft_is_a  # seeded by the text
    pair = Pair(1, "draft text", passages[0], "explain", draft_is_a=True)
    # Picked the author's passage (B) and was sure: caught, low score.
    assert pair_score(pair, TwinVerdict(pair=1, human="B", confidence=90, giveaway="tidy")) == (20, True, 90)
    # A coin flip: indistinguishable.
    assert pair_score(pair, TwinVerdict(pair=1, human="B", confidence=50, giveaway="")) == (100, False, 50)
    # Fooled: picked the draft as human.
    assert pair_score(pair, TwinVerdict(pair=1, human="A", confidence=80, giveaway=""))[0] == 100
    result = score_pairs([pair], TwinVerdicts(verdicts=[TwinVerdict(pair=1, human="B", confidence=90, giveaway="too tidy")]))
    assert result["caught"] == 1 and result["pairs"][0]["giveaway"] == "too tidy" and result["score"] == 20


def test_blend_shares_out_missing_weights() -> None:
    assert blend({"detectors": None, "judge": None, "scan": 80, "texture": 60}) == 70
    assert blend({"detectors": 100, "judge": 50, "scan": 50, "texture": 50}) == 70
    assert blend({}) == 100


def test_model_score_is_relative_to_the_author() -> None:
    assert model_score("curvature", 1.0, [0.8, 1.2, 1.0])[0] == 100
    assert model_score("curvature", 3.5, [0.8, 1.2, 1.0])[0] < 40
    # Without own posts the generic human range applies.
    assert model_score("classifier", 0.05, [])[0] == 100
    assert model_score("classifier", 0.9, [])[0] < 20


def test_detector_report_with_the_fake(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    detector = FakeDetector()
    found = asyncio.run(author_range(settings, detector, [AUTHOR_POST, AUTHOR_POST]))
    assert found is not None and len(found.posts["curvature"]) == 2
    result = asyncio.run(detector_report(settings=settings, detector=detector, markdown=DRAFT, author_texts=[AUTHOR_POST]))
    assert {m["id"] for m in result["models"]} == {"curvature", "classifier"}
    assert all(0 <= m["score"] <= 100 for m in result["models"]) and result["score"] is not None
    assert all(o["source"] == "detector" for o in result["outliers"])


def test_trained_detectors_are_off_until_set_up(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, detector_models=["curvature", "classifier"], _env_file=None)  # type: ignore[call-arg]
    state = status(settings)
    assert not state["ready"] and not state["enabled"]
    assert status(Settings(data_dir=tmp_path, demo=True, _env_file=None))["enabled"]  # type: ignore[call-arg]


def test_worker_helpers_map_tokens_to_sentences() -> None:
    text, spans = join_spans(["One two.", "Three four five."])
    assert text == "One two. Three four five." and spans == [(0, 8), (9, 25)]
    offsets = [(0, 3), (4, 8), (9, 14), (15, 19), (20, 25)]
    assert assign_tokens(offsets, spans) == [[1], [2, 3, 4]]  # token 0 has no context
    assert ai_label_index({0: "Human", 1: "AI"}) == 1
    assert ai_label_index({0: "Fake", 1: "Real"}) == 0
    assert ai_label_index({0: "LABEL_0", 1: "LABEL_1"}) == 1


def test_analyze_uses_detectors_and_twin(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    profile = AuthorProfile(
        texts=[AUTHOR_POST], passages=author_passages([("Pie", AUTHOR_POST)]), texture=author_texture([AUTHOR_POST] * 6)
    )
    llm = FakeLLM()
    result = asyncio.run(analyze(llm=llm, settings=settings, markdown=DRAFT, voice_profile="", profile=profile, detector=FakeDetector()))
    assert result["judge_kind"] == "twin" and result["twin"]["total"] >= 1
    assert result["detectors"]["models"] and result["texture"]["gaps"] is not None
    assert "twin test" in llm.tasks() and "ai detection" not in llm.tasks()
    sources = {f["source"] for f in result["flagged"]}
    assert sources & {"detector", "twin", "texture"}


def test_a_small_edit_keeps_the_last_blind_test(tmp_path: Path) -> None:
    """A sentence changed outside the judged passages (an image's text sync) re-scores for free; touching one asks again."""
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    profile = AuthorProfile(
        texts=[AUTHOR_POST], passages=author_passages([("Pie", AUTHOR_POST)]), texture=author_texture([AUTHOR_POST] * 6)
    )
    llm = FakeLLM()
    first = asyncio.run(analyze(llm=llm, settings=settings, markdown=DRAFT, voice_profile="", profile=profile, detector=None))
    judged = [row["quote"] for row in first["twin"]["pairs"]]
    untouched = next(p for p in DRAFT.split("\n\n") if p.strip() and not any(p in q or q in p for q in judged) and not p.startswith("{{"))
    edited = DRAFT.replace(untouched, untouched + " Plus one more line.")
    llm.calls.clear()
    again = asyncio.run(
        analyze(llm=llm, settings=settings, markdown=edited, voice_profile="", profile=profile, detector=None, previous=first)
    )
    assert llm.tasks() == [] and again["twin"] == first["twin"] and again["judge_kind"] == "twin"
    touched = DRAFT.replace(judged[0], judged[0] + " Changed.")
    asyncio.run(analyze(llm=llm, settings=settings, markdown=touched, voice_profile="", profile=profile, detector=None, previous=first))
    assert llm.tasks() == ["twin test"]


def test_the_claude_judge_is_reused_only_for_a_near_identical_post(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    llm = FakeLLM()
    none = AuthorProfile()
    post = DRAFT + "\n\nYour readers will thank you."  # the demo judge flags this line
    first = asyncio.run(analyze(llm=llm, settings=settings, markdown=post, voice_profile="", profile=AuthorProfile(), detector=None))
    assert first["judge_kind"] == "judge"
    llm.calls.clear()
    again = asyncio.run(
        analyze(llm=llm, settings=settings, markdown=post + "\n\nOne more.", voice_profile="", profile=none, detector=None, previous=first)
    )
    assert again["judge_score"] == first["judge_score"] and any(f["source"] == "judge" for f in again["flagged"])
    assert llm.tasks() == []
    # Reuse checks the judge's whole list, not the report's deduped one: a judged passage filed under another source
    # and then rewritten means judging again.
    hidden = {**first, "flagged": [f for f in first["flagged"] if f["source"] != "judge"]}
    rewritten = post.replace("Your readers will thank you.", "Readers notice.") + "\n\nOne more."
    llm.calls.clear()
    asyncio.run(analyze(llm=llm, settings=settings, markdown=rewritten, voice_profile="", profile=none, detector=None, previous=hidden))
    assert llm.tasks() == ["ai detection"]
    old = {k: v for k, v in first.items() if k != "judge_flagged"}  # a report from before the field: never reused
    llm.calls.clear()
    asyncio.run(analyze(llm=llm, settings=settings, markdown=post, voice_profile="", profile=none, detector=None, previous=old))
    assert llm.tasks() == ["ai detection"]
    llm.calls.clear()
    asyncio.run(
        analyze(llm=llm, settings=settings, markdown=DRAFT + "\n\n" + DRAFT, voice_profile="", profile=none, detector=None, previous=first)
    )
    assert llm.tasks() == ["ai detection"]


def own_profile() -> AuthorProfile:
    return AuthorProfile(texts=[AUTHOR_POST], passages=author_passages([("Pie", AUTHOR_POST)]), texture=author_texture([AUTHOR_POST] * 6))


def run_humanize(llm: FakeLLM, tmp_path: Path, markdown: str = DRAFT, **kwargs: Any) -> Humanized:
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    options: dict[str, Any] = {"rounds": 3, "finish": lambda t: t, **kwargs}
    return asyncio.run(
        humanize(llm=llm, settings=settings, system=[], markdown=markdown, voice_profile="", profile=own_profile(), **options)
    )


class Scripted(FakeLLM):
    """Rewrites each target with ``rewrite(text, call number)`` and answers the blind comparison with ``pick``."""

    def __init__(self, rewrite: Callable[[str, int], str], pick: str = "same") -> None:
        super().__init__()
        self.rewrite, self.pick, self.rounds = rewrite, pick, 0

    async def structured(self, **kwargs: Any) -> Any:
        result = await super().structured(**kwargs)
        if kwargs["schema"].__name__ == "PostEdits":
            self.rounds += 1
            found = re.findall(r"<target number=\"\d+\">\n(.*?)\n</target>", kwargs["prompt"], flags=re.S)
            result.edits = [TextEdit(find=t, replace=self.rewrite(t, self.rounds)) for t in found]
        if kwargs["schema"].__name__ == "CloserVerdicts" and self.pick != "same":
            # Find which side is the rewrite: it is the one that is not in the draft.
            blocks = re.findall(r"<A>\n(.*?)\n</A>", kwargs["prompt"], flags=re.S)
            for verdict, a in zip(result.verdicts, blocks, strict=True):
                original_is_a = a in DRAFT
                verdict.closer = "A" if original_is_a == (self.pick == "original") else "B"
                verdict.reason = "tries too hard"
        return result


def test_targets_are_whole_paragraphs_with_every_reason_and_never_structure() -> None:
    post = "# T\n\nOne **bold** claim here. Two `code` words.\n\n- first item\n- second item\n\n> A quoted line.\n\n```\nprint(1)\n```\n"
    flagged = [
        {"quote": "One bold claim here.", "reason": "flat", "source": "scan"},
        {"quote": "Two code words.", "reason": "even", "source": "detector"},
        {"quote": "second item", "reason": "generic", "source": "texture"},
        {"quote": "A quoted line.", "reason": "x", "source": "scan"},
        {"quote": "print(1)", "reason": "x", "source": "scan"},
        {"quote": "not in the post", "reason": "x", "source": "scan"},
    ]
    found = targets(flagged, post)
    assert [t.text for t in found] == ["One **bold** claim here. Two `code` words.", "second item"]
    assert len(found[0].whys) == 2
    assert [t.text for t in targets(flagged, post, limit=1)] == ["One **bold** claim here. Two `code` words."]


def test_quotes_are_found_through_bold_code_and_links() -> None:
    post = "Start. **Use `pandas` for [the docs](https://x.dev/a_b)** today. End\nof it."
    for quote, source in (
        ("Use pandas for the docs today.", "**Use `pandas` for [the docs](https://x.dev/a_b)** today."),
        ("Use pandas for the docs", "Use `pandas` for [the docs](https://x.dev/a_b)"),
        ("End of it.", "End\nof it."),
        ("Start.", "Start."),
    ):
        span = find_source(post, quote)
        assert span is not None and post[span[0] : span[1]] == source
    assert find_source(post, "nowhere") is None and find_source(post, "  ") is None


def test_the_report_quotes_the_posts_own_markdown(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    post = DRAFT + "\n\nLet's **delve** into the `tapestry` of [charts](https://example.com/charts).\n"
    found = asyncio.run(
        analyze(llm=FakeLLM(), settings=settings, markdown=post, voice_profile="", profile=own_profile(), detector=None, use_judge=False)
    )
    assert any("**delve**" in f["quote"] for f in found["flagged"])
    assert all(f["quote"] in post for f in found["flagged"])


def test_damage_catches_what_a_rewrite_must_not_break() -> None:
    link = "See [the docs](https://a.dev) for more."
    assert damage(link, "Read [the docs](https://a.dev), seriously.") == ""
    assert "link" in damage(link, "Read the docs, seriously.")
    assert "link" in damage(link, link + " And [this](https://made.up).")
    assert "image" in damage("Text.\n\n{{image:img1}}", "Text again.")
    assert "code" in damage("Text.\n```\na = 1\n```", "Text.\n```\na = 2\n```")
    assert "quote" in damage('She said "data is a team sport" once.', 'She said "data is a sport" once.', ["data is a team sport"])
    assert damage("Some words here.", "  ") and "grew" in damage("Some words here.", "word " * 80)


def compare(before: str, after: str, llm: FakeLLM, tmp_path: Path, **kwargs: Any) -> Any:
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    [verdict] = asyncio.run(
        compare_edits(
            [Trial(before, after)],
            llm=llm,
            settings=settings,
            profile=own_profile(),
            before_post=DRAFT,
            after_post=DRAFT.replace(before, after),
            **kwargs,
        )
    )
    return verdict


def test_a_rewrite_split_into_more_sentences_is_not_turned_down_for_it(tmp_path: Path) -> None:
    """The light check scores nothing under six sentences. That used to count as a perfect score for the original, so a
    rewrite with six short sentences always lost."""
    before = next(p for p in DRAFT.split("\n\n") if p.startswith("Bar charts provide"))
    after = "I sort my bars. Always. In 2019 I didn't, and Dana from finance noticed. She asked which was bigger. I froze! Sort them."
    assert light_result(detector_input(before).sentences)["score"] is None
    assert light_result(detector_input(after).sentences)["score"] is not None
    assert compare(before, after, FakeLLM(), tmp_path).ok


def test_only_close_calls_are_asked_and_stock_phrasing_never_passes(tmp_path: Path) -> None:
    before = next(p for p in DRAFT.split("\n\n") if p.startswith("Bar charts provide"))
    tells = compare(before, "Let's delve into bar charts, which help readers see the ranking at a glance and more.", FakeLLM(), tmp_path)
    assert not tells.ok and "delve" in tells.reason
    # The same words in another order: a tie for the detectors, so the blind reader decides.
    close = before.replace("significantly", "a lot")
    assert compare(before, close, Scripted(lambda t, _: t, pick="rewrite"), tmp_path).ok
    lost = compare(before, close, Scripted(lambda t, _: t, pick="original"), tmp_path)
    assert not lost.ok and lost.reason == "tries too hard"
    # A trained model that clearly reads the rewrite as machine-made is not overruled, and nobody is asked.
    llm = FakeLLM()
    generic = "Charts are important for many teams, and they are used widely in the business world today for many reasons."
    specific = "I broke Tableau in 2019."
    settings = Settings(data_dir=tmp_path, _env_file=None)  # type: ignore[call-arg]
    [verdict] = asyncio.run(
        compare_edits(
            [Trial(specific, generic)],
            llm=llm,
            settings=settings,
            profile=own_profile(),
            before_post=DRAFT + "\n" + specific,
            after_post=DRAFT + "\n" + generic,
            detector=FakeDetector(),
        )
    )
    assert not verdict.ok and "machine-made" in verdict.reason and llm.tasks() == []


def test_one_bad_edit_does_not_cost_the_good_ones(tmp_path: Path) -> None:
    aside = " I learned that the hard way in 2019, in front of Dana."

    def rewrite(text: str, _: int) -> str:
        return "Let's delve into it, because it is a game-changer for all of us." if text.startswith("Data vis") else text + aside

    result = run_humanize(Scripted(rewrite), tmp_path, rounds=1)
    assert aside in result.markdown and "delve" not in result.markdown
    assert result.report["score"] >= result.before["score"]
    assert any(item["quote"].startswith("Data vis") and "delve" in item["reason"] for item in result.left)
    assert all(change["after"].endswith(aside) for change in result.changes)


def test_a_turned_down_passage_is_tried_again_and_told_why(tmp_path: Path) -> None:
    def rewrite(text: str, call: int) -> str:
        return "Let's delve into it, because it is a game-changer for all of us." if call == 1 else text + " In 2019 I got it wrong."

    llm = Scripted(rewrite)
    result = run_humanize(llm, tmp_path)
    prompts = [c["prompt"] for c in llm.calls if c["task"] == "humanize"]
    assert "<last_try" not in prompts[0] and "<last_try" in prompts[1] and "delve" in prompts[1]
    assert "In 2019 I got it wrong." in result.markdown and "delve" not in result.markdown


def test_nothing_changes_when_no_rewrite_is_better_and_tries_are_bounded(tmp_path: Path) -> None:
    llm = Scripted(lambda t, _: "")
    result = run_humanize(llm, tmp_path, rounds=9)
    assert result.markdown == DRAFT and result.changes == [] and result.left
    assert llm.tasks().count("humanize") == MAX_TRIES


def test_the_score_never_ends_lower(tmp_path: Path) -> None:
    flat = "Charts are used by many teams across the business to share results with readers."
    result = run_humanize(Scripted(lambda t, _: " ".join([flat] * 2), pick="rewrite"), tmp_path)
    assert result.report["score"] >= result.before["score"]


def test_the_writing_step_stops_early_and_can_be_off(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, demo=True, _env_file=None)  # type: ignore[call-arg]
    llm = FakeLLM()
    text, checked = asyncio.run(
        humanize_post(llm=llm, settings=settings, system=[], markdown=DRAFT, voice_profile="", profile=own_profile(), finish=lambda t: t)
    )
    assert checked is not None and llm.tasks().count("humanize") == settings.humanize_rounds
    prompt = next(c for c in llm.calls if c["task"] == "humanize")["prompt"]
    assert "<targets>" in prompt and "<author_paragraph" in prompt and "habits differ" in prompt
    assert DEMO_HUMANIZE in text or text == DRAFT  # a worse candidate is dropped
    off = Settings(data_dir=tmp_path, humanize_rounds=0, _env_file=None)  # type: ignore[call-arg]
    assert asyncio.run(
        humanize_post(llm=llm, settings=off, system=[], markdown=DRAFT, voice_profile="", profile=own_profile(), finish=lambda t: t)
    ) == (DRAFT, None)


def test_the_writer_may_invent_stories_but_not_facts() -> None:
    system = raw("writer_system")
    assert "invent what the author would bring" in system
    assert "never invent a quote or a source" in system
    assert "do not invent it: phrase it carefully or leave it out" not in system


def test_interview_answers_reach_the_prompts_and_skips_are_ignored() -> None:
    interview = [{"question": "Worst chart?", "answer": "A 3D exploding pie, 2019."}, {"question": "Who for?", "answer": "  "}]
    material = format_author_material(interview)
    assert "A 3D exploding pie" in material and "Who for?" not in material
    assert format_author_material([]) == "" and author_material_check(None) == ""
    assert "close to their wording" in author_material_check(interview)
