"""flow_map: one source branching again and again into many ends, as glowing ribbons: a pipeline, a river delta of work."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from inferno_ghostwriter.images.art.canvas import Svg, backdrop, band, clamp, cubic, f, lerp, palette_for
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


@dataclass
class _Node:
    level: int
    branch: int = 0  # which first-level branch it belongs to (its colour)
    kids: list[_Node] = field(default_factory=list)
    x: float = 0.0
    y: float = 0.0
    weight: int = 1


def flow_map(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    mid = (top + bottom) / 2
    first = max(2, min(6, params.inputs or rng.choice((2, 3, 3, 4))))
    levels = 3 if first >= 4 else rng.choice((3, 4))
    backdrop(svg, pal, cx=lerp(0.2, 0.8, params.focus), cy=0.5, tint=0.34 if pal.dark else 0.1, tint_t=0.35)

    # grow the tree: the root splits into ``inputs`` branches, each of which keeps splitting
    root = _Node(0)
    frontier = [root]
    for level in range(1, levels + 1):
        nxt = []
        for node in frontier:
            n = first if level == 1 else rng.choice((1, 2, 2, 3) if level < levels else (2, 2, 3))
            for b in range(n):
                kid = _Node(level, b if level == 1 else node.branch)
                node.kids.append(kid)
                nxt.append(kid)
        frontier = nxt
    leaves = frontier
    if params.outputs and len(leaves) > params.outputs >= first:
        # trim to the asked-for number of ends, keeping every branch alive
        while len(leaves) > params.outputs:
            parents = [p for p in _walk(root) if len(p.kids) > 1 and all(not k.kids for k in p.kids)]
            if not parents:
                break
            victim = rng.choice(parents)
            leaves.remove(victim.kids.pop())

    def weigh(node: _Node) -> int:
        node.weight = sum(weigh(k) for k in node.kids) if node.kids else 1
        return node.weight

    weigh(root)
    # x: the levels across the frame, the first split pulled toward the focus; y: leaves evenly down the band
    x_first = width * lerp(0.2, 0.5, params.focus)
    xs = [width * 0.05, x_first] + [lerp(x_first, width * 0.95, k / (levels - 1)) for k in range(1, levels)]
    order = _leaves(root)
    pad = (bottom - top) * 0.04
    for i, leaf in enumerate(order):
        leaf.y = lerp(top + pad, bottom - pad, (i + 0.5) / len(order)) + rng.uniform(-1, 1) * 14 * params.energy

    def place(node: _Node) -> float:
        node.x = xs[node.level] + (rng.uniform(-26, 26) * params.energy if 0 < node.level < levels else 0.0)
        if node.kids:
            ys = [place(k) for k in node.kids]
            node.y = sum(y * k.weight for y, k in zip(ys, node.kids, strict=True)) / node.weight
        return node.y

    place(root)
    root.y = mid
    unit = min(18.0, (bottom - top) * 0.62 / max(1, root.weight))

    # the accent: one path from the source to one end, the route that matters
    hot: set[int] = set()
    if params.accent >= 0.05:
        node = root
        while node.kids:
            node = rng.choice(node.kids)
            hot.add(id(node))

    ribbons: list[str] = []
    threads: list[str] = []
    motes: list[str] = []
    lit: list[str] = []
    joints: list[str] = []
    for node in _walk(root):
        color = pal.glow() if node.level == 0 else pal.series(node.branch, first)
        r = min(20.0, max(5.0, unit * node.weight * 0.34))
        is_hot = id(node) in hot or (node is root and hot)
        ring = pal.accent() if is_hot else color
        joints.append(
            f'<circle cx="{f(node.x)}" cy="{f(node.y)}" r="{f(r + 7)}" fill="none" stroke="{ring}" stroke-width="1.6" opacity="0.7"/>'
        )
        joints.append(f'<circle cx="{f(node.x)}" cy="{f(node.y)}" r="{f(r)}" fill="{pal.core() if is_hot and node.level else color}"/>')
        offset = -node.weight / 2
        for kid in node.kids:
            w = unit * kid.weight
            y_from = node.y + (offset + kid.weight / 2) * unit
            offset += kid.weight
            kc = pal.series(kid.branch, first)
            p0, p3 = (node.x, y_from), (kid.x, kid.y)
            bend = lerp(0.42, 0.62, rng.random())
            p1, p2 = (lerp(p0[0], p3[0], bend), p0[1]), (lerp(p0[0], p3[0], 1 - bend), p3[1])
            d = f"M{f(p0[0])},{f(p0[1])}C{f(p1[0])},{f(p1[1])} {f(p2[0])},{f(p2[1])} {f(p3[0])},{f(p3[1])}"
            ribbons.append(
                f'<path d="{d}" fill="none" stroke="{kc}" stroke-width="{f(max(3.0, w * 0.9))}" '
                f'stroke-opacity="{0.4 if pal.dark else 0.34:.2f}"/>'
            )
            for _ in range(max(2, int(kid.weight * lerp(1.2, 3.0, params.density)))):
                dy = rng.uniform(-0.42, 0.42) * w
                dd = f"M{f(p0[0])},{f(p0[1] + dy)}C{f(p1[0])},{f(p1[1] + dy)} {f(p2[0])},{f(p2[1] + dy)} {f(p3[0])},{f(p3[1] + dy)}"
                tone = pal.tone(rng.uniform(0.75, 1.0)) if rng.random() < 0.25 else kc
                threads.append(
                    f'<path d="{dd}" fill="none" stroke="{tone}" stroke-width="{f(rng.uniform(0.7, 1.8))}" '
                    f'stroke-opacity="{rng.uniform(0.5, 0.95):.2f}"/>'
                )
            for _ in range(int(kid.weight * lerp(3, 9, params.density))):
                t = rng.random()
                x, y = cubic(p0, p1, p2, p3, t)
                motes.append(
                    f'<circle cx="{f(x)}" cy="{f(y + rng.uniform(-0.45, 0.45) * w)}" r="{f(rng.uniform(1.4, 3.6))}" '
                    f'fill="{pal.tone(1.0)}" opacity="{rng.uniform(0.5, 1.0):.2f}"/>'
                )
            if id(kid) in hot:
                lit.append(
                    f'<path d="{d}" fill="none" stroke="{pal.accent()}" '
                    f'stroke-width="{f(lerp(3.0, 6.5, params.accent))}" stroke-linecap="round"/>'
                )
                lit.append(f'<path d="{d}" fill="none" stroke="{pal.core()}" stroke-width="1.4" stroke-opacity="0.9"/>')
        if not node.kids:
            # every end trails off to the right edge as a dotted tail
            x = node.x + r + 12
            while x < width + 10:
                seg = rng.uniform(4, 22)
                fade = clamp(1 - (x - node.x) / max(1.0, width - node.x))
                (lit if id(node) in hot else joints).append(
                    f'<rect x="{f(x)}" y="{f(node.y - 1.5)}" width="{f(seg)}" height="3" rx="1.5" '
                    f'fill="{pal.accent() if id(node) in hot else color}" opacity="{0.15 + 0.8 * fade:.2f}"/>'
                )
                x += seg + rng.uniform(5, 16)
    # the source: a dashed stream arriving from the left edge
    x = 0.0
    while x < root.x - 14:
        seg = rng.uniform(6, 30)
        joints.append(
            f'<rect x="{f(x)}" y="{f(root.y - 2.5)}" width="{f(seg)}" height="5" rx="2.5" '
            f'fill="{pal.glow()}" opacity="{lerp(0.15, 0.95, x / root.x):.2f}"/>'
        )
        x += seg + rng.uniform(4, 16)

    svg.group(ribbons, filter_id=svg.blur(1.2))
    svg.group(threads, filter_id=svg.glow(1.6, strength=0.8))
    svg.group(motes, filter_id=svg.glow(2.2, strength=1.1))
    svg.group(joints, filter_id=svg.glow(3.0, strength=1.2))
    svg.group(lit, filter_id=svg.glow(4.0, strength=lerp(1.0, 1.9, params.accent)))
    return svg.render()


def _walk(node: _Node) -> list[_Node]:
    out = [node]
    for kid in node.kids:
        out += _walk(kid)
    return out


def _leaves(node: _Node) -> list[_Node]:
    return [n for n in _walk(node) if not n.kids]
