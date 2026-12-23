"""Text helpers for product pages."""
import re


def slugify(title: str) -> str:
    """Turn a title into a URL slug: lowercase words joined by single hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def truncate(text: str, limit: int) -> str:
    """Shorten text to at most limit characters, ending in "..." if anything was cut."""
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."
