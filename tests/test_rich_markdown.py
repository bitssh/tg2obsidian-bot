from aiogram.types import RichMessage

from tg2obsidian_bot.domain import Media
from tg2obsidian_bot.rich_markdown import rich_message_to_markdown


def render(*blocks: dict) -> str:
    return rich_message_to_markdown(RichMessage.model_validate({"blocks": list(blocks)})).text


def paragraph(text) -> dict:
    return {"type": "paragraph", "text": text}


def test_heading_and_formatted_paragraph():
    text = [
        {"type": "bold", "text": "Bold "},
        {"type": "italic", "text": ["it", {"type": "code", "text": "x"}]},
        " and ",
        {"type": "url", "text": "a link", "url": "https://example.com/a_(b)"},
        {"type": "custom_emoji", "custom_emoji_id": "1", "alternative_text": "🔥"},
    ]
    result = render({"type": "heading", "text": "Title", "size": 2}, paragraph(text))
    assert result == "## Title\n\n**Bold** *it`x`* and [a link](https://example.com/a_(b%29)🔥"


def test_lists_with_nesting_and_checkboxes():
    nested = {"type": "list", "items": [{"label": "•", "blocks": [paragraph("inner")]}]}
    result = render(
        {
            "type": "list",
            "items": [
                {"label": "1.", "value": 1, "type": "1", "blocks": [paragraph("one"), nested]},
                {"label": "2.", "value": 2, "type": "1", "blocks": [paragraph("two")]},
            ],
        },
        {
            "type": "list",
            "items": [{"label": "", "has_checkbox": True, "is_checked": True, "blocks": [paragraph("done")]}],
        },
    )
    assert result == "1. one\n   - inner\n2. two\n\n- [x] done"


def test_quotes_code_and_divider():
    result = render(
        {"type": "blockquote", "blocks": [paragraph("said")], "credit": "Ann"},
        {"type": "pre", "text": "x = 1", "language": "py"},
        {"type": "divider"},
        {"type": "expandable_blockquote", "blocks": [paragraph("hidden")]},
    )
    assert result == "> said\n> \n> — Ann\n\n```py\nx = 1\n```\n\n---\n\n> [!quote]-\n> hidden"


def test_table_uses_first_row_as_header():
    def cell(text, **extra):
        return {"align": "left", "valign": "top", "text": text, **extra}

    result = render(
        {
            "type": "table",
            "cells": [
                [cell("Name", is_header=True), cell("Price", align="right")],
                [cell("a|b"), cell("10")],
                [cell("total", colspan=2)],
            ],
        }
    )
    assert result == "| Name | Price |\n| --- | ---: |\n| a\\|b | 10 |\n| total |  |"


def test_photos_and_videos_become_post_media():
    photo = [
        {"file_id": "small", "file_unique_id": "s", "width": 90, "height": 60},
        {"file_id": "large", "file_unique_id": "l", "width": 1280, "height": 853, "file_size": 900},
    ]
    video = {"file_id": "v", "file_unique_id": "v", "width": 1, "height": 1, "duration": 3, "mime_type": "video/mp4"}
    message = RichMessage.model_validate(
        {
            "blocks": [
                paragraph("Intro"),
                {
                    "type": "collage",
                    "blocks": [{"type": "photo", "photo": photo}, {"type": "video", "video": video}],
                    "caption": {"text": "Our trip"},
                },
            ]
        }
    )
    post = rich_message_to_markdown(message)
    assert post.text == "Intro\n\nOur trip"
    assert post.media == [
        Media("photo", "large", "image/jpeg", 900),
        Media("video", "v", "video/mp4", None, 3, None),
    ]


def test_details_become_a_folded_callout():
    result = render({"type": "details", "summary": "More", "blocks": [paragraph("a"), paragraph("b")]})
    assert result == "> [!note]- More\n> a\n> \n> b"
