"""Read a published post's HTML back into the app's Markdown.

The HTML comes from a copy of a Medium story (the editor or the published page), a Medium RSS item, or any page's
``<article>``. Pictures become ``{{published:N}}`` tokens (``PublishedPost.images[N]``), and a marker line the Medium copy
left unpasted ("[Image 3 of 7: paste it here]") becomes ``{{marker:3}}``. Standard library only: links, emphasis and
code must survive, which a general article extractor drops.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import ClassVar

from inferno_ghostwriter.export.bundle import MARKER_RE

IMAGE_TOKEN = re.compile(r"\{\{published:(\d+)\}\}")
MARKER_TOKEN = re.compile(r"\{\{marker:(\d+)\}\}")


@dataclass
class PublishedImage:
    src: str
    alt: str = ""
    caption: str = ""


@dataclass
class PublishedPost:
    title: str = ""
    subtitle: str = ""
    # Markdown body (no title or subtitle), pictures as ``{{published:N}}`` and unpasted markers as ``{{marker:N}}``.
    body: str = ""
    images: list[PublishedImage] = field(default_factory=list)

    @property
    def words(self) -> int:
        text = IMAGE_TOKEN.sub(" ", MARKER_TOKEN.sub(" ", self.body))
        return len(re.findall(r"[\w'’-]+", text))


# -- a small tree ------------------------------------------------------------------------------------------------------


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

    @property
    def classes(self) -> str:
        """Class names plus a test id (Medium marks its title and subtitle with either)."""
        return f"{self.attrs.get('class', '')} {self.attrs.get('data-testid', '')}".strip()

    def find_all(self, tag: str) -> list[Node]:
        out: list[Node] = []
        for child in self.children:
            if isinstance(child, Node):
                if child.tag == tag:
                    out.append(child)
                out.extend(child.find_all(tag))
        return out

    def first(self, tag: str) -> Node | None:
        found = self.find_all(tag)
        return found[0] if found else None


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_SKIP = {"script", "style", "noscript", "svg", "button", "nav", "footer", "aside", "form", "template", "iframe", "head", "title"}


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {k.lower(): (v or "") for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Node(tag, {k.lower(): (v or "") for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse_tree(html: str) -> Node:
    builder = _TreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


# -- blocks ------------------------------------------------------------------------------------------------------------


@dataclass
class Block:
    kind: str  # heading | paragraph | code | quote | list | image | rule
    text: str = ""
    level: int = 0
    classes: str = ""
    lang: str = ""


_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_BLOCKS = _HEADINGS | {"p", "pre", "blockquote", "ul", "ol", "figure", "img", "hr", "table"}


def _squash(text: str) -> str:
    return re.sub(r"[ \t\r\n ]+", " ", text).strip()


def _best_src(node: Node) -> str:
    """The largest picture an <img>, <source> or <picture> offers."""
    candidates: list[str] = []
    for el in [node, *node.find_all("source"), *node.find_all("img")]:
        srcset = el.attrs.get("srcset", "")
        if srcset:
            candidates.extend(part.strip().split(" ")[0] for part in srcset.split(",") if part.strip())
        src = el.attrs.get("src") or el.attrs.get("data-src") or ""
        if src:
            candidates.append(src)
    best = ""
    best_width = -1
    for url in candidates:
        width = int(m.group(1)) if (m := re.search(r"/(?:max|resize:fit:)(\d+)/", url)) else 0
        if width > best_width or (width == best_width and not best):
            best, best_width = url, width
    return best


class _Converter:
    _BOLD: ClassVar[set[str]] = {"strong", "b"}
    _ITALIC: ClassVar[set[str]] = {"em", "i", "cite"}

    def __init__(self, *, strict: bool = False) -> None:
        self.blocks: list[Block] = []
        self.images: list[PublishedImage] = []
        # A Medium story page marks every body paragraph; then unmarked ones are page chrome (author, read time).
        self.strict = strict

    # inline ---------------------------------------------------------------------------------------------------------

    def inline(self, node: Node | str) -> str:
        if isinstance(node, str):
            return re.sub(r"[ \t\r\n ]+", " ", node)
        tag = node.tag
        if tag in _SKIP:
            return ""
        if tag == "br":
            return "\n"
        inner = "".join(self.inline(c) for c in node.children)
        if tag in self._BOLD or (tag == "span" and "font-weight:700" in node.attrs.get("style", "").replace(" ", "")):
            return _wrap(inner, "**")
        if tag in self._ITALIC:
            return _wrap(inner, "*")
        if tag in ("s", "strike", "del"):
            return _wrap(inner, "~~")
        if tag == "code":
            text = "".join(_text(c) for c in node.children)
            return f"`{text}`" if text.strip() else text
        if tag == "a":
            href = node.attrs.get("href", "")
            label = inner.strip()
            if href.startswith(("http://", "https://", "mailto:")) and label:
                lead, trail = inner[: len(inner) - len(inner.lstrip())], inner[len(inner.rstrip()) :]
                return f"{lead}[{label}]({href}){trail}"
            return inner
        return inner

    def inline_text(self, node: Node) -> str:
        text = "".join(self.inline(c) for c in node.children)
        lines = [_squash(line) for line in text.split("\n")]
        return "\n".join(line for line in lines if line)

    # blocks ---------------------------------------------------------------------------------------------------------

    def walk(self, node: Node, quote: bool = False) -> None:
        for child in node.children:
            if isinstance(child, str):
                continue
            self.block(child, quote)

    def block(self, node: Node, quote: bool = False) -> None:
        tag = node.tag
        if tag in _SKIP or node.attrs.get("aria-hidden") == "true":
            return
        if tag in _HEADINGS:
            text = self.inline_text(node)
            if text:
                self.blocks.append(Block("heading", _strip_bold(text), int(tag[1]), node.classes))
        elif tag == "p":
            if node.find_all("img") and not _squash(_text(node)):
                for img in node.find_all("img"):
                    self.image(img, "")
                return
            if self.strict and not quote and "pw-post-body-paragraph" not in node.classes:
                return
            text = self.inline_text(node)
            if text:
                kind = "quote" if quote or "pullquote" in node.classes or "blockquote" in node.classes else "paragraph"
                self.blocks.append(Block(kind, text, classes=node.classes))
        elif tag == "pre":
            code = _code_text(node).strip("\n")
            if code.strip():
                self.blocks.append(Block("code", code, lang=_code_lang(node)))
        elif tag == "blockquote":
            before = len(self.blocks)
            if any(isinstance(c, Node) and c.tag in _BLOCKS for c in node.children):
                self.walk(node, quote=True)
            else:
                text = self.inline_text(node)
                if text:
                    self.blocks.append(Block("quote", text))
            for block in self.blocks[before:]:
                if block.kind == "paragraph":
                    block.kind = "quote"
        elif tag == "li":
            text = self.inline_text(node)
            if text:
                self.blocks.append(Block("list", f"- {text}"))
        elif tag in ("ul", "ol"):
            self.blocks.append(Block("list", self.list_text(node, 0)))
        elif tag == "figure":
            picture = node.first("img") or node.first("picture")
            caption_node = node.first("figcaption")
            caption = self.inline_text(caption_node) if caption_node else ""
            if picture is not None:
                self.image(node if node.first("picture") else picture, caption, alt=(node.first("img") or picture).attrs.get("alt", ""))
            elif node.first("pre") is not None:
                self.walk(node, quote)
            elif caption:
                self.blocks.append(Block("paragraph", caption))
        elif tag == "img":
            self.image(node, "")
        elif tag == "hr":
            self.blocks.append(Block("rule"))
        elif tag == "table":
            return  # Medium has no tables; elsewhere they stay as they were in the app
        else:
            self.walk(node, quote)

    def image(self, node: Node, caption: str, alt: str = "") -> None:
        src = _best_src(node)
        if not src:
            return
        self.images.append(PublishedImage(src=src, alt=alt or node.attrs.get("alt", ""), caption=_squash(_plain(caption))))
        self.blocks.append(Block("image", str(len(self.images) - 1)))

    def list_text(self, node: Node, depth: int) -> str:
        ordered = node.tag == "ol"
        lines: list[str] = []
        number = 0
        for child in node.children:
            if not isinstance(child, Node) or child.tag != "li":
                continue
            number += 1
            nested = [c for c in child.children if isinstance(c, Node) and c.tag in ("ul", "ol")]
            own = Node("li", child.attrs, [c for c in child.children if c not in nested])
            bullet = f"{number}." if ordered else "-"
            lines.append("   " * depth + f"{bullet} " + self.inline_text(own).replace("\n", " "))
            lines.extend(self.list_text(sub, depth + 1) for sub in nested)
        return "\n".join(lines)


def _text(node: Node | str) -> str:
    if isinstance(node, str):
        return node
    if node.tag == "br":
        return "\n"
    return "".join(_text(c) for c in node.children)


def _code_text(node: Node) -> str:
    text = _text(node).replace(" ", " ")
    return text.replace("\r\n", "\n")


def _code_lang(node: Node) -> str:
    for el in [node, *node.find_all("code")]:
        lang = el.attrs.get("data-code-block-lang") or el.attrs.get("data-lang") or ""
        if lang:
            return lang.lower()
        if m := re.search(r"(?:language|lang)-([\w+#-]+)", el.classes):
            return m.group(1).lower()
    return ""


def _wrap(inner: str, mark: str) -> str:
    stripped = inner.strip()
    if not stripped:
        return inner
    if stripped.startswith(mark) and stripped.endswith(mark):
        return inner  # already marked (nested <b><strong>)
    lead, trail = inner[: len(inner) - len(inner.lstrip())], inner[len(inner.rstrip()) :]
    return f"{lead}{mark}{stripped}{mark}{trail}"


def _strip_bold(text: str) -> str:
    return text[2:-2] if text.startswith("**") and text.endswith("**") and text.count("**") == 2 else text


def _plain(markdown: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", markdown)
    return re.sub(r"(\*\*|\*|~~|`)", "", text)


# -- the post ----------------------------------------------------------------------------------------------------------


def _scope(root: Node) -> Node:
    """The story itself: Medium's editor content, else the first <article>, else everything."""
    for node in _walk_nodes(root):
        if "postArticle-content" in node.classes or node.attrs.get("data-field") == "body":
            return node
    article = root.first("article")
    return article if article is not None else root


def _walk_nodes(node: Node) -> list[Node]:
    out: list[Node] = []
    for child in node.children:
        if isinstance(child, Node):
            out.append(child)
            out.extend(_walk_nodes(child))
    return out


def _is_subtitle(block: Block) -> bool:
    return "subtitle" in block.classes.lower()


def _is_title(block: Block) -> bool:
    classes = block.classes.lower()
    marked = any(name in classes for name in ("graf--title", "post-title", "storytitle"))
    return block.kind == "heading" and not _is_subtitle(block) and marked


def _is_italic_line(text: str) -> bool:
    return bool(re.fullmatch(r"\*[^*].*[^*]\*|\*[^*]\*", text))


def html_to_post(html: str, *, title_hint: str = "") -> PublishedPost:
    """Read a story's HTML. ``title_hint`` is the title known from elsewhere (an RSS item's <title>)."""
    scope = _scope(parse_tree(html))
    converter = _Converter(strict=any("pw-post-body-paragraph" in n.classes for n in _walk_nodes(scope)))
    converter.walk(scope)
    blocks = list(converter.blocks)
    post = PublishedPost(images=converter.images)

    # Title: Medium marks it; else the first heading before any text; else the hint.
    index = next((i for i, b in enumerate(blocks) if _is_title(b)), None)
    if index is None and blocks and blocks[0].kind == "heading":
        index = 0
    hint = _squash(title_hint)
    title_level = 0
    if index is not None and (not hint or _squash(_plain(blocks[index].text)).lower() == hint.lower() or _is_title(blocks[index])):
        post.title = _plain(blocks[index].text)
        title_level = blocks[index].level
        blocks = blocks[index + 1 :]
    else:
        post.title = hint
    # Subtitle: Medium marks it; else a smaller heading or a wholly italic line right under the title.
    if blocks and post.title:
        first = blocks[0]
        smaller = first.kind == "heading" and title_level and first.level > title_level
        if _is_subtitle(first) or smaller:
            post.subtitle = _plain(first.text)
            blocks = blocks[1:]
        elif first.kind == "paragraph" and _is_italic_line(first.text):
            post.subtitle = first.text.strip("*").strip()
            blocks = blocks[1:]

    post.body = _render(blocks)
    return post


def _render(blocks: list[Block]) -> str:
    levels = sorted({b.level for b in blocks if b.kind == "heading"})
    depth = {level: min(2 + i, 4) for i, level in enumerate(levels)}
    parts: list[str] = []
    for block in blocks:
        if block.kind == "heading":
            parts.append("#" * depth[block.level] + " " + _plain(block.text).replace("\n", " "))
        elif block.kind == "paragraph":
            marker = MARKER_RE.fullmatch(_plain(block.text).strip())
            parts.append(f"{{{{marker:{marker.group(1)}}}}}" if marker else block.text)
        elif block.kind == "quote":
            parts.append("\n".join(f"> {line}" for line in block.text.split("\n")))
        elif block.kind == "code":
            parts.append(f"```{block.lang}\n{block.text}\n```")
        elif block.kind == "list":
            parts.append(block.text)
        elif block.kind == "image":
            parts.append(f"{{{{published:{block.text}}}}}")
        elif block.kind == "rule":
            parts.append("---")
    return "\n\n".join(p for p in parts if p.strip()) + "\n"
