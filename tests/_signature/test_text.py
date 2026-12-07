from __future__ import annotations

from inspect import Parameter, signature
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import create_autospec

from _docstring.conftest import hide_type
from docutils import nodes
from pytest import fixture, mark, param
from sphinx import addnodes
from sphinx.domains.python._annotations import _pseudo_parse_arglist

from sphinx_autodoc_typehints._private_imports import (  # simplint: ignore[private-import-path]  # Sphinx's parser
    parse_annotation,
)
from sphinx_autodoc_typehints._signature.text import (
    directive_text,
    fallback_annotations,
    names_other_parameters,
    signature_type,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from pytest import MonkeyPatch
    from sphinx.config import Config
    from sphinx.testing.util import SphinxTestApp

    from sphinx_autodoc_typehints._types import (  # simplint: ignore[private-import-path]  # keep types private
        Annotation,
        Hint,
    )


@mark.parametrize(
    ("given", "expected"),
    [
        param("(x, y=3)", True, id="other-names"),
        param("(first, *, second)", True, id="other-kinds"),
        param("(first: int, second: float = 0.5)", False, id="introspected"),
        param("(first: int, second: float = <object object>)", False, id="unreadable"),
        param("(**kwargs)", False, id="catch-all-keywords"),
        param("(*args: Any, **kwargs: Any)", False, id="catch-all"),
    ],
)
def test_names_other_parameters(given: str, expected: bool) -> None:
    assert names_other_parameters(given, list(signature(_explicitly_signed).parameters.values())) is expected


def _explicitly_signed(first: int, second: float = 0.5) -> None: ...


@mark.parametrize(
    "expected",
    [
        param(r"(sep='\n')", id="kept-as-is"),
        param(
            r"(sep='\\n')",
            marks=mark.sphinx(confoverrides={"strip_signature_backslash": True}),
            id="escaped-for-stripping",
        ),
    ],
)
@mark.sphinx("text", testroot="dummy")
def test_directive_text_escapes_backslashes_only_for_stripping(app: SphinxTestApp, expected: str) -> None:
    assert directive_text(app, r"(sep='\n')") == expected


@mark.parametrize(
    ("hint", "expected"),
    [
        param(Parameter.empty, Parameter.empty, id="not-annotated"),
        param(Path, "~pathlib.Path", id="annotated"),
    ],
)
@mark.sphinx("text", testroot="dummy")
def test_signature_type(app: SphinxTestApp, hint: type, expected: str | type[Parameter.empty]) -> None:
    assert signature_type(app, hint) == expected


@mark.sphinx("text", testroot="dummy", confoverrides={"typehints_formatter": hide_type})
def test_signature_type_hidden_by_formatter(app: SphinxTestApp) -> None:
    assert signature_type(app, Path) is Parameter.empty


def _spell_bool(annotation: Annotation, _config: Config) -> str | None:
    return "true or false" if annotation is bool else None


@mark.parametrize(
    ("hint", "expected"),
    [
        param(dict[Path, bool], "dict[Path, true or false]", id="formatter-text-does-not-parse"),
        param(dict[Path, int], "dict[~pathlib.Path, int]", id="parses"),
    ],
)
@mark.sphinx("text", testroot="dummy", confoverrides={"typehints_formatter": _spell_bool})
def test_signature_type_shortened_when_it_does_not_parse(app: SphinxTestApp, hint: Hint, expected: str) -> None:
    assert signature_type(app, hint) == expected


@fixture
def fallback_parse(app: SphinxTestApp, monkeypatch: MonkeyPatch) -> Callable[[str], tuple[bool, list[str]]]:
    # the mirror copies a private Sphinx parser, so the tests using this fail once Sphinx changes how it splits a list
    def parse(arglist: str) -> tuple[bool, list[str]]:
        annotation_parser = create_autospec(parse_annotation, side_effect=parse_annotation)
        monkeypatch.setattr("sphinx.domains.python._annotations._parse_annotation", annotation_parser)
        signode = addnodes.desc_signature("", "")
        _pseudo_parse_arglist(signode, arglist, env=app.env)
        # giving up leaves one parameter holding the whole list as plain text
        gave_up = len(signode[0]) == 1 and isinstance(signode[0][0][0], nodes.Text)
        return gave_up, [call.args[0] for call in annotation_parser.call_args_list]

    return parse


@mark.parametrize(
    "arglist",
    [
        param("value: dict[~inspect.Signature, int] = <object object>", id="type-split-before-a-default"),
        param("value: dict[~pathlib.Path, int] | None, label: plain text", id="type-split-before-a-union"),
        param("value: ~pathlib.Path = (1, 2), label: plain text", id="default-split"),
        param("value: ~pathlib.Path, label: plain text", id="no-brackets"),
        param("value: int[], label: plain text", id="empty-brackets-kept"),
        param("value:   , label", id="blank-annotation"),
        param("  value : ~x.Y  ,  label : t  t  ", id="spaced"),
        param("value, [label: str, flag: bool]", id="optional-group"),
        param("value, [label, [flag]]", id="nested-optional-groups"),
        param("[value]", id="whole-list-optional"),
        param("value[, label]", id="optional-tail"),
        param("", id="empty"),
    ],
)
@mark.sphinx("text", testroot="dummy")
def test_fallback_annotations_as_sphinx_parses_them(
    fallback_parse: Callable[[str], tuple[bool, list[str]]], arglist: str
) -> None:
    spans = fallback_annotations(arglist) or []

    assert fallback_parse(arglist) == (False, [arglist[start:end] for start, end in spans])


@mark.parametrize(
    "arglist",
    [
        param("value: dict[~pathlib.Path, int], label: plain text", id="type-brackets-span-a-comma"),
        param("value: list[int], label: plain text", id="type-brackets-close-at-the-end"),
        param("value: tuple[()], label: plain text", id="empty-tuple"),
        param("]value", id="closes-first"),
        param("]], value", id="closes-past-the-list"),
        param("], [value", id="opens-after-the-list-closed"),
        param("value]], label", id="closes-twice"),
        param("[value, label", id="never-closes"),
        param("value[", id="opens-at-the-end"),
    ],
)
@mark.sphinx("text", testroot="dummy")
def test_fallback_annotations_none_where_sphinx_gives_up(
    fallback_parse: Callable[[str], tuple[bool, list[str]]], arglist: str
) -> None:
    assert (fallback_annotations(arglist), fallback_parse(arglist)[0]) == (None, True)
