"""Match a published story to the post it came from, with no model call.

Text: the published body replaces the post's, but a block that reads the same (ignoring Markdown marks and spacing)
keeps the app's own Markdown, so only what the author really changed shows as changed (a code block keeps its fence
language that way too). Pictures: each published picture is matched by a 64-bit difference hash against every slot's
picture and its earlier versions (Medium re-encodes and resizes, so the hashes are compared within a distance). Then a
picture is ``kept``, an earlier version is ``restore``d, a new one ``replace``s the unmatched slot in its place, an extra
one is ``add``ed, and a slot the story no longer shows is ``remove``d. A marker line the author never pasted over keeps
its slot.
"""

from __future__ import annotations

import difflib
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from PIL import Image

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export.render import DATA_NOTES, figures_for, shown_figures, strip_title
from inferno_ghostwriter.images import PLACEHOLDER_RE
from inferno_ghostwriter.published.html_md import IMAGE_TOKEN, MARKER_TOKEN, PublishedPost
from inferno_ghostwriter.writer import split_title

MATCH_DISTANCE = 10  # of 64 bits
MAX_IMAGES = 22

Action = Literal["kept", "restore", "replace", "add", "remove"]


@dataclass
class ImageAction:
    action: Action
    slot_id: str
    # The published picture (index in ``PublishedPost.images``); None for a removed slot or an unpasted marker.
    published: int | None = None
    # The earlier version to bring back (``restore``).
    version: int | None = None
    # The caption as published, without the credit and data note the app adds; None = leave it as it is.
    caption: str | None = None
    alt: str = ""
    note: str = ""


@dataclass
class TextChange:
    before: str
    after: str


@dataclass
class SyncPlan:
    markdown: str
    title: str
    subtitle: str
    title_changed: bool
    subtitle_changed: bool
    changes: list[TextChange] = field(default_factory=list)
    images: list[ImageAction] = field(default_factory=list)
    words_before: int = 0
    words_after: int = 0
    changed_share: float = 0.0
    warnings: list[str] = field(default_factory=list)

    @property
    def unchanged(self) -> bool:
        return not (self.changes or self.title_changed or self.subtitle_changed) and all(
            a.action == "kept" and a.caption is None for a in self.images
        )


# -- pictures ----------------------------------------------------------------------------------------------------------


def dhash(data: bytes) -> int | None:
    """A 64-bit difference hash of the picture (None when it is not a picture)."""
    try:
        with Image.open(io.BytesIO(data)) as source:
            img = source.convert("RGBA")
    except Exception:  # noqa: BLE001 - not a picture we can read
        return None
    flat = Image.new("RGB", img.size, "white")
    flat.paste(img, mask=img.getchannel("A"))
    small = flat.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(small.tobytes())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (pixels[row * 9 + col] > pixels[row * 9 + col + 1])
    return bits


def distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


@dataclass
class _Candidate:
    slot_id: str
    version: int | None  # None = the picture on show
    hash: int


def _candidates(images: list[ProjectImage], image_dir: Path, extra: Callable[[ProjectImage], list[bytes]]) -> list[_Candidate]:
    out: list[_Candidate] = []
    for image in images:
        files: list[tuple[int | None, bytes]] = []
        if image.file_name and (image_dir / image.file_name).exists():
            files.append((None, (image_dir / image.file_name).read_bytes()))
            files.extend((None, data) for data in extra(image))
        for index, entry in enumerate(image.history or []):
            name = entry.get("file_name")
            if name and name != image.file_name and (image_dir / str(name)).exists():
                files.append((index, (image_dir / str(name)).read_bytes()))
        for version, data in files:
            if (h := dhash(data)) is not None:
                out.append(_Candidate(image.slot_id, version, h))
    return out


# -- captions ----------------------------------------------------------------------------------------------------------


def published_caption(caption: str, credit: str) -> str:
    """The caption the author wrote, without the credit and data note the export adds."""
    text = " ".join(caption.split())
    for suffix in [credit, *DATA_NOTES.values()]:
        suffix = " ".join(suffix.split())
        if suffix and text.lower().endswith(suffix.lower()):
            text = text[: -len(suffix)].rstrip(" ;,—-").rstrip()
    return text


# -- text --------------------------------------------------------------------------------------------------------------


def blocks_of(markdown: str) -> list[str]:
    """Split Markdown into blocks at blank lines, keeping fenced code whole."""
    blocks: list[str] = []
    current: list[str] = []
    fence = ""
    for line in markdown.splitlines():
        stripped = line.strip()
        if fence:
            current.append(line)
            if stripped.startswith(fence):
                fence = ""
            continue
        if m := re.match(r"(`{3,}|~{3,})", stripped):
            fence = m.group(1)
            current.append(line)
            continue
        if not stripped:
            if current:
                blocks.append("\n".join(current).strip("\n"))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current).strip("\n"))
    return [b for b in blocks if b.strip()]


def normalize(block: str) -> str:
    """What a block says, ignoring Markdown marks, list bullets, fence languages and spacing."""
    text = re.sub(r"^(`{3,}|~{3,})[\w+#-]*", r"\1", block.strip(), flags=re.MULTILINE)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", r"\1 \2", text)
    text = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"(\*\*|__|\*|_|~~|`)", "", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("—", "-").replace("–", "-")
    return " ".join(text.split()).lower()


def _words(markdown: str) -> int:
    return len(re.findall(r"[\w'’-]+", PLACEHOLDER_RE.sub(" ", markdown)))


def _changed_words(before: str, after: str) -> int:
    """How many words an edit touched (a one-word fix in a long paragraph is one word, not the paragraph)."""
    a, b = (re.findall(r"[\w'’-]+", normalize(text)) for text in (before, after))
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return sum(max(a2 - a1, b2 - b1) for op, a1, a2, b1, b2 in matcher.get_opcodes() if op != "equal")


# -- the plan ----------------------------------------------------------------------------------------------------------


def plan_sync(
    project: Project,
    images: list[ProjectImage],
    image_dir: Path,
    post: PublishedPost,
    pictures: dict[int, bytes],
    *,
    extra_hashes: Callable[[ProjectImage], list[bytes]] = lambda image: [],
) -> SyncPlan:
    """What syncing would change. ``pictures`` holds the published pictures that could be downloaded, by index;
    ``extra_hashes`` gives other forms a slot's picture was published in (Medium's padded opener)."""
    old_markdown = project.markdown or ""
    old_title, old_subtitle = split_title(old_markdown)
    old_title = old_title or project.title
    figures = figures_for(images, image_dir)
    by_slot = {img.slot_id: img for img in images}
    shown = [f.slot_id for f in shown_figures(strip_title(old_markdown), figures)]
    plan = SyncPlan(markdown=old_markdown, title=old_title, subtitle=old_subtitle, title_changed=False, subtitle_changed=False)

    # Pictures --------------------------------------------------------------------------------------------------------
    order = [int(m.group(1)) for m in IMAGE_TOKEN.finditer(post.body)]
    markers = [int(m.group(1)) for m in MARKER_TOKEN.finditer(post.body)]
    taken: set[str] = set()
    for number in markers:  # never pasted over: the slot stays as it is
        if 1 <= number <= len(shown):
            taken.add(shown[number - 1])
    candidates = [c for c in _candidates(images, image_dir, extra_hashes) if c.slot_id not in taken]
    assigned: dict[int, ImageAction] = {}
    hashes = {i: h for i in order if i in pictures and (h := dhash(pictures[i])) is not None}
    pairs = sorted(
        ((distance(h, c.hash), c.version is not None, i, c) for i, h in hashes.items() for c in candidates),
        key=lambda t: (t[0], t[1]),
    )
    for dist, _, index, cand in pairs:
        if dist > MATCH_DISTANCE:
            break
        if index in assigned or cand.slot_id in taken:
            continue
        assigned[index] = ImageAction("kept" if cand.version is None else "restore", cand.slot_id, published=index, version=cand.version)
        taken.add(cand.slot_id)

    unmatched_slots = [s for s in shown if s not in taken]
    for index in order:
        if index in assigned:
            continue
        if index not in pictures or index not in hashes:
            # Could not download it: take the slot in its place and keep the app's picture.
            if unmatched_slots:
                slot = unmatched_slots.pop(0)
                taken.add(slot)
                note = "The published picture could not be read, so the app's picture stays."
                assigned[index] = ImageAction("kept", slot, published=index, note=note)
                plan.warnings.append(f"Picture {order.index(index) + 1} could not be downloaded; the app keeps its own picture there.")
            continue
        if unmatched_slots:
            slot = unmatched_slots.pop(0)
            taken.add(slot)
            assigned[index] = ImageAction("replace", slot, published=index)
        else:
            assigned[index] = ImageAction("add", "", published=index)

    # Captions and alt text from the story. An empty published caption never wipes the app's (it may just not have
    # been pasted).
    for index, act in assigned.items():
        published = post.images[index]
        act.alt = published.alt.strip()
        raw = " ".join(published.caption.split())
        image, fig = by_slot.get(act.slot_id), figures.get(act.slot_id)
        if not raw or (fig is not None and raw == " ".join(fig.full_caption.split())):
            continue
        new = published_caption(raw, fig.credit if fig is not None else "")
        if image is None or new != (image.caption or "").strip():
            act.caption = new

    # New slot ids for added pictures.
    existing = {img.slot_id for img in images} | set(PLACEHOLDER_RE.findall(old_markdown))
    room = MAX_IMAGES - len(images)
    for index in order:
        act = assigned[index]
        if act.action != "add":
            continue
        if room <= 0:
            plan.warnings.append(f"A post holds at most {MAX_IMAGES} images, so an extra published picture was left out.")
            act.slot_id = ""
            continue
        n = 1
        while f"img{n}" in existing:
            n += 1
        act.slot_id = f"img{n}"
        existing.add(act.slot_id)
        room -= 1

    missing = [s for s in shown if s not in taken]
    plan.images = [assigned[i] for i in order if assigned[i].slot_id]
    for slot in missing:
        if slot in ("hero", "meme"):  # the opening image and closing meme belong to every post
            note = "It is not in the published story, but every post keeps its opening image and closing meme."
            plan.images.append(ImageAction("kept", slot, note=note))
        else:
            plan.images.append(ImageAction("remove", slot))
    plan.images += [ImageAction("kept", shown[n - 1], note="Its marker was never pasted over.") for n in markers if 1 <= n <= len(shown)]

    # Text ------------------------------------------------------------------------------------------------------------
    def to_placeholder(match: re.Match[str]) -> str:
        act = assigned.get(int(match.group(1)))
        return f"{{{{image:{act.slot_id}}}}}" if act and act.slot_id else ""

    def marker_placeholder(match: re.Match[str]) -> str:
        number = int(match.group(1))
        return f"{{{{image:{shown[number - 1]}}}}}" if 1 <= number <= len(shown) else ""

    body = MARKER_TOKEN.sub(marker_placeholder, IMAGE_TOKEN.sub(to_placeholder, post.body))
    old_blocks = blocks_of(strip_title(old_markdown))
    pool: dict[str, list[str]] = {}
    for block in old_blocks:
        pool.setdefault(normalize(block), []).append(block)
    new_blocks: list[str] = []
    for block in blocks_of(body):
        same = pool.get(normalize(block))
        new_blocks.append(same.pop(0) if same else block)

    title = post.title.strip() or old_title
    subtitle = post.subtitle.strip() or old_subtitle
    plan.title, plan.subtitle = title, subtitle
    plan.title_changed = normalize(title) != normalize(old_title)
    plan.subtitle_changed = normalize(subtitle) != normalize(old_subtitle)
    head = [f"# {title}"] + ([f"*{subtitle}*"] if subtitle else [])
    plan.markdown = "\n\n".join(head + new_blocks) + "\n"

    # What changed, block by block (pictures aside).
    def text_only(blocks: list[str]) -> list[str]:
        return [b for b in blocks if not PLACEHOLDER_RE.fullmatch(b.strip())]

    before, after = text_only(old_blocks), text_only(new_blocks)
    matcher = difflib.SequenceMatcher(a=[normalize(b) for b in before], b=[normalize(b) for b in after], autojunk=False)
    changed_words = 0
    for op, a1, a2, b1, b2 in matcher.get_opcodes():
        if op == "equal":
            continue
        olds, news = before[a1:a2], after[b1:b2]
        for i in range(max(len(olds), len(news))):
            change = TextChange(olds[i] if i < len(olds) else "", news[i] if i < len(news) else "")
            plan.changes.append(change)
            changed_words += _changed_words(change.before, change.after)
    plan.words_before, plan.words_after = _words("\n".join(before)), _words("\n".join(after))
    plan.changed_share = round(min(1.0, changed_words / max(plan.words_before, 1)), 3)
    if post.images and not hashes and not markers:
        plan.warnings.append("None of the published pictures could be downloaded, so every picture stays as it is.")
    return plan
