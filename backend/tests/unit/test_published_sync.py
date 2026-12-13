"""Matching a published story to its post: text keeps the app's Markdown where it reads the same, and pictures are
matched by hash (kept, an earlier version restored, a new one replacing, an extra added, a missing one removed)."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.published.html_md import PublishedImage, PublishedPost
from inferno_ghostwriter.published.sync import dhash, distance, normalize, plan_sync, published_caption


def picture(seed: int, size: tuple[int, int] = (800, 450)) -> Image.Image:
    """A picture with structure (a solid colour would hash like any other)."""
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    w, h = size
    for i in range(6):
        x = ((seed * 97 + i * 131) % 9) * w // 10
        y = ((seed * 53 + i * 71) % 7) * h // 8
        draw.rectangle((x, y, x + w // 5, y + h // 4), fill=((seed * 40 + i * 30) % 256, (i * 60) % 256, (seed * 90) % 256))
    return img


def png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def jpeg_resized(img: Image.Image) -> bytes:
    """What Medium serves: re-encoded and resized."""
    out = io.BytesIO()
    img.resize((700, round(700 * img.height / img.width))).save(out, format="JPEG", quality=80)
    return out.getvalue()


MARKDOWN = """# Pie Charts Are Lame

*A short roast.*

{{image:hero}}

Pie charts are _everywhere_.

## Why they fail

Angles are hard.

{{image:img1}}

```python
import pandas as pd
```

{{image:img2}}

Bars win.

{{image:meme}}
"""


def setup(tmp_path: Path) -> tuple[Project, list[ProjectImage], dict[str, Image.Image]]:
    pics = {slot: picture(i) for i, slot in enumerate(["hero", "img1", "img2", "meme", "old1"])}
    for slot, img in pics.items():
        (tmp_path / f"{slot}.png").write_bytes(png(img))
    images = [
        ProjectImage(
            project_id=1,
            slot_id=slot,
            kind=kind,
            position=i,
            file_name=f"{slot}.png",
            caption=caption,
            credit="Author: Test Writer",
            width=800,
            height=450,
            history=[{"file_name": "old1.png"}, {"file_name": "img1.png"}] if slot == "img1" else [],
            data_origin="illustrative" if kind == "chart" else "",
            status="ready",
        )
        for i, (slot, kind, caption) in enumerate(
            [("hero", "hero", "The opener"), ("img1", "chart", "Slices"), ("img2", "diagram", "Flow"), ("meme", "meme", "")]
        )
    ]
    return Project(id=1, persona_id=1, title="Pie Charts Are Lame", markdown=MARKDOWN), images, pics


def test_hash_survives_reencoding_and_tells_pictures_apart() -> None:
    a, b = picture(1), picture(2)
    ha, hb, ha2 = dhash(png(a)), dhash(png(b)), dhash(jpeg_resized(a))
    assert ha is not None and hb is not None and ha2 is not None
    assert distance(ha, ha2) <= 4 and distance(ha, hb) > 10
    assert dhash(b"not a picture") is None


def test_captions_lose_the_credit_and_data_note() -> None:
    assert published_caption("Slices, sliced. Illustrative data; Author: Test Writer", "Author: Test Writer") == "Slices, sliced."
    assert published_caption("Just words", "Author: Test Writer") == "Just words"
    assert normalize("- Pie charts are _everywhere_.") == normalize("Pie charts are *everywhere*.")
    assert normalize("```python\nx = 1\n```") == normalize("```\nx = 1\n```")


def test_unchanged_story_changes_nothing(tmp_path: Path) -> None:
    project, images, pics = setup(tmp_path)
    post = PublishedPost(
        title="Pie Charts Are Lame",
        subtitle="A short roast.",
        body=(
            "{{published:0}}\n\nPie charts are *everywhere*.\n\n## Why they fail\n\nAngles are hard.\n\n{{published:1}}\n\n"
            "```\nimport pandas as pd\n```\n\n{{published:2}}\n\nBars win.\n\n{{published:3}}\n"
        ),
        images=[
            PublishedImage("a", caption="The opener; Author: Test Writer"),
            PublishedImage("b", caption="Slices. Illustrative data; Author: Test Writer"),
            PublishedImage("c", caption="Flow; Author: Test Writer"),
            PublishedImage("d", caption="Author: Test Writer"),
        ],
    )
    pictures = {i: jpeg_resized(pics[s]) for i, s in enumerate(["hero", "img1", "img2", "meme"])}
    plan = plan_sync(project, images, tmp_path, post, pictures)
    assert plan.unchanged, (plan.changes, plan.images)
    # The app's own Markdown is kept where the story reads the same (emphasis style, fence language).
    assert plan.markdown == MARKDOWN


def test_edits_swaps_and_removals(tmp_path: Path) -> None:
    project, images, pics = setup(tmp_path)
    new_picture, extra = picture(7), picture(8)
    post = PublishedPost(
        title="Pie Charts Are Still Lame",
        subtitle="A short roast.",
        body=(
            "{{published:0}}\n\nPie charts are *everywhere*.\n\n## Why they fail\n\nAngles are very hard to read.\n\n"
            "{{published:1}}\n\n```\nimport pandas as pd\n```\n\n{{published:2}}\n\nBars win.\n\n{{published:3}}\n\n{{published:4}}\n"
        ),
        images=[
            PublishedImage("a", caption="The opener; Author: Test Writer"),
            PublishedImage("b", caption="Older slices. Illustrative data; Author: Test Writer"),  # an earlier version
            PublishedImage("c", alt="A new flow", caption="A better flow; Author: Test Writer"),  # a new picture
            PublishedImage("d"),  # the meme
            PublishedImage("e", caption="An extra"),  # an extra picture
        ],
    )
    pictures = {
        0: jpeg_resized(pics["hero"]),
        1: jpeg_resized(pics["old1"]),
        2: jpeg_resized(new_picture),
        3: jpeg_resized(pics["meme"]),
        4: jpeg_resized(extra),
    }
    plan = plan_sync(project, images, tmp_path, post, pictures)
    actions = {(a.action, a.slot_id) for a in plan.images}
    assert ("kept", "hero") in actions and ("kept", "meme") in actions
    restore = next(a for a in plan.images if a.action == "restore")
    assert restore.slot_id == "img1" and restore.version == 0 and restore.caption == "Older slices."
    replace = next(a for a in plan.images if a.action == "replace")
    assert replace.slot_id == "img2" and replace.published == 2 and replace.alt == "A new flow" and replace.caption == "A better flow"
    add = next(a for a in plan.images if a.action == "add")
    assert add.slot_id == "img3" and add.caption == "An extra"
    assert plan.title_changed and not plan.subtitle_changed
    assert [(c.before, c.after) for c in plan.changes] == [("Angles are hard.", "Angles are very hard to read.")]
    assert plan.markdown.startswith("# Pie Charts Are Still Lame\n\n*A short roast.*\n\n{{image:hero}}\n\nPie charts are _everywhere_.")
    assert "```python\nimport pandas as pd\n```" in plan.markdown and plan.markdown.rstrip().endswith("{{image:img3}}")
    assert 0 < plan.changed_share < 0.5


def test_removed_picture_markers_and_unreadable_pictures(tmp_path: Path) -> None:
    project, images, pics = setup(tmp_path)
    post = PublishedPost(
        title="Pie Charts Are Lame",
        subtitle="",
        # The opener never pasted (its marker is still there), img1's picture could not be downloaded, img2 is gone.
        body="{{marker:1}}\n\nPie charts are everywhere.\n\nAngles are hard.\n\n{{published:0}}\n\nBars win.\n\n{{published:1}}\n",
        images=[PublishedImage("b"), PublishedImage("d")],
    )
    plan = plan_sync(project, images, tmp_path, post, {1: jpeg_resized(pics["meme"])})
    by_slot = {a.slot_id: a for a in plan.images}
    assert by_slot["hero"].action == "kept" and "marker" in by_slot["hero"].note
    assert by_slot["img1"].action == "kept" and by_slot["img1"].published == 0 and plan.warnings
    assert by_slot["img2"].action == "remove" and by_slot["meme"].action == "kept"
    assert "{{image:hero}}" in plan.markdown and "{{image:img2}}" not in plan.markdown
    # No published subtitle: the app keeps its own.
    assert plan.subtitle == "A short roast." and not plan.subtitle_changed
    # The heading and the code block were deleted on Medium.
    assert any(c.before == "## Why they fail" and not c.after for c in plan.changes)
