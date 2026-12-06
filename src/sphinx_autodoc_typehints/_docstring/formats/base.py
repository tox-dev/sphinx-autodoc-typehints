"""Helpers every docstring style shares, for placing the return type and the default of a parameter."""

from __future__ import annotations

__lazy_modules__ = [
    "inspect",
    "itertools",
    "sphinx.util.inspect",
    f"{__spec__.parent.rsplit('.', 2)[0]}._render",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

import re
from dataclasses import dataclass
from inspect import Parameter
from itertools import pairwise
from re import VERBOSE
from typing import TYPE_CHECKING, Final

from sphinx.util.inspect import object_description

from ..._render import (  # simplint: ignore[private-import-path]  # root API stays unchanged
    value_markup,
)

if TYPE_CHECKING:
    from sphinx.application import Sphinx


@dataclass(frozen=True, slots=True, kw_only=True)
class InsertIndexInfo:
    """Where the return type goes, and which field or block of the docstring sits there."""

    insert_index: int
    found_return: bool = False
    found_rtype: bool = False
    deferred: bool = False


# the marker NumPy and Google docstrings end a type with, `int, optional`
_STATES_OPTIONAL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"""
    (?:^|,)\s*              # the whole type, or its last comma-separated part
    (?:
        \*?optional\*?      # plain, or emphasized by napoleon as *optional*
        |:[\w:]+:`optional` # cross-referenced by numpydoc as :obj:`optional`
    )
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)


def format_default(
    app: Sphinx,
    default: object,  # simplint: ignore[imprecise-annotation]  # a parameter default is any value
    *,
    annotated: bool,
    stated_type: str,
) -> str | None:
    """
    Describe a default the way `typehints_defaults` asks, after a type when `annotated` or on its own.

    `stated_type` is the type the docstring writes, which may already mark the parameter optional.
    """
    if default is Parameter.empty:
        return None
    style = app.config.typehints_defaults
    if style == "optional":
        if _STATES_OPTIONAL_PATTERN.search(stated_type):
            return None
        return ", optional" if annotated else " (optional)"
    formatted = value_markup(object_description(default))
    if style.startswith("braces") if annotated else style == "braces-after":
        return f" (default: {formatted})"
    return f"{', ' if annotated else ''}default: {formatted}"


_LAST_PARAGRAPH_END_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"""
                \s*
                (?:[-*+]|\d+[.)]|\#\.|\.\.)  # a bullet, an enumerator, an auto-numbered item, or an explicit markup
                \s
                """,
    VERBOSE,
)


def last_paragraph_end(lines: list[str], at: int) -> int:
    """
    Return the index of the line ending the last plain paragraph of the description the field at `at` starts.

    A list, a directive such as a note, a literal block, or deeper indented text after it is not a place for the
    default, which would render inside that block.
    """
    blocks: list[list[int]] = [[at]]
    index = at + 1
    while index < len(lines) and (not lines[index].strip() or lines[index][0].isspace()):
        if not lines[index].strip():
            blocks.append([])
        else:
            blocks[-1].append(index)
        index += 1
    blocks = [block for block in blocks if block]
    indent = min((line_indent(lines[line_at]) for block in blocks for line_at in block if line_at != at), default=0)
    end = blocks[0][-1]
    for previous, block in pairwise(blocks):
        first = lines[block[0]]
        if not (
            lines[previous[-1]].endswith("::")
            or line_indent(first) > indent
            or _LAST_PARAGRAPH_END_PATTERN.match(first)
        ):
            end = block[-1]
    return end


def line_indent(line: str) -> int:
    return len(line) - len(line.lstrip())


__all__ = [
    "InsertIndexInfo",
    "format_default",
    "last_paragraph_end",
    "line_indent",
]
