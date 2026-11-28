from datetime import datetime

from aiogram.utils.text_decorations import TextDecoration


def _wrap(value: str, marker: str) -> str:
    # Telegram entities often include edge whitespace; "** text**" is not bold in Markdown.
    stripped = value.strip()
    if not stripped:
        return value
    start = value.index(stripped)
    return f"{value[:start]}{marker}{stripped}{marker}{value[start + len(stripped) :]}"


def _quote_lines(value: str, header: str = "") -> str:
    body, newline = (value[:-1], "\n") if value.endswith("\n") else (value, "")
    lines = [header] if header else []
    lines += [f"> {line}" for line in body.split("\n")]
    return "\n".join(lines) + newline


class ObsidianMarkdown(TextDecoration):
    def link(self, value: str, link: str) -> str:
        return f"[{value}]({link.replace(')', '%29')})"

    def bold(self, value: str) -> str:
        return _wrap(value, "**")

    def italic(self, value: str) -> str:
        return _wrap(value, "*")

    def strikethrough(self, value: str) -> str:
        return _wrap(value, "~~")

    def underline(self, value: str) -> str:
        return f"<u>{value}</u>"

    def spoiler(self, value: str) -> str:
        return value

    def code(self, value: str) -> str:
        return f"`{value}`"

    def pre(self, value: str) -> str:
        return f"```\n{value}\n```"

    def pre_language(self, value: str, language: str) -> str:
        return f"```{language}\n{value}\n```"

    def blockquote(self, value: str) -> str:
        return _quote_lines(value)

    def expandable_blockquote(self, value: str) -> str:
        return _quote_lines(value, header="> [!quote]-")

    def custom_emoji(self, value: str, custom_emoji_id: str) -> str:
        return value

    def date_time(self, value: str, unix_time: int | datetime, date_time_format: str | None = None) -> str:
        return value

    def quote(self, value: str) -> str:
        return value


obsidian_markdown = ObsidianMarkdown()
