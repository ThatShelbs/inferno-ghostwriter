import io

import pytest
from PIL import Image

from inferno_ghostwriter.images import raster


def _png(w: int, h: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), "#f98e09").save(out, format="PNG")
    return out.getvalue()


@pytest.mark.parametrize("size", [(1536, 1024), (1024, 1024), (1024, 1536)])
def test_normalize_keeps_gpts_own_shape(size: tuple[int, int]) -> None:
    png, width, height = raster.normalize(_png(*size))
    assert (width, height) == size
    assert Image.open(io.BytesIO(png)).size == size


def test_aspect_names_the_closest_gpt_shape() -> None:
    assert raster.aspect(1600, 900) == "3:2 landscape"
    assert raster.aspect(768, 768) == "1:1 square"
    assert raster.aspect(900, 1600) == "2:3 portrait"
