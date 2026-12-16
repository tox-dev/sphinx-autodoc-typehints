from __future__ import annotations

from collections import UserDict
from operator import attrgetter
from textwrap import dedent
from typing import TYPE_CHECKING, Final, Protocol, override

from pytest import MarkDecorator, MonkeyPatch, fixture, mark, param
from sphinx.domains.python import ObjectEntry

from sphinx_autodoc_typehints._refs import WrittenTypeAlias
from sphinx_autodoc_typehints._resolve.aliases import (
    type_alias_namespace,
    written_type_alias,
)

if TYPE_CHECKING:
    from collections.abc import Callable, ItemsView
    from pathlib import Path
    from types import ModuleType

    from conftest import BuildText, MakeApp, MakeModule
    from sphinx.config import Config
    from sphinx.environment import BuildEnvironment
    from sphinx.testing.util import SphinxTestApp

    from sphinx_autodoc_typehints._types import (  # simplint: ignore[private-import-path]  # Shared test types
        Annotation,
    )

pytestmark: Final[MarkDecorator] = mark.sphinx("text", testroot="resolve-stubs")


class _DocumentTypes(Protocol):
    def __call__(self, *names: str) -> BuildEnvironment: ...


_CONFIGURED: Final[dict[str, str | bool]] = {"name": "pkg.Configured", "configured": True, "crossref": False}


def _crossref(name: str) -> dict[str, str | bool]:
    return {"name": name, "configured": False, "crossref": True}


@mark.parametrize(
    ("aliases", "owner", "module", "documented", "expected"),
    [
        param({}, lambda _: len, "mymod", lambda document: document("other.Foo"), {}, id="other-module"),
        param({}, lambda _: len, "mymod", lambda document: document("mymod.sub.Foo"), {}, id="submodule"),
        param({}, lambda _: len, "mymod", lambda document: document("Foo"), {}, id="unqualified"),
        param(
            {},
            lambda _: len,
            "am.Ops",
            lambda document: document("am.Vector"),
            {"Vector": _crossref("Vector")},
            id="module-around-a-method",
        ),
        param(
            {},
            lambda _: len,
            "am.Ops",
            lambda document: document("am.Ops.Vector"),
            {"Vector": _crossref("Vector")},
            id="class-body-around-a-method",
        ),
        param(
            {},
            attrgetter("quoted"),
            "elsewhere",
            lambda document: document("elsewhere.MyType"),
            {"MyType": _crossref("MyType")},
            id="string-naming-a-type",
        ),
        param(
            {"Configured": "pkg.Configured"},
            lambda _: len,
            "mymod",
            lambda _: None,
            {"Configured": _CONFIGURED},
            id="configured-without-an-environment",
        ),
        param(
            {"Configured": "pkg.Configured"},
            lambda _: len,
            "mymod",
            lambda document: document("mymod.Hook", "mymod.Tag"),
            {"Configured": _CONFIGURED, "Hook": _crossref("Hook"), "Tag": _crossref("Tag")},
            id="configured-with-an-environment",
        ),
    ],
)
def test_type_alias_namespace(
    aliased_module: ModuleType,
    documented_types: _DocumentTypes,
    aliases: dict[str, str],
    owner: Callable[
        [ModuleType],
        Callable[..., object],  # simplint: ignore[callable-ellipsis]  # any callable is passed
    ],
    module: str,
    documented: Callable[[_DocumentTypes], BuildEnvironment | None],
    expected: dict[str, dict[str, str | bool]],
) -> None:
    deferred, written = type_alias_namespace(aliases, owner(aliased_module), module, documented(documented_types))
    assert ({name: ref.__dict__ for name, ref in deferred.items()}, written) == (expected, {})


@fixture(name="documented_types")
def documented_types_fixture(app: SphinxTestApp) -> _DocumentTypes:
    def document(*names: str) -> BuildEnvironment:
        for name in names:
            app.env.domains.python_domain.note_object(name, "type", name)
        return app.env

    return document


@mark.parametrize(
    ("attr", "expected"),
    [
        param("aliased", {"x": (WrittenTypeAlias, "MyAlias", int)}, id="written-as-the-alias"),
        param("plain", {}, id="written-as-the-type"),
        param("lam", {}, id="lambda"),
        param("Point.__init__", {}, id="generated-without-source"),
    ],
)
def test_type_alias_namespace_of_an_annotation_written_as_an_alias(
    aliased_module: ModuleType,
    documented_types: _DocumentTypes,
    attr: str,
    expected: dict[str, tuple[type, str, type]],
) -> None:
    env = documented_types(f"{aliased_module.__name__}.MyAlias")
    _, written = type_alias_namespace({}, attrgetter(attr)(aliased_module), aliased_module.__name__, env)
    assert {name: (type(alias), alias.name, alias.value) for name, alias in written.items()} == expected


@fixture(name="aliased_module")
def aliased_module_fixture(resolve_module: Callable[[str], ModuleType]) -> ModuleType:
    return resolve_module(
        dedent("""\
            from dataclasses import dataclass

            MyAlias = int

            def aliased(x: MyAlias) -> None: ...

            def plain(x: int) -> None: ...

            def quoted(x: "MyType") -> None: ...

            lam = lambda x: None
            lam.__annotations__ = {"x": int}

            @dataclass
            class Point:
                x: int
        """)
    )


@mark.parametrize(
    "error",
    [
        param(NameError("Callable"), id="name-error"),
        param(TypeError("type 'DiGraph' is not subscriptable"), id="type-error"),
        param(ValueError("a shape takes an int"), id="value-error"),
    ],
)
def test_type_alias_namespace_of_annotations_that_raise(documented_types: _DocumentTypes, error: Exception) -> None:
    # PEP 649 evaluates annotations on first read, naming what only a TYPE_CHECKING block binds (#712)
    class AnnotationsRaiser:
        @property
        def __annotations__(self) -> dict[str, type]:  # ruff:ignore[bad-dunder-method-name]  # the case under test
            raise error

    deferred, written = type_alias_namespace({}, AnnotationsRaiser(), "mymod", documented_types("mymod.MyType"))
    assert ({name: ref.__dict__ for name, ref in deferred.items()}, written) == (
        {"MyType": {"name": "MyType", "configured": False, "crossref": True}},
        {},
    )


@mark.parametrize(
    "extensions",
    [
        param(["custom_domain", "sphinx_autodoc_typehints"], id="custom-first"),
        param(["sphinx_autodoc_typehints", "custom_domain"], id="custom-last"),
    ],
)
def test_type_alias_namespace_with_a_custom_domain(
    make_app: MakeApp, make_module: MakeModule, tmp_path: Path, extensions: list[str]
) -> None:
    custom = make_module(
        "custom_domain",
        dedent("""\
            from sphinx.domains.python import PythonDomain

            class CustomDomain(PythonDomain):
                pass

            def setup(app):
                app.add_domain(CustomDomain, override=True)
            """),
    )
    (tmp_path / "conf.py").touch()
    (tmp_path / "index.rst").write_text(
        ".. py:type:: mymod.MyAlias\n\n.. py:type:: elsewhere.Other\n\n.. py:class:: mymod.Class\n"
    )
    app = make_app("text", srcdir=tmp_path, confoverrides={"extensions": extensions})
    app.build()
    assert type(app.env.domains.python_domain) is custom.CustomDomain
    deferred, _ = type_alias_namespace({}, len, "mymod", app.env)
    assert {name: ref.__dict__ for name, ref in deferred.items()} == {"MyAlias": _crossref("MyAlias")}


def test_type_alias_namespace_reads_cached_domain_data(make_app: MakeApp, tmp_path: Path) -> None:
    (tmp_path / "conf.py").touch()
    (tmp_path / "index.rst").write_text(".. py:type:: mymod.MyAlias\n")
    options = {"extensions": ["sphinx_autodoc_typehints"]}
    make_app("text", srcdir=tmp_path, confoverrides=options).build()
    deferred, _ = type_alias_namespace({}, len, "mymod", make_app("text", srcdir=tmp_path, confoverrides=options).env)
    assert {name: ref.__dict__ for name, ref in deferred.items()} == {"MyAlias": _crossref("MyAlias")}


def test_type_alias_namespace_follows_removed_types(documented_types: _DocumentTypes) -> None:
    env = documented_types("mymod.Removed", "mymod.Inner.AlsoRemoved")
    domain = env.domains.python_domain
    domain.merge_domaindata(
        {"kept"}, {"objects": {"mymod.Kept": ObjectEntry("kept", "Kept", "type", False)}, "modules": {}}
    )
    domain.clear_doc(domain.objects["mymod.Removed"].docname)
    deferred, _ = type_alias_namespace({}, len, "mymod.Inner", env)
    assert {name: ref.__dict__ for name, ref in deferred.items()} == {"Kept": _crossref("Kept")}


def test_type_alias_namespace_follows_merged_types(documented_types: _DocumentTypes) -> None:
    env = documented_types("mymod.Replaced")
    env.domains.python_domain.merge_domaindata(
        {"merged"},
        {
            "objects": {
                "mymod.Merged": ObjectEntry("merged", "Merged", "type", False),
                "mymod.Ignored": ObjectEntry("ignored", "Ignored", "type", False),
                "mymod.Replaced": ObjectEntry("merged", "Replaced", "class", False),
            },
            "modules": {},
        },
    )
    deferred, _ = type_alias_namespace({}, len, "mymod", env)
    assert {name: ref.__dict__ for name, ref in deferred.items()} == {"Merged": _crossref("Merged")}


def test_type_alias_namespace_reads_types_from_index(
    documented_types: _DocumentTypes, monkeypatch: MonkeyPatch
) -> None:
    class CountedObjects(UserDict[str, ObjectEntry]):
        scans = 0

        @override
        def items(self) -> ItemsView[str, ObjectEntry]:
            self.scans += 1
            return super().items()

    env = documented_types("mymod.MyAlias")
    domain = env.domains.python_domain
    objects = CountedObjects(domain.objects)
    assert objects.items() == domain.objects.items()
    monkeypatch.setitem(domain.data, "objects", objects)
    deferred, _ = type_alias_namespace({}, len, "mymod", env)
    assert ({name: ref.__dict__ for name, ref in deferred.items()}, objects.scans) == (
        {"MyAlias": _crossref("MyAlias")},
        1,
    )


def test_written_type_alias_names_the_alias() -> None:
    alias = written_type_alias("Count", int, {"Count": int})
    assert alias is not None
    assert (alias.name, alias.value) == ("Count", int)


@mark.parametrize(
    ("written", "namespace"),
    [
        param("_Count", {"_Count": int}, id="private"),
        param("Count", {}, id="not-in-the-namespace"),
        param("Count", {"Count": str}, id="other-value"),
    ],
)
def test_written_type_alias_names_nothing_else(written: str, namespace: dict[str, type]) -> None:
    assert written_type_alias(written, int, namespace) is None


def _special_formatter(annotation: Annotation, _config: Config) -> str | None:
    return "**SPECIAL**" if getattr(annotation, "__name__", None) == "Special" else None


@mark.parametrize(
    ("index", "expected"),
    [
        param(
            ".. autofunction:: mod_eager.describe",
            dedent("""\
                mod_eager.describe(value)

                   Describe a value.

                   Parameters:
                      **value** ("int") -- an int value

                   Return type:
                      "None"
            """),
            id="doc-description",
        ),
        param(
            dedent("""\
                .. autoclass:: mod_eager.Special

                .. autofunction:: mod_eager.take_special
            """),
            dedent("""\
                class mod_eager.Special

                   A class a formatter renders.

                mod_eager.take_special(value)

                   Take a special value.

                   Parameters:
                      **value** (**SPECIAL**) -- The value

                   Return type:
                      "None"
            """),
            id="formatter",
        ),
        param(
            dedent("""\
                .. autoclass:: mod_eager.Sub
                   :members:
                   :inherited-members:
            """),
            dedent("""\
                class mod_eager.Sub

                   A subclass binding the type parameter.

                   echo(value)

                      Echo a value.

                      Parameters:
                         **value** ("int") -- The value

                      Return type:
                         "int"
            """),
            id="bound-type-parameter",
        ),
        param(
            ".. autofunction:: mod_eager.count_up",
            dedent("""\
                mod_eager.count_up()

                   Count up.

                   Yields:
                      numbers

                   Return type:
                      "str"

                   Returns:
                      a name
            """),
            id="generator-return",
        ),
        param(
            dedent("""\
                .. py:data:: mod_eager.Ticket

                .. autofunction:: mod_eager.take_ticket
            """),
            dedent("""\
                mod_eager.Ticket

                mod_eager.take_ticket(number)

                   Take a ticket.

                   Parameters:
                      **number** ("Ticket" ("int")) -- The number

                   Return type:
                      "None"
            """),
            id="documented-newtype",
        ),
        param(
            dedent("""\
                .. py:type:: mod_deferred.UserId

                   A user identifier that can be either an integer or a string.

                .. autofunction:: mod_deferred.get_user
            """),
            dedent("""\
                type mod_deferred.UserId

                   A user identifier that can be either an integer or a string.

                mod_deferred.get_user(user_id)

                   Get a user by ID.

                   Parameters:
                      **user_id** ("UserId") -- The user identifier

                   Return type:
                      "str"
            """),
            id="deferred-union",
        ),
        param(
            dedent("""\
                .. py:type:: mod_deferred.RequestData

                   Request data dictionary.

                .. autofunction:: mod_deferred.process_request
            """),
            dedent("""\
                type mod_deferred.RequestData

                   Request data dictionary.

                mod_deferred.process_request(data)

                   Process a request.

                   Parameters:
                      **data** ("RequestData") -- The request data

                   Return type:
                      "bool"
            """),
            id="deferred-generic",
        ),
        param(
            dedent("""\
                .. py:type:: mod_eager.UserId

                   A user identifier.

                .. autofunction:: mod_eager.get_user_eager
            """),
            dedent("""\
                type mod_eager.UserId

                   A user identifier.

                mod_eager.get_user_eager(user_id)

                   Get a user by ID.

                   Parameters:
                      **user_id** ("UserId") -- The user identifier

                   Return type:
                      "str"
            """),
            id="eager-union",
        ),
        param(
            dedent("""\
                .. py:type:: mod_eager.Count

                .. autofunction:: mod_eager.count_eager
            """),
            dedent("""\
                type mod_eager.Count

                mod_eager.count_eager(amount, limit)

                   Count up to a limit.

                   Parameters:
                      * **amount** ("Count") -- The amount

                      * **limit** ("int") -- The limit

                   Return type:
                      "None"
            """),
            id="eager-only-where-written",
        ),
        param(
            dedent("""\
                .. py:type:: mod_eager.UserId

                .. automethod:: mod_eager.Users.get
            """),
            dedent("""\
                type mod_eager.UserId

                Users.get(user_id)

                   Get a user by ID.

                   Parameters:
                      **user_id** ("UserId") -- The user identifier

                   Return type:
                      "str"
            """),
            id="eager-in-a-method",
        ),
    ],
)
@mark.sphinx(
    "text", testroot="integration", confoverrides={"typehints_formatter": _special_formatter}, exception_on_warning=True
)
def test_build_renders_an_alias_as_written(build_text: BuildText, index: str, expected: str) -> None:
    assert build_text(index) == expected
