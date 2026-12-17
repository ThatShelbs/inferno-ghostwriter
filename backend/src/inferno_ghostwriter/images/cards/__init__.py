"""Code, terminal and prompt cards: the post's own code, shell session or LLM prompt drawn as a polished window.

Claude picks the block, the lines, the highlights and the callouts (``CardDesign``, ``prompts/image_card.md`` via
``card_prompt``); ``problems`` proves every line is the post's own before ``render_card`` draws it in the post's
scheme. ``from_block`` makes a plain card from a code block with no model call.
"""

from inferno_ghostwriter.images.cards.check import card_kind, from_block, looks_like_prompt, problems, prompt_blocks
from inferno_ghostwriter.images.cards.design import blocks_menu, card_prompt, demo_payload, nearby_blocks
from inferno_ghostwriter.images.cards.render import CardLayout, Row, canvas_size, card_svg, layout_card, render_card
from inferno_ghostwriter.images.cards.samples import SAMPLE_POST, SAMPLES, sample
from inferno_ghostwriter.images.cards.specs import CardCallout, CardDesign, CardSpec, PromptBlock

__all__ = [
    "SAMPLES",
    "SAMPLE_POST",
    "CardCallout",
    "CardDesign",
    "CardLayout",
    "CardSpec",
    "PromptBlock",
    "Row",
    "blocks_menu",
    "canvas_size",
    "card_kind",
    "card_prompt",
    "card_svg",
    "demo_payload",
    "from_block",
    "layout_card",
    "looks_like_prompt",
    "nearby_blocks",
    "problems",
    "prompt_blocks",
    "render_card",
    "sample",
]
