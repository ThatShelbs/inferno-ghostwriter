"""Exports warn about images with no alt text of their own, and never fail on it."""

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export.bundle import alt_warning, missing_alt


def test_images_in_the_post_without_alt_are_named_before_publishing() -> None:
    project = Project(persona_id=1, prompt="p", markdown="# T\n\n{{image:hero}}\n\nText.\n\n{{image:img2}}\n\n{{image:img3}}")
    images = [
        ProjectImage(project_id=1, slot_id="hero", kind="hero", file_name="hero.png", alt="A loop of four steps."),
        ProjectImage(project_id=1, slot_id="img2", kind="diagram", file_name="img2.png", alt="  "),
        ProjectImage(project_id=1, slot_id="img3", kind="chart", file_name="", alt=""),  # not drawn: nothing to export
        ProjectImage(project_id=1, slot_id="img9", kind="chart", file_name="img9.png", alt=""),  # not in the post
    ]
    assert missing_alt(project, images) == ["img2"]
    warning = alt_warning(["img2"])
    assert "img2" in warning and "Caption & alt text" in warning
    assert alt_warning([]) == ""
