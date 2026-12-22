import re


def slug(name):
    """Lowercase, hyphenated, CSS-class-safe version of a category name."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
