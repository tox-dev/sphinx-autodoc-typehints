from __future__ import annotations

from typing import TYPE_CHECKING, Final

from pytest import MarkDecorator, mark, param

from _docstring.conftest import (  # simplint: ignore[private-import-path]  # keep test fixtures local
    FLOAT,
    INT,
    STR,
    hide_type,
    without_rtype,
)

if TYPE_CHECKING:
    from _docstring.conftest import (  # simplint: ignore[private-import-path]  # keep test fixtures local
        Process,
    )


pytestmark: Final[list[MarkDecorator]] = [mark.sphinx("text", testroot="dummy"), without_rtype()]


@mark.parametrize(
    ("lines", "expected"),
    [
        param(
            [":Parameters: * **first** -- the first", "             * **second** -- the second"],
            [f":Parameters: * **first** ({INT}) -- the first", f"             * **second** ({STR}) -- the second"],
            id="bulleted",
        ),
        param(
            [":Parameters: * **first** -- the first", "             * **second** -- the second"],
            [
                f":Parameters: * **first** ({INT}) -- the first",
                f"             * **second** ({STR}) -- the second",
                rf"             * **\*args** ({FLOAT})",
            ],
            id="always-documented",
            marks=without_rtype(always_document_param_types=True),
        ),
        param(
            [":Parameters: **second** -- the second"],
            [
                f":Parameters: * **first** ({INT})",
                f"             * **second** ({STR}) -- the second",
                rf"             * **\*args** ({FLOAT})",
            ],
            id="always-documented-around-a-single-entry",
            marks=without_rtype(always_document_param_types=True),
        ),
        param(
            [
                ":Parameters: **first** -- the first",
                "             more of first",
                "",
                "             still first",
                "",
                "After.",
            ],
            [
                f":Parameters: * **first** ({INT}) -- the first",
                "               more of first",
                "",
                "               still first",
                f"             * **second** ({STR})",
                rf"             * **\*args** ({FLOAT})",
                "",
                "After.",
            ],
            id="always-documented-after-a-multi-paragraph-entry",
            marks=without_rtype(always_document_param_types=True),
        ),
        param(
            [":Keyword Arguments: **second** -- the second"],
            [f":Keyword Arguments: **second** ({STR}) -- the second"],
            id="keyword",
        ),
        param([r":Parameters: **\*args** -- extra"], [rf":Parameters: **\*args** ({FLOAT}) -- extra"], id="star-args"),
        param(
            [":Parameters: **first** (*int*) -- the first"],
            [":Parameters: **first** (*int*) -- the first"],
            id="typed-in-the-docstring",
        ),
        param(
            [":Parameters: **second** -- the second"],
            [f":Parameters: **second** ({STR}, default: :sphinx_autodoc_typehints_value:`'x'`) -- the second"],
            id="comma-default",
            marks=without_rtype(typehints_defaults="comma"),
        ),
        param(
            [":Parameters: **second** -- the second"],
            [f":Parameters: **second** ({STR}) (default: :sphinx_autodoc_typehints_value:`'x'`) -- the second"],
            id="braces-default",
            marks=without_rtype(typehints_defaults="braces"),
        ),
        param(
            [":Parameters: **second** -- the second"],
            [f":Parameters: **second** ({STR}, optional) -- the second"],
            id="optional-default",
            marks=without_rtype(typehints_defaults="optional"),
        ),
        param(
            [
                ":Parameters: * **second** -- the second",
                "               continued",
                "             * **first** -- the first",
            ],
            [
                f":Parameters: * **second** ({STR}) -- the second",
                "               continued (default: :sphinx_autodoc_typehints_value:`'x'`)",
                f"             * **first** ({INT}) -- the first",
            ],
            id="braces-after-default",
            marks=without_rtype(typehints_defaults="braces-after"),
        ),
        param(
            [
                ":Parameters: * **second** -- the second",
                "",
                "               more about second",
                "             * **first** -- the first",
            ],
            [
                f":Parameters: * **second** ({STR}) -- the second",
                "",
                "               more about second (default: :sphinx_autodoc_typehints_value:`'x'`)",
                f"             * **first** ({INT}) -- the first",
            ],
            id="braces-after-default-past-a-paragraph",
            marks=without_rtype(typehints_defaults="braces-after"),
        ),
        param(
            [":Parameters: **second** (*str*) -- the second"],
            [":Parameters: **second** (*str*, default: :sphinx_autodoc_typehints_value:`'x'`) -- the second"],
            id="typed-in-the-docstring-comma-default",
            marks=without_rtype(typehints_defaults="comma"),
        ),
        param(
            [":Parameters: **second** (*str*) -- the second"],
            [":Parameters: **second** (*str*) (default: :sphinx_autodoc_typehints_value:`'x'`) -- the second"],
            id="typed-in-the-docstring-braces-default",
            marks=without_rtype(typehints_defaults="braces"),
        ),
        param(
            [":Parameters: **second** (*str*) -- the second"],
            [":Parameters: **second** (*str*) -- the second (default: :sphinx_autodoc_typehints_value:`'x'`)"],
            id="typed-in-the-docstring-braces-after-default",
            marks=without_rtype(typehints_defaults="braces-after"),
        ),
        param(
            [":Parameters: **second** (*str*) -- the second"],
            [":Parameters: **second** (*str*, optional) -- the second"],
            id="typed-in-the-docstring-optional-default",
            marks=without_rtype(typehints_defaults="optional"),
        ),
        param(
            [":Parameters: **second** (*str, optional*) -- the second"],
            [":Parameters: **second** (*str, optional*) -- the second"],
            id="typed-optional-in-the-docstring-optional-default",
            marks=without_rtype(typehints_defaults="optional"),
        ),
        param(
            [":Parameters: **second** (*str* -- the second"],
            [":Parameters: **second** (*str* -- the second"],
            id="typed-in-the-docstring-unclosed",
            marks=without_rtype(typehints_defaults="comma"),
        ),
    ],
)
def test_combined_field_entry_gets_its_type(process: Process, lines: list[str], expected: list[str]) -> None:
    def documented(first: int, second: str = "x", *args: float) -> None: ...

    assert process("function", "mod.documented", documented, lines) == expected


@mark.parametrize(
    ("lines", "expected"),
    [
        param(
            [":Parameters: * **first** -- the first", "             * **type_** -- the type"],
            [f":Parameters: * **first** ({INT}) -- the first", f"             * **type_** ({STR}) -- the type"],
            id="as-napoleon-writes-it",
        ),
        param(
            [":Parameters: * **first** -- the first", r"             * **type\_** -- the type"],
            [f":Parameters: * **first** ({INT}) -- the first", rf"             * **type\_** ({STR}) -- the type"],
            id="escaped-by-strip-signature-backslash",
        ),
        param(
            [r":Parameters: **type\_** -- the type"],
            [f":Parameters: * **first** ({INT})", rf"             * **type\_** ({STR}) -- the type"],
            id="added-before-an-escaped-name",
        ),
        param(
            [":Parameters: **first** -- the first"],
            [f":Parameters: * **first** ({INT}) -- the first", rf"             * **type\_** ({STR})"],
            id="added",
        ),
    ],
)
@without_rtype(always_document_param_types=True)
def test_combined_field_entry_with_a_trailing_underscore(
    process: Process, lines: list[str], expected: list[str]
) -> None:
    def documented(first: int, type_: str) -> None: ...

    assert process("function", "mod.documented", documented, lines) == expected


@without_rtype(typehints_defaults="comma")
def test_combined_field_entry_of_an_unannotated_parameter_stays_untyped(process: Process) -> None:
    assert process("function", "mod.unannotated", lambda first="x": first, [":Parameters: **first** -- the first"]) == [
        ":Parameters: **first** -- the first"
    ]


@without_rtype(typehints_defaults="optional")
def test_combined_field_entry_marks_unannotated_default_optional(process: Process) -> None:
    assert process("function", "mod.unannotated", lambda first="x": first, [":Parameters: **first** -- the first"]) == [
        ":Parameters: **first** (optional) -- the first"
    ]


@mark.sphinx(confoverrides={"typehints_formatter": hide_type})
def test_combined_field_entry_stays_untyped_when_a_formatter_hides_the_type(process: Process) -> None:
    def documented(first: int) -> None: ...

    lines = [":Parameters: **first** -- the first"]
    assert process("function", "mod.documented", documented, lines.copy()) == lines


@mark.sphinx(confoverrides={"typehints_formatter": hide_type, "typehints_defaults": "optional"})
def test_combined_field_entry_marks_hidden_type_optional(process: Process) -> None:
    def documented(first: int = 1) -> None: ...

    assert process("function", "mod.documented", documented, [":Parameters: **first** -- the first"]) == [
        ":Parameters: **first** (optional) -- the first"
    ]


@mark.parametrize(
    "outside",
    [
        param([":Overloads:", "   * **first** (int) → int", ""], id="overload"),
        param(["Example::", "", "    **first** is bold here", ""], id="code-example"),
        param([":returns:", "   * **first** (int)", ""], id="named-return"),
    ],
)
@without_rtype(typehints_defaults="comma")
def test_combined_field_entry_outside_a_parameter_field_stays_untyped(process: Process, outside: list[str]) -> None:
    def two(first: int = 1, second: str = "x") -> None: ...

    assert process("function", "mod.two", two, [*outside, ":Parameters: **second** -- the second"]) == [
        *outside,
        f":Parameters: **second** ({STR}, default: :sphinx_autodoc_typehints_value:`'x'`) -- the second",
    ]
