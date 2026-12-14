from __future__ import annotations

import typing
from collections.abc import Callable
from importlib import import_module
from sys import version_info
from textwrap import dedent
from typing import (
    TYPE_CHECKING,
    Annotated,
    Concatenate,
    Generic,
    Literal,
    ParamSpec,
    TypeAliasType,
    TypeVar,
    Unpack,
    cast,
)

import typing_extensions  # its TypeAliasType backport is tested next to typing's
from pytest import MonkeyPatch, fixture, mark, param

from sphinx_autodoc_typehints._render.annotation.aliases import alias_name_reference
from sphinx_autodoc_typehints._render.annotation.walker import (
    format_annotation,
)
from sphinx_autodoc_typehints._render.context import annotation_state

if TYPE_CHECKING:
    from decimal import Decimal
    from pathlib import Path
    from types import ModuleType

    from conftest import BuildText
    from sphinx.config import Config
    from sphinx.testing.util import SphinxTestApp

    from _render.conftest import (  # simplint: ignore[private-import-path]  # shared config fixture
        MakeConfig,
    )
    from sphinx_autodoc_typehints._types import (  # simplint: ignore[private-import-path]  # internal annotation tests
        Annotation,
    )

Item = TypeVar("Item")
KeyVar = typing_extensions.TypeVar("KeyVar")
DefaultStr = typing_extensions.TypeVar("DefaultStr", default=str)
DefaultInt = typing_extensions.TypeVar("DefaultInt", default=int)
DepSource = typing_extensions.TypeVar("DepSource")
DepList = typing_extensions.TypeVar("DepList", default=list[DepSource])
DepParams = typing_extensions.ParamSpec("DepParams", default=[DepSource, str])
DefaultTuple = typing_extensions.TypeVarTuple("DefaultTuple", default=typing_extensions.Unpack[tuple[str, bool]])
DepTuple = typing_extensions.TypeVarTuple("DepTuple", default=typing_extensions.Unpack[tuple[DepSource, DepSource]])
EmptyTuple = typing_extensions.TypeVarTuple("EmptyTuple", default=typing_extensions.Unpack[tuple[()]])
BadRet = TypeVar("BadRet")
BadParams = ParamSpec("BadParams")
BadDepCallable = typing_extensions.TypeVar(
    "BadDepCallable",
    default=Callable[BadParams, BadRet],  # ty: ignore[invalid-type-form]  # failing default under test
)
BadDepParamList = typing_extensions.ParamSpec(
    "BadDepParamList",
    default=[Callable[BadParams, BadRet]],  # ty: ignore[invalid-type-form]  # failing default under test
)
BadDepStar = typing_extensions.TypeVarTuple(
    "BadDepStar",
    default=typing_extensions.Unpack[
        tuple[Callable[BadParams, BadRet]]  # ty: ignore[invalid-type-form]  # failing default under test
    ],
)
BackportIntList = typing_extensions.TypeAliasType(  # ruff:ignore[non-pep695-type-alias]  # the backport is under test
    "BackportIntList", list[int]
)
BackportPair = typing_extensions.TypeAliasType(  # ruff:ignore[non-pep695-type-alias]  # the backport is under test
    "BackportPair", tuple[Item, Item], type_params=(Item,)
)
MapDefault = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "MapDefault", dict[DefaultStr, KeyVar], type_params=(KeyVar, DefaultStr)
)
DepDefault = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "DepDefault", tuple[DepList, DepSource], type_params=(DepSource, DepList)
)
DepParamDefault = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "DepParamDefault", Callable[DepParams, DepSource], type_params=(DepSource, DepParams)
)
StarDefault = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "StarDefault", tuple[DefaultInt, *DefaultTuple], type_params=(DefaultInt, DefaultTuple)
)
DepStarDefault = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "DepStarDefault", tuple[*DepTuple, DepSource], type_params=(DepSource, DepTuple)
)
WithEmptyStar = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "WithEmptyStar", tuple[KeyVar, *EmptyTuple], type_params=(KeyVar, EmptyTuple)
)
AnnotatedEmptyStar = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "AnnotatedEmptyStar", Annotated[tuple[KeyVar, *EmptyTuple], "meta"], type_params=(KeyVar, EmptyTuple)
)
TypingTupleEmptyStar = typing_extensions.TypeAliasType(  # PEP 696 default on 3.12+
    "TypingTupleEmptyStar",
    typing.Tuple[KeyVar, *EmptyTuple],  # typing.Tuple is under test
    type_params=(KeyVar, EmptyTuple),
)
if version_info >= (3, 13):  # pragma: >=3.13 cover
    _rec_def_ns: dict[str, TypeAliasType | str] = {"__name__": __name__}
    exec(  # ruff:ignore[exec-builtin]  # PEP 696 syntax requires Python 3.13+
        dedent("""\
            type RecDef[Element = RecDef[()]] = tuple[Element, int]
            type Tree[Element = Tree[int]] = tuple[Element, str]
            type MutDefA[Element = MutDefB[()]] = list[Element]
            type MutDefB[Element = MutDefA[()]] = tuple[Element]
        """),
        _rec_def_ns,
    )
    RecDef = cast("TypeAliasType", _rec_def_ns["RecDef"])
    Tree = cast("TypeAliasType", _rec_def_ns["Tree"])
    MutDefA = cast("TypeAliasType", _rec_def_ns["MutDefA"])
    MutDefB = cast("TypeAliasType", _rec_def_ns["MutDefB"])
else:  # pragma: <3.13 cover
    RecDefElement = typing_extensions.TypeVar("RecDefElement", default=int)
    RecDef = typing_extensions.TypeAliasType("RecDef", tuple[RecDefElement, int], type_params=(RecDefElement,))
    RecDefElement.__default__ = RecDef[()]
    TreeElement = typing_extensions.TypeVar("TreeElement", default=int)
    Tree = typing_extensions.TypeAliasType("Tree", tuple[TreeElement, str], type_params=(TreeElement,))
    TreeElement.__default__ = Tree[int]
    MutDefAElement = typing_extensions.TypeVar("MutDefAElement", default=int)
    MutDefBElement = typing_extensions.TypeVar("MutDefBElement", default=int)
    MutDefA = typing_extensions.TypeAliasType("MutDefA", list[MutDefAElement], type_params=(MutDefAElement,))
    MutDefB = typing_extensions.TypeAliasType("MutDefB", tuple[MutDefBElement], type_params=(MutDefBElement,))
    MutDefAElement.__default__ = MutDefB[()]
    MutDefBElement.__default__ = MutDefA[()]
BadDefaultAlias = typing_extensions.TypeAliasType(  # failing default under test
    "BadDefaultAlias", tuple[BadDepCallable, BadRet], type_params=(BadRet, BadParams, BadDepCallable)
)
BadParamListDefaultAlias = typing_extensions.TypeAliasType(  # failing default under test
    "BadParamListDefaultAlias", Callable[BadDepParamList, int], type_params=(BadRet, BadParams, BadDepParamList)
)
BadStarDefaultAlias = typing_extensions.TypeAliasType(  # failing default under test
    "BadStarDefaultAlias", tuple[*BadDepStar], type_params=(BadRet, BadParams, BadDepStar)
)


type Rejected = Rejecting[int]


class Rejecting[Element]:
    def __class_getitem__(cls, item: type) -> type[Rejecting]:
        msg = f"cannot take {item}"
        raise ValueError(msg)


# only a type checker runs the import, so evaluating the value raises NameError
type Unevaluable = Decimal
type RecType = int | list[RecType]
type MutualA = int | list[MutualB]
type MutualB = str | list[MutualA]
type Pair[Element] = tuple[Element, Element]
type Outer[Element] = list[tuple[Element, Unevaluable]]
type Leaf = int
type Twice[Element] = tuple[Leaf, Leaf, Element]
type Ident[Element] = Element
type Count[Element] = int
type Nested[Element] = list[Ident[Element]]
type Swapped[Key, Value] = dict[Value, Key]
type SecondOnly[First, Second] = list[Second]
type Callback[Result, Arg] = Callable[[Arg], Result]
type Apply[Result, **Params] = Callable[Params, Result]
type OnlyParams[**Params] = Callable[Params, int]
type WrapForward[**Params] = OnlyParams[Params]
type WrapConcat[Head, **Params] = OnlyParams[Concatenate[Head, Params]]
type OuterApply[Result, **Params] = Apply[Result, Params]
type OuterList[First, Second] = Apply[First, [Second, str]]
type WrapList[First, Second] = OnlyParams[[First, Second]]
type WrapInList[First, Second] = list[OnlyParams[[First, Second]]]
type WrapInUnion[First, Second] = int | OnlyParams[[First, Second]]
type WrapInAnnotated[First, Second] = Annotated[OnlyParams[[First, Second]], "meta"]
type WrapInCallable[First, Second] = Callable[[First], OnlyParams[[First, Second]]]
type WrapInTypingCallable[First, Second] = typing.Callable[[First], OnlyParams[[First, Second]]]
type BadConcatPrefix[Result, **Params] = Callable[Concatenate[Callable[Params, Result], Params], Result]
type BareTypingCallable[Element] = typing.Callable
type WithBareCallable[Element] = tuple[Element, typing.Callable]
type Either[Left, Right] = Left | Right
type Tagged[Element] = Annotated[Element, Tagged]
type Maybe[Element] = Element | None
type OptList[Element] = list[Element] | None
type IntOrList[Element] = int | list[Element]
type ConstCallback[Element] = Callable[[int], Element]
type LitWithVar[Element] = tuple[Element, Literal[1, "a"]]
type PrependInt[**Params] = Callable[Concatenate[int, Params], bool]
type AbcCallStar[*Elements, Result] = Callable[[*Elements], Result]
type FixedThree[First, Second, Third] = tuple[Third, Second, First]
type TwiceDef[Element] = tuple[MapDefault[Element], MapDefault[Element]]
type TypingCallStar[*Elements, Result] = typing.Callable[[*Elements], Result]
type MixedCallStar[Head, *Elements, Result] = Callable[[Head, *Elements, bytes], Result]
type SoleStar[*Elements] = OnlyParams[[*Elements]]
type IdentParams[**Params] = Params  # ty: ignore[invalid-type-form]  # bare ParamSpec value is under test
type StarBare[*Elements] = Elements  # ty: ignore[invalid-type-form]  # bare TypeVarTuple value is under test
type UnpackedTupleAlias[Element] = tuple[Element, *tuple[Element, ...]]
type WithConcat[Result, Head, **Params] = Callable[Concatenate[Head, Params], Result]
type RevStar[*Elements, Tail] = tuple[Tail, *Elements]
type MidStar[Head, *Elements, Tail] = tuple[Tail, *Elements, Head]
type LeadStar[Head, *Elements] = tuple[Head, *Elements]
type OuterFlip[First, Second] = Swapped[Second, First]
type Nothing[Element] = None
type BareGeneric[Element] = GenericBox


class GenericBox[Element]: ...


type WrapInGeneric[First, Second] = GenericBox[OnlyParams[[First, Second]]]
type Box312WithList[First, Second] = Box312[First, [Second, str]]


class Box312[Element, **Params]: ...


type BoxPWithList[First, Second] = BoxP[First, [Second, str]]
BoxPItem = TypeVar("BoxPItem")
BoxPParams = ParamSpec("BoxPParams")


class BoxP(Generic[BoxPItem, BoxPParams]): ...  # ruff:ignore[non-pep695-generic-class]  # legacy Generic under test


type SoleBoxPWithList[First, Second] = SoleBoxP[[First, Second]]


class SoleBoxP[**Params]: ...


type BareAlias[Element] = Swapped
type BarePair[Element] = Pair
type RecSwap[Key, Value] = dict[Value, Key | RecSwap[Key, Value]]
type Couple[First, Second] = tuple[First, Second]
type Star[*Elements] = tuple[*Elements]


class OuterScope[OuterItem, **OuterParams, *OuterItems]:
    type WithVar[Element] = dict[OuterItem, Element]
    type WithParam[Element] = Callable[OuterParams, Element]
    type WithStar[Element] = tuple[Element, *OuterItems]
    type OuterCallback[**Params] = Callable[Params, OuterItem]
    type NestedConcat[Head] = WrapConcat[Head, Concatenate[int, OuterParams]]
    # The outer tuple has no known length.
    type FixedOuterStar[Element] = FixedThree[*OuterItems]  # ty: ignore[invalid-type-arguments,invalid-type-form]
    type RevOuterStar[Element] = RevStar[*OuterItems]  # ty: ignore[invalid-type-form]  # tested unexpanded
    type RevOuterStarTail[Element] = RevStar[*OuterItems, Element]


@mark.parametrize(
    ("module", "name", "overrides", "expected"),
    [
        param("render_pep695", "IntList", {}, ":py:type:`~render_pep695.IntList`", id="public-module"),
        param(
            "render_pep695",
            "IntList",
            {"typehints_fully_qualified": True},
            ":py:type:`render_pep695.IntList`",
            id="fully-qualified",
        ),
        param("render_ext._priv", "ExtAlias", {}, ":py:type:`~render_ext.ExtAlias`", id="public-re-export"),
        param("render_ext._priv", "Hidden", {}, ":py:type:`~render_ext._priv.Hidden`", id="private-only"),
    ],
)
def test_alias_name_reference(
    make_config: MakeConfig,
    import_render_types: Callable[[str], ModuleType],
    module: str,
    name: str,
    overrides: dict[str, bool],
    expected: str,
) -> None:
    assert alias_name_reference(getattr(import_render_types(module), name), make_config(**overrides)) == expected


@fixture(name="import_render_types")
def import_render_types_fixture(monkeypatch: MonkeyPatch, rootdir: Path) -> Callable[[str], ModuleType]:
    monkeypatch.syspath_prepend(rootdir / "test-render-types")
    return import_module


def test_custom_formatter_keeps_alias_lazy(config: Config) -> None:
    class Box[Item]:
        evaluated = False

        def __class_getitem__(cls, item: type) -> type:
            cls.evaluated = True
            return item

    type Lazy = Box[int]

    config.typehints_formatter = lambda _annotation, _config: "custom"
    assert (format_annotation(Lazy, config), Box.evaluated) == ("custom", False)
    config.typehints_formatter = None
    assert format_annotation(Lazy, config) == ":py:class:`int`"


def test_alias_name_reference_without_a_module(config: Config) -> None:
    namespace: dict[str, TypeAliasType] = {}
    exec("type Loose = int", namespace)  # ruff:ignore[exec-builtin]  # only code run outside a module lacks one
    assert alias_name_reference(namespace["Loose"], config) == ":py:type:`~Loose`"


@mark.parametrize(
    "alias",
    [param(Rejected, id="value-raises"), param(Unevaluable, id="value-names-a-guarded-import")],
)
def test_format_annotation_alias_that_cannot_expand_names_itself(config: Config, alias: TypeAliasType) -> None:
    assert format_annotation(alias, config) == f":py:type:`~{__name__}.{alias.__name__}`"


@mark.sphinx("text", testroot="render-types")
def test_recursive_callable_alias_builds(build_text: BuildText) -> None:
    result = build_text(".. autofunction:: render_pep695.invoke_callback")
    assert '"Callback"' in result
    assert '"Callable"' in result


@mark.parametrize(
    ("documented", "expected"),
    [
        param("Config", "other.Config", id="same-name-in-the-parent-package"),
        param("sub.Config", "sub.Config", id="re-exported-where-documented"),
    ],
)
@mark.sphinx("text", testroot="render-types")
def test_format_annotation_alias_links_the_alias_it_names(
    app: SphinxTestApp, build_text: BuildText, documented: str, expected: str
) -> None:
    build_text(
        dedent(f"""\
            .. py:type:: render_scopes.{documented}

            .. py:type:: render_scopes.other.Config
        """)
    )
    alias = import_module("render_scopes.sub").Config
    with annotation_state(app.config, env=app.env, module_prefix="render_scopes.sub"):
        assert format_annotation(alias, app.config) == f":py:type:`~render_scopes.{expected}`"


@mark.parametrize(
    ("module", "expected"),
    [
        param("shadow", '"str"', id="shadowed"),
        param("imported", '"Count"', id="imported"),
        param("guard_imported", '"Count"', id="guard-imported"),
        param("guarded", '"str"', id="guarded"),
    ],
)
@mark.sphinx("text", testroot="render-types")
def test_parent_package_alias_follows_submodule_binding(build_text: BuildText, module: str, expected: str) -> None:
    result = build_text(
        dedent(f"""\
            .. py:type:: render_scopes.Count

            .. autofunction:: render_scopes.{module}.consume
        """)
    )
    assert f"**value** ({expected})" in result


@mark.sphinx("text", testroot="render-types")
def test_parent_package_alias_does_not_replace_guarded_overload(build_text: BuildText) -> None:
    result = build_text(
        dedent("""\
            .. py:type:: render_scopes.Count

            .. autofunction:: render_scopes.guarded.choose
        """)
    )
    assert '"str"' in result
    assert '"Count"' not in result


@mark.parametrize(
    ("annotation", "expected"),
    [
        param(BackportIntList, r":py:class:`list`\ \[:py:class:`int`]", id="typing-extensions"),
        param(
            BackportPair[int],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`int`]",
            id="typing-extensions-subscripted",
        ),
        param(
            RecType,
            rf":py:class:`int` | :py:class:`list`\ \[:py:type:`~{__name__}.RecType`]",
            id="refers-to-itself",
        ),
        param(
            MutualA,
            rf":py:class:`int` | :py:class:`list`\ \[:py:class:`str` | :py:class:`list`\ \["
            rf":py:type:`~{__name__}.MutualA`]]",
            id="refers-to-itself-through-another",
        ),
        param(
            Pair[Pair[int]],
            r":py:class:`tuple`\ \[:py:class:`tuple`\ \[:py:class:`int`, :py:class:`int`], "
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`int`]]",
            id="nests-in-its-arguments",
        ),
        param(
            Twice[Twice[int]],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`int`, :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:class:`int`, :py:class:`int`]]",
            id="names-another-alias-twice",
        ),
        param(
            Outer[Outer[int]],
            rf":py:class:`list`\ \[:py:class:`tuple`\ \[:py:type:`~{__name__}.Outer`, "
            rf":py:type:`~{__name__}.Unevaluable`]]",
            id="value-does-not-evaluate",
        ),
        param(Ident[int], r":py:class:`int`", id="value-is-a-bare-type-param"),
        param(Count[int], r":py:class:`int`", id="value-ignores-its-type-param"),
        param(Nested[int], r":py:class:`list`\ \[:py:class:`int`]", id="value-wraps-another-alias"),
        param(
            Star[int, str],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`str`]",
            id="variadic-type-param",
        ),
        param(
            Couple[int],  # ty: ignore[invalid-type-arguments]  # the arity mismatch is under test
            rf":py:type:`~{__name__}.Couple`\ \[:py:class:`int`]",
            id="too-few-args",
        ),
        param(
            Couple[int, str, bool],  # ty: ignore[invalid-type-arguments]  # the arity mismatch is under test
            rf":py:type:`~{__name__}.Couple`\ \[:py:class:`int`, :py:class:`str`, :py:class:`bool`]",
            id="too-many-args",
        ),
        param(
            Swapped[str, int],
            r":py:class:`dict`\ \[:py:class:`int`, :py:class:`str`]",
            id="reordered-type-params",
        ),
        param(
            Swapped[Swapped[int, str], bool],
            r":py:class:`dict`\ \[:py:class:`bool`, :py:class:`dict`\ \[:py:class:`str`, :py:class:`int`]]",
            id="nested-reordered-type-params",
        ),
        param(
            SecondOnly[str, int],
            r":py:class:`list`\ \[:py:class:`int`]",
            id="unused-leading-type-param",
        ),
        param(
            Callback[bool, str],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`], :py:class:`bool`]",
            id="reordered-callable-params",
        ),
        param(
            Apply[int, [str, bool]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="reordered-paramspec-list",
        ),
        param(
            Apply[int, ...],
            r":py:class:`~collections.abc.Callable`\ \[:py:data:`...<Ellipsis>`, :py:class:`int`]",
            id="reordered-paramspec-ellipsis",
        ),
        param(
            Apply[int, str],  # ty: ignore[invalid-type-arguments]  # invalid ParamSpec arg is under test
            rf":py:type:`~{__name__}.Apply`\ \[:py:class:`int`, :py:class:`str`]",
            id="invalid-paramspec-arg",
        ),
        param(
            Apply[int, str, bool],  # ty: ignore[invalid-type-arguments]  # arity mismatch is under test
            rf":py:type:`~{__name__}.Apply`\ \[:py:class:`int`, :py:class:`str`, :py:class:`bool`]",
            id="paramspec-too-many-args",
        ),
        param(
            OnlyParams[str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="sole-paramspec-shorthand",
        ),
        param(
            OnlyParams[[str, bool]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="sole-paramspec-list",
        ),
        param(
            OnlyParams[str],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`], :py:class:`int`]",
            id="sole-paramspec-single-arg",
        ),
        param(
            OnlyParams[[]],
            r":py:class:`~collections.abc.Callable`\ \[\[], :py:class:`int`]",
            id="sole-paramspec-empty-list",
        ),
        param(
            OnlyParams[...],
            r":py:class:`~collections.abc.Callable`\ \[:py:data:`...<Ellipsis>`, :py:class:`int`]",
            id="sole-paramspec-ellipsis",
        ),
        param(
            OnlyParams[()],  # ty: ignore[invalid-type-arguments]  # missing ParamSpec arg is under test
            rf":py:type:`~{__name__}.OnlyParams`\ \[]",
            id="sole-paramspec-empty-tuple",
        ),
        param(
            IdentParams[str, bool],
            r"\[:py:class:`str`, :py:class:`bool`]",
            id="bare-paramspec-value",
        ),
        param(
            IdentParams[str],
            r"\[:py:class:`str`]",
            id="bare-paramspec-value-single-arg",
        ),
        param(
            WithConcat[int, str, [bool, float]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`, :py:class:`float`], "
            r":py:class:`int`]",
            id="reordered-concatenate-paramspec",
        ),
        param(
            WrapForward[[str, bool]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="chained-sole-paramspec-list",
        ),
        param(
            WrapForward[[]],
            r":py:class:`~collections.abc.Callable`\ \[\[], :py:class:`int`]",
            id="chained-sole-paramspec-empty-list",
        ),
        param(
            WrapForward[str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="chained-sole-paramspec-shorthand",
        ),
        param(
            WrapForward.__value__[[str, bool],],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="sole-paramspec-tuple-encoded",
        ),
        param(
            WrapForward.__value__[[],],
            r":py:class:`~collections.abc.Callable`\ \[\[], :py:class:`int`]",
            id="sole-paramspec-empty-tuple-encoded",
        ),
        param(
            WrapConcat[str, [bool, float]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`, :py:class:`float`], "
            r":py:class:`int`]",
            id="chained-sole-paramspec-concatenate",
        ),
        param(
            WrapConcat[str, ...],
            r":py:class:`~collections.abc.Callable`\ \[:py:data:`~typing.Concatenate`\ \[:py:class:`str`, "
            r":py:data:`...<Ellipsis>`], :py:class:`int`]",
            id="chained-sole-paramspec-concatenate-ellipsis",
        ),
        param(
            WrapConcat[str, int],  # ty: ignore[invalid-type-arguments]  # invalid ParamSpec arg is under test
            rf":py:type:`~{__name__}.WrapConcat`\ \[:py:class:`str`, :py:class:`int`]",
            id="chained-sole-paramspec-concatenate-invalid",
        ),
        param(
            OuterApply[int, [str, bool]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="chained-multi-paramspec",
        ),
        param(
            OuterApply.__value__[int, [str, bool]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="multi-paramspec-tuple-encoded",
        ),
        param(
            OuterScope.NestedConcat[str],  # ty: ignore[invalid-attribute-access]  # outer type params stay unbound
            r":py:class:`~collections.abc.Callable`\ \[:py:data:`~typing.Concatenate`\ \[:py:class:`str`, "
            r":py:class:`int`, ``OuterParams``], :py:class:`int`]",
            id="nested-concatenate-paramspec",
        ),
        param(
            OuterList[int, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`bool`, :py:class:`str`], :py:class:`int`]",
            id="nested-alias-list-arg-typevar",
        ),
        param(
            WrapList[str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="nested-sole-paramspec-list-arg-typevars",
        ),
        param(
            WrapInList[str, bool],
            r":py:class:`list`\ \[:py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], "
            r":py:class:`int`]]",
            id="nested-list-arg-inside-list",
        ),
        param(
            WrapInUnion[str, bool],
            r":py:class:`int` | :py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], "
            r":py:class:`int`]",
            id="nested-list-arg-inside-union",
        ),
        param(
            WrapInAnnotated[str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]",
            id="nested-list-arg-inside-annotated",
        ),
        param(
            WrapInCallable[str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`], :py:class:`~collections.abc.Callable`\ \["
            r"\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]]",
            id="nested-list-arg-inside-callable",
        ),
        param(
            WrapInTypingCallable[str, bool],
            r":py:data:`~typing.Callable`\ \[\[:py:class:`str`], :py:class:`~collections.abc.Callable`\ \["
            r"\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]]",
            id="nested-list-arg-inside-typing-callable",
        ),
        param(
            WrapInGeneric[str, bool],
            rf":py:class:`~{__name__}.GenericBox`\ \[:py:class:`~collections.abc.Callable`\ \["
            r"\[:py:class:`str`, :py:class:`bool`], :py:class:`int`]]",
            id="nested-list-arg-inside-generic-class",
        ),
        param(
            BareTypingCallable[int],
            r":py:data:`~typing.Callable`",
            id="bare-typing-callable-value",
        ),
        param(
            WithBareCallable[int],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:data:`~typing.Callable`]",
            id="tuple-with-bare-typing-callable",
        ),
        param(Either[None, None], ":sphinx_autodoc_typehints_constant:`None`", id="union-of-none"),
        param(Tagged[Tagged[int]], ":py:class:`int`", id="alias-in-metadata"),
        param(
            Maybe["Leaf"],
            r"Leaf | :sphinx_autodoc_typehints_constant:`None`"
            if version_info >= (3, 14)
            else r":py:data:`~typing.Optional`\ \[Leaf]",
            id="union-with-forward-reference",
        ),
        param(
            OptList[int],
            r":py:class:`list`\ \[:py:class:`int`] | :sphinx_autodoc_typehints_constant:`None`",
            id="pep604-union-optional-list",
        ),
        param(
            IntOrList[str],
            r":py:class:`int` | :py:class:`list`\ \[:py:class:`str`]",
            id="pep604-union-int-or-list",
        ),
        param(
            ConstCallback[str],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`], :py:class:`str`]",
            id="callable-constant-param-list",
        ),
        param(
            LitWithVar[int],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:data:`~typing.Literal`\ \["
            r":sphinx_autodoc_typehints_value:`1`, :sphinx_autodoc_typehints_value:`'a'`]]",
            id="literal-preserved-untouched",
        ),
        param(
            PrependInt[[str]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`bool`]",
            id="concatenate-constant-prefix",
        ),
        param(
            Box312WithList[int, bool],
            rf":py:class:`~{__name__}.Box312`\ \[:py:class:`int`, \[:py:class:`bool`, :py:class:`str`]]",
            id="pep695-generic-class-paramspec-list",
        ),
        param(
            BoxPWithList[int, bool],
            rf":py:class:`~{__name__}.BoxP`\ \[:py:class:`int`, \[:py:class:`bool`, :py:class:`str`]]",
            id="legacy-generic-class-paramspec-list",
        ),
        param(
            SoleBoxPWithList[str, bool],
            rf":py:class:`~{__name__}.SoleBoxP`\ \[\[:py:class:`str`, :py:class:`bool`]]",
            id="sole-paramspec-generic-class-list",
        ),
        param(
            AbcCallStar[int, str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`bool`]",
            id="callable-unpacked-typevartuple",
        ),
        param(
            AbcCallStar[bool],
            r":py:class:`~collections.abc.Callable`\ \[\[], :py:class:`bool`]",
            id="callable-unpacked-typevartuple-empty",
        ),
        param(
            AbcCallStar[*tuple[int, str, bool]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`bool`]",
            id="callable-unpacked-fixed-tuple-star",
        ),
        param(
            AbcCallStar[*tuple[int, *tuple[str, bool]]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`bool`]",
            id="callable-unpacked-nested-fixed-tuple-star",
        ),
        param(
            AbcCallStar[
                Unpack[tuple[int, str, bool]]  # ruff:ignore[non-pep646-unpack]  # Unpack[...] form is under test
            ],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`bool`]",
            id="callable-unpacked-fixed-tuple-unpack",
        ),
        param(
            AbcCallStar[*tuple[int, ...]],
            r":py:class:`~collections.abc.Callable`\ \[\[\*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`]], :py:class:`int`]",
            id="callable-unpacked-variadic-tuple",
        ),
        param(
            AbcCallStar[str, *tuple[int, ...]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`, \*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`]], :py:class:`int`]",
            id="callable-unpacked-variadic-tuple-with-prefix",
        ),
        param(
            AbcCallStar[*tuple[int, ...], str, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[\*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`], :py:class:`str`], :py:class:`bool`]",
            id="callable-unpacked-variadic-tuple-with-suffix",
        ),
        param(
            AbcCallStar[*tuple[int, ...], *tuple[str, ...]],
            rf":py:type:`~{__name__}.AbcCallStar`\ \[\*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`], \*\ :py:class:`tuple`\ \[:py:class:`str`, :py:data:`...<Ellipsis>`]]",
            id="double-variadic-unpack-unexpanded",
        ),
        param(
            OnlyParams[*tuple[int, ...], *tuple[str, ...]],
            rf":py:type:`~{__name__}.OnlyParams`\ \[\*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`], \*\ :py:class:`tuple`\ \[:py:class:`str`, :py:data:`...<Ellipsis>`]]",
            id="sole-paramspec-double-variadic-unpack-unexpanded",
        ),
        param(
            OnlyParams[[*tuple[int, ...], *tuple[str, ...]]],
            rf":py:type:`~{__name__}.OnlyParams`\ \[\[\*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`], \*\ :py:class:`tuple`\ \[:py:class:`str`, :py:data:`...<Ellipsis>`]]]",
            id="sole-paramspec-list-double-variadic-unpack-unexpanded",
        ),
        param(
            Apply[bool, [*tuple[int, ...], *tuple[str, ...]]],
            rf":py:type:`~{__name__}.Apply`\ \[:py:class:`bool`, \[\*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`], \*\ :py:class:`tuple`\ \[:py:class:`str`, :py:data:`...<Ellipsis>`]]]",
            id="paramspec-list-double-variadic-unpack-unexpanded",
        ),
        param(
            OnlyParams[[*tuple[int, *tuple[str, bool]]]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`, :py:class:`bool`], "
            r":py:class:`int`]",
            id="sole-paramspec-list-nested-fixed-tuple",
        ),
        param(
            Apply[bool, [*tuple[int, *tuple[str, bool]]]],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`, :py:class:`bool`], "
            r":py:class:`bool`]",
            id="paramspec-list-nested-fixed-tuple",
        ),
        param(
            FixedThree[*tuple[int, str, bool]],
            r":py:class:`tuple`\ \[:py:class:`bool`, :py:class:`str`, :py:class:`int`]",
            id="fixed-params-unpacked-fixed-tuple",
        ),
        param(
            FixedThree[*tuple[int, ...]],  # ty: ignore[invalid-type-arguments,invalid-type-form]  # PEP 646 split test
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`int`, :py:class:`int`]",
            id="fixed-params-unpacked-variadic-tuple",
        ),
        param(
            FixedThree[str, *tuple[int, ...], bool],  # ty: ignore[invalid-type-form]  # PEP 646 split test
            r":py:class:`tuple`\ \[:py:class:`bool`, :py:class:`int`, :py:class:`str`]",
            id="fixed-params-unpacked-variadic-tuple-bounded",
        ),
        param(
            FixedThree[
                str,
                float,
                bytes,
                *tuple[int, ...],  # ty: ignore[invalid-type-arguments,invalid-type-form]  # excess args under test
                bool,
            ],
            rf":py:type:`~{__name__}.FixedThree`\ \[:py:class:`str`, :py:class:`float`, :py:class:`bytes`, "
            r"\*\ :py:class:`tuple`\ \[:py:class:`int`, :py:data:`...<Ellipsis>`], :py:class:`bool`]",
            id="fixed-params-unpacked-variadic-too-many-args",
        ),
        param(
            MidStar[*tuple[int, ...]],  # ty: ignore[invalid-type-arguments]  # PEP 646 split test
            r":py:class:`tuple`\ \[:py:class:`int`, \*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`], :py:class:`int`]",
            id="mid-typevartuple-variadic-unpack",
        ),
        param(
            OuterScope.FixedOuterStar[int],
            rf":py:type:`~{__name__}.FixedThree`\ \[\*\ ``OuterItems``]",
            id="fixed-params-unpacked-outer-typevartuple",
        ),
        param(
            OuterScope.RevOuterStar[int],
            rf":py:type:`~{__name__}.RevStar`\ \[\*\ ``OuterItems``]",
            id="star-params-unpacked-outer-typevartuple-missing-tail",
        ),
        param(
            OuterScope.RevOuterStarTail[int],  # ty: ignore[invalid-attribute-access]  # outer type params stay unbound
            r":py:class:`tuple`\ \[:py:class:`int`, \*\ ``OuterItems``]",
            id="star-params-unpacked-outer-typevartuple-with-tail",
        ),
        param(
            TwiceDef[int],
            r":py:class:`tuple`\ \[:py:class:`dict`\ \[:py:class:`str`, :py:class:`int`], "
            r":py:class:`dict`\ \[:py:class:`str`, :py:class:`int`]]",
            id="repeated-defaulted-alias-in-value",
        ),
        param(
            TypingCallStar[int, str, bool],
            r":py:data:`~typing.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`bool`]",
            id="typing-callable-unpacked-typevartuple",
        ),
        param(
            MixedCallStar[int, str, float, bool],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`, :py:class:`float`, "
            r":py:class:`bytes`], :py:class:`bool`]",
            id="callable-mixed-unpacked-typevartuple",
        ),
        param(
            SoleStar[int, str],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`int`]",
            id="sole-paramspec-alias-unpacked-typevartuple",
        ),
        param(
            SoleStar[()],
            r":py:class:`~collections.abc.Callable`\ \[\[], :py:class:`int`]",
            id="sole-paramspec-alias-unpacked-typevartuple-empty",
        ),
        param(
            BadConcatPrefix[int, str],  # ty: ignore[invalid-type-arguments]  # invalid prefix in Concatenate
            rf":py:type:`~{__name__}.BadConcatPrefix`\ \[:py:class:`int`, :py:class:`str`]",
            id="invalid-concatenate-prefix",
        ),
        param(
            Star[()],
            r":py:class:`tuple`\ \[()]",
            id="typevartuple-empty-tuple",
        ),
        param(
            StarBare[int],
            rf":py:type:`~{__name__}.StarBare`\ \[:py:class:`int`]",
            id="bare-typevartuple-value",
        ),
        param(
            UnpackedTupleAlias[int],
            r":py:class:`tuple`\ \[:py:class:`int`, \*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`]]",
            id="unpacked-variadic-tuple-in-value",
        ),
        param(
            RevStar[int, str, bool],
            r":py:class:`tuple`\ \[:py:class:`bool`, :py:class:`int`, :py:class:`str`]",
            id="reordered-typevartuple",
        ),
        param(
            RevStar[bool],
            r":py:class:`tuple`\ \[:py:class:`bool`]",
            id="reordered-typevartuple-empty",
        ),
        param(
            RevStar[*tuple[int, ...], bool],
            r":py:class:`tuple`\ \[:py:class:`bool`, \*\ :py:class:`tuple`\ \[:py:class:`int`, "
            r":py:data:`...<Ellipsis>`]]",
            id="reordered-typevartuple-unpacked",
        ),
        param(
            RevStar[()],  # ty: ignore[invalid-type-arguments]  # missing required tail is under test
            rf":py:type:`~{__name__}.RevStar`\ \[]",
            id="typevartuple-missing-trailing",
        ),
        param(
            LeadStar[()],  # ty: ignore[invalid-type-arguments]  # missing required head is under test
            rf":py:type:`~{__name__}.LeadStar`\ \[]",
            id="typevartuple-missing-leading",
        ),
        param(
            MidStar[int, str, float, bool],
            r":py:class:`tuple`\ \[:py:class:`bool`, :py:class:`str`, :py:class:`float`, :py:class:`int`]",
            id="mid-typevartuple",
        ),
        param(
            MidStar[int, bool],
            r":py:class:`tuple`\ \[:py:class:`bool`, :py:class:`int`]",
            id="mid-typevartuple-empty",
        ),
        param(
            OuterFlip[str, int],
            r":py:class:`dict`\ \[:py:class:`str`, :py:class:`int`]",
            id="nested-reordered-aliases",
        ),
        param(Nothing[int], ":sphinx_autodoc_typehints_constant:`None`", id="value-is-none"),
        param(BareGeneric[int], rf":py:class:`~{__name__}.GenericBox`", id="bare-generic-class-value"),
        param(BareAlias[int], r":py:class:`dict`\ \[``Value``, ``Key``]", id="bare-generic-alias-value"),
        param(BarePair[int], r":py:class:`tuple`\ \[``Element``, ``Element``]", id="bare-single-param-alias-value"),
        param(
            OuterScope.WithVar[int],  # ty: ignore[invalid-attribute-access]  # outer type params stay unbound
            r":py:class:`dict`\ \[``OuterItem``, :py:class:`int`]",
            id="outer-typevar-preserved",
        ),
        param(
            OuterScope.WithParam[int],  # ty: ignore[invalid-attribute-access]  # outer type params stay unbound
            r":py:class:`~collections.abc.Callable`\ \[``OuterParams``, :py:class:`int`]",
            id="outer-paramspec-preserved",
        ),
        param(
            OuterScope.WithStar[int],  # ty: ignore[invalid-attribute-access]  # outer type params stay unbound
            r":py:class:`tuple`\ \[:py:class:`int`, \*\ ``OuterItems``]",
            id="outer-typevartuple-preserved",
        ),
        param(
            OuterScope.OuterCallback[str],  # ty: ignore[invalid-attribute-access]  # outer type params stay unbound
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`str`], ``OuterItem``]",
            id="sole-paramspec-single-arg-with-outer-typevar",
        ),
        param(
            RecSwap[str, int],
            rf":py:class:`dict`\ \[:py:class:`int`, :py:class:`str` | :py:type:`~{__name__}.RecSwap`]"
            if version_info >= (3, 14)
            else rf":py:class:`dict`\ \[:py:class:`int`, :py:data:`~typing.Union`\ \[:py:class:`str`, "
            rf":py:type:`~{__name__}.RecSwap`]]",
            id="recursive-reordered-alias",
        ),
        param(
            MapDefault[int],
            r":py:class:`dict`\ \[:py:class:`str`, :py:class:`int`]",
            id="pep696-default-reordered",
        ),
        param(
            DepDefault[int],
            r":py:class:`tuple`\ \[:py:class:`list`\ \[:py:class:`int`], :py:class:`int`]",
            id="pep696-dependent-default",
        ),
        param(
            DepParamDefault[int],
            r":py:class:`~collections.abc.Callable`\ \[\[:py:class:`int`, :py:class:`str`], :py:class:`int`]",
            id="pep696-dependent-paramspec-default",
        ),
        param(
            StarDefault[float],
            r":py:class:`tuple`\ \[:py:class:`float`, :py:class:`str`, :py:class:`bool`]",
            id="pep696-typevartuple-default",
        ),
        param(
            StarDefault[float, bytes],
            r":py:class:`tuple`\ \[:py:class:`float`, :py:class:`bytes`]",
            id="pep696-typevartuple-default-overridden",
        ),
        param(
            StarDefault[()],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`str`, :py:class:`bool`]",
            id="pep696-all-defaults-with-typevartuple",
        ),
        param(
            DepStarDefault[int],
            r":py:class:`tuple`\ \[:py:class:`int`, :py:class:`int`, :py:class:`int`]",
            id="pep696-dependent-typevartuple-default",
        ),
        param(
            WithEmptyStar[str],
            r":py:class:`tuple`\ \[:py:class:`str`]",
            id="pep696-empty-typevartuple-default",
        ),
        param(
            WithEmptyStar[str, int, bool],
            r":py:class:`tuple`\ \[:py:class:`str`, :py:class:`int`, :py:class:`bool`]",
            id="pep696-empty-typevartuple-default-overridden",
        ),
        param(
            StarDefault[float, *tuple[()]],
            r":py:class:`tuple`\ \[:py:class:`float`]",
            id="pep696-typevartuple-default-overridden-empty",
        ),
        param(
            DepStarDefault[int, *tuple[()]],
            r":py:class:`tuple`\ \[:py:class:`int`]",
            id="pep696-dependent-typevartuple-overridden-empty",
        ),
        param(
            AnnotatedEmptyStar[str],
            r":py:class:`tuple`\ \[:py:class:`str`]",
            id="pep696-empty-typevartuple-in-annotated",
        ),
        param(
            TypingTupleEmptyStar[str],
            r":py:data:`~typing.Tuple`\ \[:py:class:`str`]",
            id="pep696-empty-typevartuple-in-typing-tuple",
        ),
        param(
            RecDef[()],
            rf":py:class:`tuple`\ \[:py:type:`~{__name__}.RecDef`, :py:class:`int`]",
            id="pep696-recursive-default",
        ),
        param(
            Tree[Tree[bool]],
            r":py:class:`tuple`\ \[:py:class:`tuple`\ \[:py:class:`bool`, :py:class:`str`], :py:class:`str`]",
            id="pep696-unused-recursive-default-expands",
        ),
        param(
            Tree[()],
            rf":py:class:`tuple`\ \[:py:type:`~{__name__}.Tree`, :py:class:`str`]",
            id="pep696-used-recursive-default-terminates",
        ),
        param(
            Tree[Tree[()]],
            rf":py:class:`tuple`\ \[:py:class:`tuple`\ \[:py:type:`~{__name__}.Tree`, :py:class:`str`], "
            r":py:class:`str`]",
            id="pep696-nested-used-recursive-default-terminates",
        ),
        param(
            MutDefA[()],
            rf":py:class:`list`\ \[:py:class:`tuple`\ \[:py:type:`~{__name__}.MutDefA`]]",
            id="pep696-mutual-recursive-default",
        ),
        param(
            BadDefaultAlias[int, str],  # ty: ignore[invalid-type-arguments]  # failing default is under test
            rf":py:type:`~{__name__}.BadDefaultAlias`\ \[:py:class:`int`, :py:class:`str`]",
            id="pep696-unexpandable-default",
        ),
        param(
            BadParamListDefaultAlias[int, str],  # ty: ignore[invalid-type-arguments]  # failing default is under test
            rf":py:type:`~{__name__}.BadParamListDefaultAlias`\ \[:py:class:`int`, :py:class:`str`]",
            id="pep696-unexpandable-paramspec-default",
        ),
        param(
            BadStarDefaultAlias[int, str],  # ty: ignore[invalid-type-arguments]  # failing default is under test
            rf":py:type:`~{__name__}.BadStarDefaultAlias`\ \[:py:class:`int`, :py:class:`str`]",
            id="pep696-unexpandable-typevartuple-default",
        ),
    ],
)
def test_format_annotation_alias(config: Config, annotation: Annotation, expected: str) -> None:
    assert format_annotation(annotation, config) == expected


@mark.sphinx("text", testroot="render-types")
def test_documented_paramspec_alias_formats_tuple_arg_as_list(app: SphinxTestApp, build_text: BuildText) -> None:
    build_text(
        dedent(f"""\
            .. py:type:: {__name__}.OnlyParams

            .. py:type:: {__name__}.Apply
        """)
    )
    with annotation_state(app.config, env=app.env, module_prefix=__name__):
        assert (
            format_annotation(WrapForward.__value__[[str, bool],], app.config)
            == rf":py:type:`~{__name__}.OnlyParams`\ \[\[:py:class:`str`, :py:class:`bool`]]"
        )
        assert (
            format_annotation(OuterApply.__value__[int, [str, bool]], app.config)
            == rf":py:type:`~{__name__}.Apply`\ \[:py:class:`int`, \[:py:class:`str`, :py:class:`bool`]]"
        )


@mark.parametrize(
    ("index", "expected"),
    [
        param(
            ".. autofunction:: render_pep695.type_alias_func",
            dedent("""\
                render_pep695.type_alias_func(value)

                   Take and return aliases.

                   Parameters:
                      **value** ("list"["int"]) -- List of integers

                   Return type:
                      "str" | "int"
                """),
            id="function-undocumented",
        ),
        param(
            dedent("""\
                .. py:type:: render_pep695.IntList

                .. py:type:: render_pep695.StringOrInt

                .. autofunction:: render_pep695.type_alias_func
            """),
            dedent("""\
                type render_pep695.IntList

                type render_pep695.StringOrInt

                render_pep695.type_alias_func(value)

                   Take and return aliases.

                   Parameters:
                      **value** ("IntList") -- List of integers

                   Return type:
                      "StringOrInt"
                """),
            id="function-documented",
        ),
        param(
            dedent("""\
                .. autoclass:: render_pep695.FooStringOrInt
                   :members:
            """),
            dedent("""\
                class render_pep695.FooStringOrInt(thing)

                   A subclass binding the type parameter to an alias.

                   set(thing)

                      Set the thing.

                      Parameters:
                         **thing** ("str" | "int") -- the thing

                      Return type:
                         "str" | "int"
                """),
            id="method-undocumented",
        ),
        param(
            dedent("""\
                .. py:type:: render_pep695.StringOrInt

                .. autoclass:: render_pep695.FooStringOrInt
                   :members:
            """),
            dedent("""\
                type render_pep695.StringOrInt

                class render_pep695.FooStringOrInt(thing)

                   A subclass binding the type parameter to an alias.

                   set(thing)

                      Set the thing.

                      Parameters:
                         **thing** ("StringOrInt") -- the thing

                      Return type:
                         "StringOrInt"
                """),
            id="method-documented",
        ),
        param(
            ".. autofunction:: render_ext_user.ext_alias_func",
            dedent("""\
                render_ext_user.ext_alias_func(value)

                   Take and return an alias of another package.

                   Parameters:
                      **value** ("ExtAlias") -- the value

                   Return type:
                      "ExtAlias"
                """),
            id="another-package",
        ),
        param(
            ".. autofunction:: render_ext_user.ext_pair_func",
            dedent("""\
                render_ext_user.ext_pair_func(value)

                   Take a generic alias of another package.

                   Parameters:
                      **value** ("ExtPair"["int"]) -- a pair

                   Return type:
                      "None"
                """),
            id="another-package-generic",
        ),
        # documented further down the same document, which only the resolve phase can know
        param(
            dedent("""\
                .. automodule:: render_rec_pkg
                   :members:

                .. automodule:: render_rec_pkg.other
                   :members:
            """),
            dedent("""\
                A package using a recursive alias of its submodule.

                render_rec_pkg.some_func(some_param)

                   Take the recursive alias.

                   Parameters:
                      **some_param** ("RecType") -- some description

                   Return type:
                      "None"

                The submodule defining a recursive alias.

                type render_rec_pkg.other.RecType = int | list[RecType]

                   A recursive type alias.
                """),
            id="recursive-alias-of-another-module",
            marks=mark.sphinx(confoverrides={"nitpicky": True}),
        ),
    ],
)
@mark.sphinx("text", testroot="render-types", exception_on_warning=True)
def test_pep695_alias_in_a_docstring(build_text: BuildText, index: str, expected: str) -> None:
    assert build_text(index) == expected


@mark.parametrize(
    ("function", "description", "expected"),
    [
        param("rec_func", "a recursive alias", '("int" | "list"["RecType"]) -- some description', id="plain"),
        param(
            "rec_pair_func",
            "a recursive generic alias",
            '("int" | "list"["RecPair"]) -- some description'
            if version_info >= (3, 14)
            else dedent("""\
                ("Union"["int", "list"["RecPair"]]) -- some
                      description"""),
            id="generic",
        ),
    ],
)
@mark.sphinx("text", testroot="render-types", exception_on_warning=True)
def test_pep695_recursive_alias_refers_to_itself(
    build_text: BuildText, function: str, description: str, expected: str
) -> None:
    assert (build_text(f".. autofunction:: render_generic.{function}")) == (
        dedent("""\
            render_generic.{}(some_param)

               Take {}.

               Parameters:
                  **some_param** {}

               Return type:
                  "None"
            """).format(function, description, expected)
    )


@mark.parametrize(
    ("index", "expected"),
    [
        param(".. autofunction:: render_generic.pair_func", '"tuple"["int", "int"]', id="undocumented"),
        param(
            dedent("""\
                .. py:type:: render_generic.Pair

                .. autofunction:: render_generic.pair_func
            """),
            '"Pair"["int"]',
            id="documented",
        ),
    ],
)
@mark.sphinx("text", testroot="render-types", confoverrides={"nitpicky": True}, exception_on_warning=True)
def test_pep695_generic_alias(build_text: BuildText, index: str, expected: str) -> None:
    text = build_text(index)
    assert (text[text.index("render_generic.pair_func") :]) == (
        dedent(f"""\
            render_generic.pair_func(value)

               Take a pair.

               Parameters:
                  **value** ({expected}) -- a pair

               Return type:
                  "None"
            """)
    )


# regression test for #764
@mark.parametrize(
    ("function", "summary", "field"),
    [
        param("plain", "Accept an alias.", '("int" | "Sequence"["str"] | "None") -- an argument.', id="plain"),
        param("wrapped", "Use a generic alias.", '("Sequence"["int"]) -- a sequence of them.', id="generic"),
        param(
            "bounded",
            "Take an alias with a bounded type parameter.",
            '("list"["Element"]) -- a list of them.',
            id="type-parameter-bound",
        ),
    ],
)
@mark.sphinx("text", testroot="render-types", exception_on_warning=True)
def test_pep695_alias_value_needs_a_guarded_import(
    build_text: BuildText, function: str, summary: str, field: str
) -> None:
    assert (build_text(f".. autofunction:: render_guard.api.{function}")) == (
        dedent("""\
            render_guard.api.{}(value)

               {}

               Parameters:
                  **value** {}

               Return type:
                  "None"
            """).format(function, summary, field)
    )
