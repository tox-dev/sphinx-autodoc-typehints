"""Writes signature text, escapes backslashes for the directive, and spots a signature the reader wrote by hand."""

from __future__ import annotations

__lazy_modules__ = [
    "inspect",
    "re",
    "sphinx",
    "sphinx.domains.python",
    "sphinx.util.inspect",
    "sphinx_autodoc_typehints._private_imports",
    f"{__spec__.parent.rsplit('.', 1)[0]}._render",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

import re  # a from-import of compile would shadow the builtin
from inspect import Parameter
from typing import TYPE_CHECKING, Final

from sphinx import addnodes
from sphinx.domains.python import py_sig_re
from sphinx.util.inspect import signature_from_str

from sphinx_autodoc_typehints._private_imports import (  # simplint: ignore[private-import-path]  # init cycle
    parse_annotation,
)

from .._render import (  # simplint: ignore[private-import-path]  # root API stays unchanged
    as_signature_type,
)

if TYPE_CHECKING:
    from sphinx.application import Sphinx
    from sphinx.environment import BuildEnvironment

    from .._render import (  # simplint: ignore[private-import-path]  # root API stays unchanged
        AnnotationKind,
    )
    from . import Hint, WrittenTypeAlias


def signature_type(
    app: Sphinx, hint: Hint | WrittenTypeAlias, *, kind: AnnotationKind = "other"
) -> str | type[Parameter.empty]:
    # a formatter hides a type by rendering it empty, which leaves the parameter or return unannotated
    return (
        Parameter.empty
        if hint is Parameter.empty or not (text := as_signature_type(hint, app.config, kind=kind))
        else shortened_if_unparsed(text, app.env)
    )


# the Python domain shows a type it can't parse, such as a formatter's `dict[~pathlib.Path, true or false]`, as written,
# so drop the tilde and the modules that parsing would hide
def shortened_if_unparsed(text: str, env: BuildEnvironment) -> str:
    if (
        "~" not in text
        or _NAME.fullmatch(text)
        or not (len(parsed := parse_annotation(text, env)) == 1 and isinstance(parsed[0], addnodes.pending_xref))
    ):
        return text
    return _SHORTENED_NAME.sub(r"\1", text)


_NAME: Final[re.Pattern[str]] = re.compile(r"~?[\w.]+")
_SHORTENED_NAME: Final[re.Pattern[str]] = re.compile(
    r"""
    (?<![\w.])~    # a tilde starting a name
    (?:\w+\.)*     # the modules and classes it drops
    (\w+)          # the name it keeps
    """,
    re.VERBOSE,
)


# Sphinx shows an argument list it can't read as Python through a fallback that splits it at every comma, so a type
# spanning a comma reaches it in pieces it shows as written, and unbalanced brackets make it show the whole list so
def shortened_for_fallback(signature: str, env: BuildEnvironment) -> str:
    # the Python domain splits the signature with this pattern, and shows one it can't split as written
    if (found := py_sig_re.match(f"_{signature}")) is None:
        return _SHORTENED_NAME.sub(r"\1", signature)
    if "~" not in (arglist := found[4]):
        return signature
    try:
        signature_from_str(f"({arglist})")
    except SyntaxError:
        start, end = found.span(4)
        return f"{signature[: start - 1]}{_shortened_arglist(arglist, env)}{signature[end - 1 :]}"
    return signature


def _shortened_arglist(arglist: str, env: BuildEnvironment) -> str:
    # the fallback shows everything as written but the annotations it parses, and gives up on all of them at once
    parts, last = [], 0
    for start, end in fallback_annotations(arglist) or ():
        parts += [_SHORTENED_NAME.sub(r"\1", arglist[last:start]), shortened_if_unparsed(arglist[start:end], env)]
        last = end
    parts.append(_SHORTENED_NAME.sub(r"\1", arglist[last:]))
    return "".join(parts)


def fallback_annotations(arglist: str) -> list[tuple[int, int]] | None:
    """
    Mirror `sphinx.domains.python._annotations._pseudo_parse_arglist`, the Python domain's fallback parser.

    Return where each annotation it parses sits in `arglist`, or None when it gives up and shows the list as written.
    """
    # its stack holds the parameter list and an optional group per `[`, and it gives up on touching an empty one
    depth, spans, offset = 1, [], 0
    for piece in arglist.split(","):
        start, end = _stripped(arglist, offset, offset + len(piece))
        offset += len(piece) + 1
        opens, start = _leading(arglist, start, end, "[")
        closes, start = _leading(arglist, start, end, "]")
        ends_close, end = _trailing(arglist, start, end, "]")
        ends_open, end = _trailing(arglist, start, end, "[")
        if (opens and not depth) or depth + opens < closes:
            return None
        depth += opens - closes
        if (not depth and (start < end or ends_open)) or depth + ends_open < ends_close:
            return None
        depth += ends_open - ends_close
        if (span := _annotation(arglist, start, end)) is not None:
            spans.append(span)
    return spans if depth == 1 else None


def _stripped(text: str, start: int, end: int) -> tuple[int, int]:
    part = text[start:end]
    first = start + len(part) - len(part.lstrip())
    return first, max(first, start + len(part.rstrip()))


def _leading(text: str, start: int, end: int, bracket: str) -> tuple[int, int]:
    count = 0
    while text.startswith(bracket, start, end):
        count += 1
        start = _stripped(text, start + 1, end)[0]
    return count, start


def _trailing(text: str, start: int, end: int, bracket: str) -> tuple[int, int]:
    count = 0
    # the fallback keeps a trailing `[]` as part of the argument
    while text.endswith(bracket, start, end) and not text.endswith("[]", start, end):
        count += 1
        end = _stripped(text, start, end - 1)[1]
    return count, end


def _annotation(text: str, start: int, end: int) -> tuple[int, int] | None:
    # the fallback reads what sits between the first `:` and the first `=` as the annotation
    head_end = end if (equals := text.find("=", start, end)) == -1 else equals
    if (colon := text.find(":", start, head_end)) == -1 or colon + 1 == head_end:
        return None
    return _stripped(text, colon + 1, head_end)


def directive_text(app: Sphinx, signature: str) -> str:
    # the directive strips one level of backslashes only under this option, so escaping otherwise doubles them
    return signature.replace("\\", "\\\\") if app.config.strip_signature_backslash else signature


def names_other_parameters(signature: str, parameters: list[Parameter]) -> bool:
    """
    Return whether the signature autodoc passes lists other parameters than the object takes.

    That is one written in the directive, `.. autofunction:: f(x, y=3)`, or on a docstring's first line, which the
    reader asked for over the object's own, so it stays as written.
    """
    try:
        written = signature_from_str(signature)
    except SyntaxError:
        # autodoc writes some defaults it introspects, such as <object object>, in a form Python cannot read back
        return False
    kinds = [(param.name, param.kind) for param in written.parameters.values()]
    # autodoc falls back to a catch-all when it can't see a class's parameters, as for a @deprecated class or one whose
    # base's __new__ takes *args and **kwargs, which a reader does not write to hide parameters
    if all(kind in {Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD} for _, kind in kinds):
        return False
    return kinds != [(param.name, param.kind) for param in parameters]


__all__ = [
    "directive_text",
    "fallback_annotations",
    "names_other_parameters",
    "shortened_for_fallback",
    "shortened_if_unparsed",
    "signature_type",
]
