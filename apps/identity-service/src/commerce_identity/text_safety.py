"""Text that PostgreSQL cannot store, and how to detect or drop it.

A ``text`` or ``varchar`` column cannot hold U+0000, and a Python ``str`` that carries a lone
surrogate (U+D800-U+DFFF) cannot be encoded as UTF-8. Either one reaches the database driver as
an error and ends the request in a 500. Anything else is valid text and is never touched:
accented letters, combining marks, right-to-left scripts and characters outside the Basic
Multilingual Plane (emoji) are single code points and are not surrogates.
"""

import re

_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def has_unstorable_text(value: str) -> bool:
    """True when ``value`` contains U+0000 or a lone surrogate."""
    return _UNSTORABLE.search(value) is not None


def strip_unstorable_text(value: str) -> str:
    """``value`` without U+0000 and lone surrogates; everything else is kept as it is."""
    return _UNSTORABLE.sub("", value)
