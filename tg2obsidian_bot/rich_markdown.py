"""Telegram rich messages (long posts made in the Rich Text Editor) -> Obsidian Markdown.

A rich message is a tree of blocks (paragraphs, headings, lists, tables, media...) holding rich text,
instead of plain text with entities. Photos and videos are collected as the post's media,
which the plugin shows above the text, like for an ordinary post.
"""

from dataclasses import dataclass, field

from aiogram.types import (
    RichBlockAnchor,
    RichBlockAnimation,
    RichBlockAudio,
    RichBlockBlockQuotation,
    RichBlockButtons,
    RichBlockCaption,
    RichBlockCollage,
    RichBlockDetails,
    RichBlockDivider,
    RichBlockDocument,
    RichBlockExpandableBlockQuotation,
    RichBlockFooter,
    RichBlockList,
    RichBlockListItem,
    RichBlockMap,
    RichBlockMathematicalExpression,
    RichBlockParagraph,
    RichBlockPhoto,
    RichBlockPreformatted,
    RichBlockPullQuotation,
    RichBlockSectionHeading,
    RichBlockSlideshow,
    RichBlockTable,
    RichBlockTableCell,
    RichBlockThinking,
    RichBlockVideo,
    RichBlockVoiceNote,
    RichMessage,
    RichMessageButton,
    RichTextAnchor,
    RichTextBold,
    RichTextButton,
    RichTextCode,
    RichTextCustomEmoji,
    RichTextEmailAddress,
    RichTextItalic,
    RichTextMarked,
    RichTextMathematicalExpression,
    RichTextStrikethrough,
    RichTextSubscript,
    RichTextSuperscript,
    RichTextTextMention,
    RichTextUnderline,
    RichTextUrl,
)

from tg2obsidian_bot.domain import Media
from tg2obsidian_bot.markdown import quote_lines, wrap
from tg2obsidian_bot.telegram_media import photo_media, video_media


@dataclass
class RichPost:
    text: str
    media: list[Media] = field(default_factory=list)


def rich_message_to_markdown(message: RichMessage) -> RichPost:
    post = RichPost("")
    post.text = _blocks(message.blocks, post.media)
    return post


def _blocks(blocks: list, media: list[Media]) -> str:
    rendered = (_block(block, media) for block in blocks)
    return "\n\n".join(text for text in rendered if text)


def _block(block: object, media: list[Media]) -> str:
    match block:
        case RichBlockParagraph(text=text) | RichBlockFooter(text=text):
            return _text(text)
        case RichBlockSectionHeading(text=text, size=size):
            return f"{'#' * min(max(size, 1), 6)} {_plain(text)}"
        case RichBlockPreformatted(text=text, language=language):
            return f"```{language or ''}\n{_plain(text)}\n```"
        case RichBlockDivider():
            return "---"
        case RichBlockMathematicalExpression(expression=expression):
            return f"$$\n{expression}\n$$"
        case RichBlockList(items=items):
            return "\n".join(_list_item(item, media) for item in items)
        case RichBlockBlockQuotation(blocks=blocks, credit=credit):
            return quote_lines(_with_credit(_blocks(blocks, media), credit))
        case RichBlockExpandableBlockQuotation(blocks=blocks, credit=credit, text=text):
            body = _blocks(blocks, media) or _text(text)
            return quote_lines(_with_credit(body, credit), header="> [!quote]-")
        case RichBlockPullQuotation(text=text, credit=credit):
            return quote_lines(_with_credit(_text(text), credit))
        case RichBlockDetails(summary=summary, blocks=blocks, is_open=is_open):
            fold = "+" if is_open else "-"
            return quote_lines(_blocks(blocks, media), header=f"> [!note]{fold} {_plain(summary)}")
        case RichBlockTable(cells=cells, caption=caption):
            return "\n\n".join(filter(None, [_table(cells), _text(caption)]))
        case RichBlockCollage(blocks=blocks, caption=caption) | RichBlockSlideshow(blocks=blocks, caption=caption):
            return "\n\n".join(filter(None, [_blocks(blocks, media), _caption(caption)]))
        case RichBlockPhoto(photo=photo, caption=caption):
            media.append(photo_media(photo))
            return _caption(caption)
        case RichBlockVideo(video=video, caption=caption):
            media.append(video_media("video", video))
            return _caption(caption)
        case RichBlockAnimation(animation=animation, caption=caption):
            media.append(video_media("animation", animation))
            return _caption(caption)
        case RichBlockAudio(audio=audio, caption=caption):
            name = " – ".join(filter(None, [audio.performer, audio.title])) or audio.file_name or "Audio"
            return _attachment(f"🎵 {name}", caption)
        case RichBlockDocument(document=document, caption=caption):
            return _attachment(f"📎 {document.file_name or 'File'}", caption)
        case RichBlockVoiceNote(caption=caption):
            return _attachment("🎤 Voice message", caption)
        case RichBlockMap(location=location, zoom=zoom, caption=caption):
            lat, lon = location.latitude, location.longitude
            url = f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map={zoom}/{lat}/{lon}"
            return "\n\n".join(filter(None, [f"📍 [Map]({url})", _caption(caption)]))
        case RichBlockButtons(buttons=buttons):
            return " · ".join(filter(None, (_button(button) for button in buttons)))
        case RichBlockThinking(text=text):
            return wrap(_plain(text), "*")
        case RichBlockAnchor():
            return ""
    # Block types newer than this code: keep whatever text they carry rather than dropping the post.
    text = getattr(block, "text", None)
    return _text(text) if text is not None else ""


def _list_item(item: RichBlockListItem, media: list[Media]) -> str:
    if item.has_checkbox:
        marker = "- [x]" if item.is_checked else "- [ ]"
    elif item.value is not None:
        marker = f"{item.value}."
    else:
        marker = "-"
    # A blank line inside an item would make the whole list loose; Obsidian breaks lines on single newlines.
    body = "\n".join(filter(None, (_block(block, media) for block in item.blocks)))
    # Continuation lines and nested lists are indented under the item's text.
    indent = " " * (len(marker) + 1)
    lines = body.split("\n")
    rest = [f"{indent}{line}" if line else "" for line in lines[1:]]
    return "\n".join([f"{marker} {lines[0]}".rstrip(), *rest])


def _table(rows: list[list[RichBlockTableCell]]) -> str:
    if not rows:
        return ""
    lines = [_row(row) for row in rows]
    width = max(len(line) for line in lines)
    lines = [line + [""] * (width - len(line)) for line in lines]
    aligns = [_align(cell.align) for cell in rows[0] for _ in range(cell.colspan or 1)]
    aligns += ["---"] * (width - len(aligns))
    # Markdown tables need a header row; Telegram tables may not have one, so the first row serves.
    table = ["| " + " | ".join(lines[0]) + " |", "| " + " | ".join(aligns) + " |"]
    table += ["| " + " | ".join(line) + " |" for line in lines[1:]]
    return "\n".join(table)


def _row(row: list[RichBlockTableCell]) -> list[str]:
    cells: list[str] = []
    for cell in row:
        text = _text(cell.text).replace("|", "\\|").replace("\n", "<br>")
        cells += [text] + [""] * ((cell.colspan or 1) - 1)
    return cells


def _align(align: str) -> str:
    return {"center": ":---:", "right": "---:"}.get(align, "---")


def _with_credit(body: str, credit: object) -> str:
    return f"{body}\n\n— {_text(credit)}" if credit else body


def _caption(caption: RichBlockCaption | None) -> str:
    if caption is None:
        return ""
    return _with_credit(_text(caption.text), caption.credit)


def _attachment(name: str, caption: RichBlockCaption | None) -> str:
    return "\n\n".join(filter(None, [wrap(name, "*"), _caption(caption)]))


def _button(button: RichMessageButton) -> str:
    text = _plain(button.text)
    return f"[{text}]({button.url})" if button.url else text


def _text(text: object) -> str:
    """Rich text with its formatting as Markdown."""
    match text:
        case None:
            return ""
        case str():
            return text
        case list():
            return "".join(_text(part) for part in text)
        case RichTextBold(text=inner):
            return wrap(_text(inner), "**")
        case RichTextItalic(text=inner):
            return wrap(_text(inner), "*")
        case RichTextStrikethrough(text=inner):
            return wrap(_text(inner), "~~")
        case RichTextMarked(text=inner):
            return wrap(_text(inner), "==")
        case RichTextUnderline(text=inner):
            return f"<u>{_text(inner)}</u>"
        case RichTextSubscript(text=inner):
            return f"<sub>{_text(inner)}</sub>"
        case RichTextSuperscript(text=inner):
            return f"<sup>{_text(inner)}</sup>"
        case RichTextCode(text=inner):
            return f"`{_plain(inner)}`"
        case RichTextUrl(text=inner, url=url):
            return f"[{_text(inner)}]({url.replace(')', '%29')})"
        case RichTextEmailAddress(text=inner, email_address=address):
            return f"[{_text(inner)}](mailto:{address})"
        case RichTextTextMention(text=inner, user=user):
            return f"[{_text(inner)}](tg://user?id={user.id})"
        case RichTextMathematicalExpression(expression=expression):
            return f"${expression}$"
        case RichTextCustomEmoji(alternative_text=alternative):
            return alternative
        case RichTextButton(button=button):
            return _button(button)
        case RichTextAnchor():
            return ""
    # Spoilers, mentions, hashtags, anchor links, references and the like: the text alone reads fine.
    return _text(getattr(text, "text", None))


def _plain(text: object) -> str:
    """Rich text without formatting, for places Markdown can't format: code, headings, callout titles."""
    match text:
        case None:
            return ""
        case str():
            return text
        case list():
            return "".join(_plain(part) for part in text)
        case RichTextCustomEmoji(alternative_text=alternative):
            return alternative
        case RichTextMathematicalExpression(expression=expression):
            return expression
        case RichTextButton(button=button):
            return _plain(button.text)
    return _plain(getattr(text, "text", None))
