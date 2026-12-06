"""Who gets quoted: a wide, rotating, topic-matched bench of voices instead of the same two famous lines."""

from __future__ import annotations

from collections import Counter

from inferno_ghostwriter.writer.dials import TOPICS
from inferno_ghostwriter.writer.references import PlannedReference, speaker_problem, who_block
from inferno_ghostwriter.writer.voices import (
    ROLES,
    VoiceContext,
    avoid_list,
    bench,
    catalog,
    clean_names,
    plan_block,
    same_person,
)


def test_catalog_covers_every_topic_with_many_voices() -> None:
    voices = catalog()
    assert len(voices) >= 150
    assert len({v.name.lower() for v in voices}) == len(voices)
    for voice in voices:
        assert voice.role in ROLES and voice.topics and set(voice.topics) <= set(TOPICS)
    per_topic = Counter(t for v in voices for t in v.topics)
    assert set(per_topic) == set(TOPICS)
    assert min(per_topic.values()) >= 20
    names = {v.name for v in voices}
    for wanted in ("Elon Musk", "Andrew Ng", "Hadley Wickham", "Sundar Pichai", "Alexandr Wang", "Jeff Bezos", "Ben Jones"):
        assert wanted in names
    assert {"Stephen Few", "Ryan Sleeper"} <= names


def test_bench_matches_the_topic_and_mixes_roles() -> None:
    topic = "Data Visualization"
    picked = bench(topic=topic, context=VoiceContext(seed=7))
    by_name = {v.name: v for v in catalog()}
    assert len(picked) == 10 and len(set(picked)) == 10
    assert sum(topic in by_name[n].topics for n in picked) >= 7
    roles = Counter(by_name[n].role for n in picked)
    assert len(roles) >= 3 and max(roles.values()) <= 4


def test_bench_is_seeded() -> None:
    a = bench(topic="Machine Learning", context=VoiceContext(seed=1))
    assert a == bench(topic="Machine Learning", context=VoiceContext(seed=1))
    assert a != bench(topic="Machine Learning", context=VoiceContext(seed=2))


def test_the_usual_suspects_are_rare() -> None:
    picks: Counter[str] = Counter()
    for seed in range(60):
        for topic in TOPICS:
            for name in bench(topic=topic, context=VoiceContext(seed=seed), size=4):
                picks[name] += 1
    total = sum(picks.values())
    assert max(picks.values()) / total < 0.03
    for overused in ("George Box", "Andrej Karpathy"):
        assert picks[overused] / total < 0.01


def test_favourites_first_blocked_and_recent_left_out() -> None:
    context = VoiceContext(
        favorites=["Hadley Wickham", "My Old Professor"],
        blocked=["Edward Tufte"],
        recent=[["Stephen Few"], ["Alberto Cairo (@albertocairo)"], [], ["Nathan Yau"]],
        seed=3,
    )
    for seed in range(20):
        context.seed = seed
        picked = bench(topic="Data Visualization", context=context)
        assert picked[:2] == ["Hadley Wickham", "My Old Professor"]
        assert not {"Edward Tufte", "Stephen Few", "Alberto Cairo"} & set(picked)


def test_social_posts_only_from_people_who_post() -> None:
    by_name = {v.name: v for v in catalog()}
    for seed in range(10):
        for name in bench(topic="AI, LLMs & Agents", kind="social_post", context=VoiceContext(seed=seed)):
            assert by_name[name].platforms


def test_names_match_loosely() -> None:
    assert same_person("George E. P. Box", "George Box")
    assert same_person("Andrej Karpathy (@karpathy)", "andrej karpathy")
    assert same_person("Karpathy", "Andrej Karpathy")
    assert not same_person("Ben Jones", "Ben Stancil")
    assert clean_names(["  Ada  Lovelace ", "ada lovelace", ""]) == ["Ada Lovelace"]


def test_plan_block_lists_candidates_avoid_list_and_note() -> None:
    context = VoiceContext(blocked=["Elon Musk"], recent=[["George Box"]], note="practitioners, not academics", seed=1)
    block = plan_block(topic="Machine Learning", text="", kinds=["quote", "social_post"], context=context)
    assert "Candidate voices for quotes:" in block and "Candidate voices for social posts:" in block
    assert "Do not quote: Elon Musk; George Box." in block
    assert "practitioners, not academics" in block
    assert plan_block(topic="Machine Learning", text="", kinds=["source"], context=context) == ""
    assert avoid_list(VoiceContext(favorites=["George Box"], recent=[["George Box"]])) == []


def _planned(**changes: object) -> PlannedReference:
    planned = PlannedReference(slot_id="r1", kind="quote", placement="blockquote", anchor="A claim.", purpose="", query="")
    for key, value in changes.items():
        setattr(planned, key, value)
    return planned


def test_research_is_told_who_to_look_for() -> None:
    assert who_block(_planned(kind="source")) == ""
    hinted = who_block(_planned(speaker_hint="Ron Kohavi", bench=["Susan Athey"], avoid_speakers=["George Box"]))
    assert "Look first for something Ron Kohavi said" in hinted and "Susan Athey" in hinted and "George Box" in hinted
    strict = who_block(_planned(speaker_hint="Ron Kohavi", strict_speaker=True))
    assert "Only something Ron Kohavi said" in strict


def test_speaker_backstops() -> None:
    assert speaker_problem(_planned(), "Ron Kohavi", taken=[]) is None
    assert "already quotes" in (speaker_problem(_planned(), "Ron Kohavi", taken=["Ron Kohavi"]) or "")
    assert "avoid list" in (speaker_problem(_planned(avoid_speakers=["George Box"]), "George E. P. Box", taken=[]) or "")
    strict = _planned(speaker_hint="Ron Kohavi", strict_speaker=True)
    assert speaker_problem(strict, "Ron Kohavi", taken=[]) is None
    assert "Couldn't verify words by Ron Kohavi" in (speaker_problem(strict, "Susan Athey", taken=[]) or "")
    assert speaker_problem(_planned(kind="source"), "", taken=[]) is None
