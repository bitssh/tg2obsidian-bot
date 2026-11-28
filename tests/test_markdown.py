from aiogram.types import MessageEntity

from tg2obsidian_bot.markdown import obsidian_markdown


def render(text: str, *entities: MessageEntity) -> str:
    return obsidian_markdown.unparse(text, list(entities))


def test_bold_moves_edge_whitespace_outside_markers():
    assert render("Title \nbody", MessageEntity(type="bold", offset=0, length=7)) == "**Title** \nbody"


def test_utf16_offsets_with_emoji():
    assert render("🔥 Hot", MessageEntity(type="italic", offset=3, length=3)) == "🔥 *Hot*"


def test_code_block_with_language():
    entity = MessageEntity(type="pre", offset=0, length=5, language="py")
    assert render("x = 1", entity) == "```py\nx = 1\n```"


def test_expandable_blockquote_becomes_folded_callout():
    entity = MessageEntity(type="expandable_blockquote", offset=0, length=7)
    assert render("one\ntwo", entity) == "> [!quote]-\n> one\n> two"


def test_markdown_chars_are_not_escaped():
    assert render("a_b *c*") == "a_b *c*"
