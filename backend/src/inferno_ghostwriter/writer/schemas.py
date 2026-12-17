from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ImageKind = Literal["hero", "illustration", "icon", "diagram", "chart", "meme", "screenshot", "hands_on_viz"]


class SectionPlan(BaseModel):
    heading: str
    key_points: list[str]
    approx_words: int
    include_code: bool = Field(description="True if this section needs a code snippet or LLM prompt.")


class ImageSlot(BaseModel):
    slot_id: str = Field(description="Short id like 'hero', 'img2', 'meme'.")
    kind: ImageKind
    section_index: int = Field(description="-1 for the hero (before the first section), otherwise the section it belongs to.")
    purpose: str = Field(description="The value this image adds for the reader.")
    brief: str = Field(description="What the image should show.")
    builds_on: str = Field(
        default="",
        description=(
            "The slot_id of an EARLIER image this one extends or refines (the same chart with the groups split out, the "
            "same diagram with one more layer); '' when it stands alone. The two are drawn from one source so they share data, "
            "colors and shapes."
        ),
    )
    form: str = Field(
        default="",
        description=(
            'The exact visual this image must be, when the text names one: a roundup example\'s name ("Lollipop chart") or '
            'a form the passage calls for ("Sankey diagram", "decision tree"). \'\' when any picture that serves the text will do.'
        ),
    )
    asset: str = Field(
        default="",
        description=(
            "Only when a figures-from-the-repository list is given: the id of the figure this slot shows as it is (nothing "
            "is drawn). '' for every image that is drawn, and always '' for the hero and the meme."
        ),
    )


class Callback(BaseModel):
    """A thread the post comes back to: a running joke or a key concept the reader should keep hold of."""

    kind: Literal["running_joke", "key_concept"]
    idea: str = Field(description="The joke or concept in one line, specific to this post.")
    introduce_in: int = Field(description="Section index where it is set up (-1 = the opening hook).")
    revisit_in: list[int] = Field(description="Section indexes where it comes back, each time adding something new.")
    payoff: str = Field(description="How the closing (or the last revisit) lands it.")


class ArticlePlan(BaseModel):
    title_options: list[str] = Field(description="Five title options in the author's title style.")
    chosen_title: str
    subtitle: str
    hook: str = Field(description="How the post opens.")
    sections: list[SectionPlan]
    closing: str = Field(description="How the post lands its ending.")
    joke: str = Field(
        description="The closing meme idea: the moment or running joke it pays off, and a format that fits (e.g. a terrible pie chart)."
    )
    callbacks: list[Callback] = Field(
        description="One to three threads the post revisits: running jokes (if the humor level allows) and key concepts."
    )
    visual_examples: list[str] = Field(
        default_factory=list,
        description="When the post walks through visual examples (chart types, diagram styles), their names in order; else empty.",
    )
    image_slots: list[ImageSlot]
    tags: list[str] = Field(description="Up to five platform tags.")


class TitleOptions(BaseModel):
    title_options: list[str] = Field(description="New title options in the author's title style.")


class Critique(BaseModel):
    voice: int = Field(description="Sounds exactly like the author. Score 1-10.")
    tone: int = Field(description="Score 1-10.")
    structure: int = Field(description="Score 1-10.")
    humor_match: int = Field(description="Matches the requested humor level. Score 1-10.")
    education_match: int = Field(description="Matches the requested education level. Score 1-10.")
    skimmability: int = Field(description="Score 1-10.")
    image_placement: int = Field(description="Score 1-10.")
    callbacks: int = Field(
        description="Every running joke and key concept in the plan is set up, revisited with something new, and paid off. Score 1-10."
    )
    overall: int = Field(description="Score 1-10.")
    strengths: list[str]
    issues: list[str] = Field(description="Specific problems, quoting the offending text.")
    revision_instructions: list[str] = Field(description="Concrete edits to make, most important first.")


class TextEdit(BaseModel):
    find: str = Field(description="Text copied exactly from the post, long enough to appear only once.")
    replace: str = Field(description="The new text for that span (empty to delete it).")


class ImageChange(BaseModel):
    slot_id: str = Field(description="The image to redraw, e.g. 'img2'.")
    brief: str = Field(description="What the redrawn image should show.")


class NewImage(BaseModel):
    kind: Literal["illustration", "diagram", "chart", "icon"] = Field(description="The image that adds the most value there.")
    purpose: str = Field(description="The value this image adds for the reader, in one sentence.")
    brief: str = Field(description="What the image should show, concretely enough to draw, mirroring the passage's own terms.")
    anchor_text: str = Field(description="The exact paragraph or sentence (copied from the post) the image goes right after.")


class PostEdits(BaseModel):
    summary: str = Field(description="One or two plain sentences telling the author what changed.")
    edits: list[TextEdit] = Field(description="Surgical text edits, in order; only what the feedback asks for.")
    image_changes: list[ImageChange] = Field(description="Images to redraw because the feedback is about them; usually empty.")
    new_images: list[NewImage] = Field(
        default_factory=list,
        description='Brand-new images the feedback asks for ("add more images", "show this with a diagram"); empty otherwise.',
    )


ReferencePlacement = Literal["inline", "blockquote", "go_deeper"]


class ReferenceSlot(BaseModel):
    kind: Literal["source", "quote", "social_post", "resource", "related_article", "book", "own_post"]
    placement: ReferencePlacement = Field(
        description="inline: a link worked into the anchor sentence. blockquote: a quote or post set off right after the anchor "
        "paragraph. go_deeper: one line in the list of things to explore next (resources, related articles, books and the "
        "author's own posts only)."
    )
    anchor: str = Field(
        description="One sentence copied exactly from the post that this reference backs up or extends; empty for go_deeper."
    )
    purpose: str = Field(description="The claim, concept or next step it supports, and why the reader is better off for it.")
    query: str = Field(description="A web search query that would find it.")
    speaker: str = Field(
        "",
        description="For a quote or social post: the person to look for first (a candidate voice or anyone who fits); "
        "a different person for every slot. Empty for other kinds.",
    )


class ReferencePlan(BaseModel):
    slots: list[ReferenceSlot]


class ReferenceEdit(BaseModel):
    slot: str = Field(description="The slot id, e.g. 'r2'.")
    find: str = Field(description="The anchor text copied exactly from the post (empty for go_deeper).")
    replace: str = Field(
        description="The new text for that span with the reference worked in, or the single list line for go_deeper. "
        "Empty if the research does not support this slot."
    )
    url: str = Field(description="The URL linked, copied exactly from the slot's sources.")
    title: str = Field(description="A short name for what is linked: the page, paper, package, video or post.")
    speaker: str = Field(description="Who said or wrote it, for quotes and social posts; empty otherwise.")
    quote: str = Field(description="The exact words quoted, as found in the research; empty if nothing is quoted.")
    book_link: bool = Field(
        False, description="True when the URL is a page for a book (its publisher's page or a store page), e.g. a quote's source."
    )


class ReferenceEdits(BaseModel):
    go_deeper_heading: str = Field(description="A short heading, in the author's voice, for the list of things to explore next.")
    edits: list[ReferenceEdit]


class ImageTextEdits(BaseModel):
    summary: str = Field(description="One plain sentence on what changed in the text; empty when nothing needed to.")
    edits: list[TextEdit] = Field(description="Surgical edits to text that described the old image; empty when nothing refers to it.")


class ExampleCode(BaseModel):
    """A short runnable example on a real dataset that draws one chart (an illustrative chart turned hands-on)."""

    code: str = Field(
        description="The complete runnable Python script, no Markdown fences. Loads a real public dataset and draws ONE chart."
    )
    lead_in: str = Field(description="One sentence in the author's voice that introduces the example and the dataset, ending in a period.")
    summary: str = Field(description="One plain sentence telling the author what dataset and library the example uses.")


class ImagePlacement(BaseModel):
    kind: Literal["illustration", "diagram", "chart", "icon"] = Field(description="The image that adds the most value here.")
    purpose: str = Field(description="The value this image adds for the reader, in one sentence.")
    brief: str = Field(description="What the image should show, concretely enough to draw, mirroring the passage's own terms.")
    # What the passage needs from the picture (``images/briefs.py``); optional so older payloads still load.
    claim: str = Field("", description="The ONE thing a reader should understand from this picture alone, as a full sentence.")
    parts: list[str] = Field(
        default_factory=list, description="The named things the picture must show: 2-8 short labels in the passage's own words."
    )
    relation: str = Field(
        "",
        description=(
            "How the parts relate: sequence, hierarchy, comparison, cause, decision, cycle, tradeoff, composition, quantity, "
            "breakdown, flow, system (components and the data moving between them) or interaction (who calls whom, in order)."
        ),
    )
    anchor_text: str = Field(
        description="The exact paragraph or sentence (copied from the post) the image goes right after: the nearest sensible break."
    )
    edits: list[TextEdit] = Field(description="Edits to adjacent text so it works with the image; usually empty or one small edit.")
    summary: str = Field(description="One or two plain sentences telling the author where the image went and what else changed.")


class UrlPlacement(BaseModel):
    """Where a link the author pasted fits best in the finished post."""

    kind: Literal["source", "resource", "related_article"] = Field(
        description="source: backs up a claim or explains a concept. resource: something hands-on to use next (a book, tutorial, "
        "package, video). related_article: a related post or article to read next."
    )
    placement: Literal["inline", "go_deeper"] = Field(
        description="inline: a link worked into the anchor sentence, when the post already talks about this thing. go_deeper: one line "
        "in the short list of things to explore next (resources and related articles only)."
    )
    anchor: str = Field(description="One sentence copied exactly from the post that the link backs up or extends; empty for go_deeper.")
    purpose: str = Field(description="What the link adds for the reader, in one sentence.")
