"""Writes signature text, escapes backslashes for the directive, and spots a signature the reader wrote by hand."""

from __future__ import annotations

__lazy_modules__ = [
    "inspect",
    "re",
    "sphinx",
    "sphinx.util.inspect",
    "sphinx_autodoc_typehints._private_imports",
    f"{__spec__.parent.rsplit('.', 1)[0]}._render",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

import re  # a from-import of compile would shadow the builtin
from inspect import Parameter
from typing import TYPE_CHECKING, Final

from sphinx import addnodes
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


# the Python domain shows a type it can't parse, as a formatter's `dict[~pathlib.Path, true or false]`, as one name
# written as is, so the tilde and module only a parsed name drops would show
def shortened_if_unparsed(text: str, env: BuildEnvironment) -> str:
    if _NAME.fullmatch(text) or not (
        len(parsed := parse_annotation(text, env)) == 1 and isinstance(parsed[0], addnodes.pending_xref)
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
    "names_other_parameters",
    "shortened_if_unparsed",
    "signature_type",
]
