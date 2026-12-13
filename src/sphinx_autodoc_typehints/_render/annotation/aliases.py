"""PEP 695 aliases in rendered types, whether one recurses or evaluates, and how a reference names it."""

from __future__ import annotations

__lazy_modules__ = [
    "collections.abc",
    "functools",
    "inspect",
    "operator",
    "sphinx_autodoc_typehints._objects",
    "sphinx_autodoc_typehints._refs",
    "sphinx_autodoc_typehints._types",
    "types",
    f"{__spec__.parent.rsplit('.', 1)[0]}.context",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.names",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

import typing  # preserves typing.Callable distinct from collections.abc.Callable
from collections.abc import Callable
from functools import reduce
from inspect import getmodule
from operator import or_
from sys import modules
from types import GenericAlias, ModuleType, UnionType
from typing import (
    TYPE_CHECKING,
    Annotated,
    Concatenate,
    Literal,
    ParamSpec,
    TypeAliasType,
    TypeVar,
    TypeVarTuple,
    Union,
    Unpack,
    cast,
    get_args,
    get_origin,
)

from sphinx_autodoc_typehints._objects import (  # simplint: ignore[private-import-path]  # init cycle
    enclosing_scopes,
)
from sphinx_autodoc_typehints._refs import (  # simplint: ignore[private-import-path]  # init cycle
    is_type_alias,
)
from sphinx_autodoc_typehints._types import (  # simplint: ignore[private-import-path]  # init cycle
    sentinel,
)

from ..context import render_context
from .names import fixup_module_name, name_prefix

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sphinx.config import Config

    from . import RenderNode, TypeParam


UNEXPANDED = sentinel(  # simplint: ignore[missing-final]  # ty rejects Final sentinels as types, astral-sh/ty#4737
    "UNEXPANDED",
)


def reaches_itself(alias: TypeAliasType, args: tuple[RenderNode, ...] | None) -> bool:
    """
    Return whether the value or an omitted default of `alias`, or of an alias it names, leads back to `alias`.

    Only such an alias can recurse; one that nests in its own arguments, as `Pair[Pair[int]]` or an alias whose
    recursive default is overridden by an explicit argument, expands fully. An alias whose value or parameter metadata
    does not evaluate yet counts as recursive, so the walk does not expand its value.
    """
    if not _alias_evaluates(alias):
        return True
    seen_values = {id(alias)}
    seen_defaults: set[int] = set()
    pending: list[RenderNode] = [alias.__value__]
    if args is not None:
        _enqueue_omitted_defaults(pending, seen_defaults, alias.__type_params__, args)
    while pending:
        if (inner := underlying_type_alias(node := pending.pop())) is not None:
            if inner is alias or not _alias_evaluates(inner):
                return True
            if id(inner) not in seen_values:
                seen_values.add(id(inner))
                pending.append(inner.__value__)
            if not is_type_alias(node):
                _enqueue_omitted_defaults(pending, seen_defaults, inner.__type_params__, get_args(node))
        pending.extend(node if isinstance(node, list | tuple) else get_args(node))
    return False


def _alias_evaluates(alias: TypeAliasType) -> bool:
    try:
        _ = alias.__value__
    except Exception:  # ruff:ignore[blind-except]  # an annotation runs user code, which may raise anything
        return False
    return all(map(_type_param_evaluates, alias.__type_params__))


def _type_param_evaluates(param: TypeParam) -> bool:
    try:
        _ = [getattr(param, f"__{kind}__", None) for kind in ("bound", "constraints", "default")]
    except Exception:  # ruff:ignore[blind-except]  # an annotation runs user code, which may raise anything
        return False
    return True


def _enqueue_omitted_defaults(
    pending: list[RenderNode],
    seen_defaults: set[int],
    params: tuple[TypeParam, ...],
    args: tuple[RenderNode, ...],
) -> None:
    for param in _omitted_defaults(params, args):
        if id(param) not in seen_defaults:
            seen_defaults.add(id(param))
            pending.append(getattr(param, "__default__", None))


def _omitted_defaults(params: tuple[TypeParam, ...], args: tuple[RenderNode, ...]) -> tuple[TypeParam, ...]:
    expanded = tuple(element for arg in args for element in _unpack_star_item(arg))
    if any(_unpacked_inner(arg) is not None for arg in expanded):
        return ()
    star_at = next((index for index, param in enumerate(params) if isinstance(param, TypeVarTuple)), None)
    if star_at is None:
        return tuple(param for param in params[len(expanded) :] if getattr(param, "has_default", lambda: False)())
    if params[star_at + 1 :]:
        return ()
    omitted = [param for param in params[len(expanded) : star_at] if getattr(param, "has_default", lambda: False)()]
    if len(args) <= star_at and len(expanded) <= star_at and getattr(params[star_at], "has_default", lambda: False)():
        omitted.append(params[star_at])
    return tuple(omitted)


def _unpack_star_item(item: RenderNode) -> tuple[RenderNode, ...]:
    # flatten fixed-length unpacked tuples like `*tuple[str, bool]` or `*tuple[()]`, leaving variadic `*tuple[int, ...]`
    if (
        (inner := _unpacked_inner(item)) is not None
        and get_origin(inner) is tuple
        and Ellipsis not in (inner_args := get_args(inner))
    ):
        return tuple(element for sub in inner_args for element in _unpack_star_item(sub))
    return (item,)


def _unpacked_inner(item: RenderNode) -> RenderNode | None:
    if get_origin(item) is Unpack:
        return get_args(item)[0]
    if isinstance(item, GenericAlias) and item.__unpacked__:
        return item
    return None


def underlying_type_alias(annotation: RenderNode) -> TypeAliasType | None:
    """Return the PEP 695 alias an annotation is, or the one a subscripted alias parametrizes."""
    if is_type_alias(annotation):
        return annotation
    if is_type_alias(origin := get_origin(annotation)):
        return origin
    return None


def alias_crossref(annotation: TypeAliasType, config: Config) -> str | None:
    """
    Render a PEP 695 type alias as a cross-reference, or `None` when it is not a known target yet.

    A `T` documented where the module Sphinx builds re-exports it wins over a same-named alias that module does not
    bind. An alias imported from elsewhere resolves through its canonical module, and one owned by a different
    top-level package falls back to an intersphinx-style reference. Only a document already read can answer, so the
    caller defers the choice to the resolve phase on `None`.
    """
    context = render_context(config)
    if (env := context.env) is None:
        return None
    canonical = _get_canonical_type_alias_name(annotation)
    candidates = [
        *(
            f"{module}.{annotation.__name__}"
            for module in enclosing_scopes(context.module_prefix)
            if getattr(modules.get(module), annotation.__name__, None) is annotation
        ),
        *([canonical] if canonical else []),
        annotation.__name__,
    ]
    prefix = name_prefix(config)
    for candidate in candidates:
        if (obj := env.domains.python_domain.objects.get(candidate)) is not None and obj.objtype == "type":
            return f":py:type:`{prefix}{candidate}`"
    if canonical and canonical.split(".")[0] != context.module_prefix.split(".")[0]:
        return f":py:obj:`{prefix}{fixup_module_name(config, canonical.rpartition('.')[0])}.{annotation.__name__}`"
    return None


# an alias a private module defines, such as numpy._typing.ArrayLike, takes the name of a public module re-exporting
# it, such as numpy.typing.ArrayLike
def _get_canonical_type_alias_name(annotation: TypeAliasType) -> str:
    if not (module := annotation.__module__):
        return ""
    name = annotation.__name__
    if not any(part.startswith("_") for part in module.split(".")):
        return f"{module}.{name}"
    top_pkg = module.split(".")[0]
    return next(
        (
            f"{mod_name}.{name}"
            for mod_name in sorted(modules)
            if mod_name.startswith(top_pkg)
            and isinstance(mod := modules[mod_name], ModuleType)
            and not any(part.startswith("_") for part in mod_name.split("."))
            and getattr(mod, name, None) is annotation
        ),
        f"{module}.{name}",
    )


def alias_name_reference(alias: TypeAliasType, config: Config) -> str:
    """
    Render an alias as a cross-reference to its own name, without expanding its value.

    A cross-module alias may live in a module Sphinx has not read yet, leaving it out of the py domain. Its canonical
    qualified name resolves in the later xref phase and renders the same short form when nothing documents the alias.
    """
    return f":py:type:`{name_prefix(config)}{_get_canonical_type_alias_name(alias) or alias.__name__}`"


def can_expand_alias(alias: TypeAliasType, config: Config) -> bool:
    """
    Return whether the value of `alias`, which Python evaluates on first access, evaluates now.

    A module reached only through an annotation has not had its `if TYPE_CHECKING` block executed, so the names the
    value uses can still be missing; run that block before giving up, so what we render does not depend on the order
    Sphinx reads modules in (#764).
    """
    if _alias_evaluates(alias):
        return True
    if (guard_bound := render_context(config).guard_bound) is None:
        return False
    # they evaluate in the globals of the module, which hold what the block binds only while they evaluate
    with guard_bound(getmodule(alias)):
        return _alias_evaluates(alias)


def expand_alias(alias: TypeAliasType, args: tuple[RenderNode, ...]) -> RenderNode | UNEXPANDED:
    """
    Substitute `args` into `alias.__value__` by parameter identity rather than position in the value.

    Python collects `value.__parameters__` in order of first appearance, which differs from `alias.__type_params__`
    when the value reorders or drops parameters, and PEP 696 lets callers omit trailing parameters with defaults.
    Returns `UNEXPANDED` when `args` do not match `alias.__type_params__` or the value rejects the substituted
    arguments.
    """
    if (bound := _bind_type_params(alias.__type_params__, args)) is None:
        return UNEXPANDED
    return _substitute_type_params(alias.__value__, bound)


def _bind_type_params(
    params: tuple[TypeParam, ...], args: tuple[RenderNode, ...]
) -> dict[TypeParam, RenderNode | tuple[RenderNode, ...]] | None:
    expanded = tuple(element for arg in args for element in _unpack_star_item(arg))
    unbounded = [index for index, item in enumerate(expanded) if _unpacked_inner(item) is not None]
    if len(unbounded) > 1:
        return None
    bound = _bind_expanded(params, args, expanded, unbounded)
    if bound is None or any(value is UNEXPANDED for value in bound.values()):
        return None
    return bound


def _bind_expanded(
    params: tuple[TypeParam, ...],
    args: tuple[RenderNode, ...],
    expanded: tuple[RenderNode, ...],
    unbounded: list[int],
) -> dict[TypeParam, RenderNode | tuple[RenderNode, ...]] | None:
    # a sole ParamSpec accepts bare arguments as a list, as `Alias[int]` or `Alias[int, str]` for `Alias[[int, str]]`
    if len(params) == 1 and isinstance(params[0], ParamSpec) and expanded:
        raw: RenderNode = (
            expanded[0]
            if len(expanded) == 1 and (isinstance(expanded[0], tuple) or _is_param_expr(expanded[0]))
            else list(expanded)
        )
        return {params[0]: _normalize_param_arg(params[0], raw)}
    star_at = next((index for index, param in enumerate(params) if isinstance(param, TypeVarTuple)), None)
    if star_at is None:
        if unbounded:
            return _bind_variadic_fixed(params, expanded, unbounded[0])
        return None if len(expanded) > len(params) else _fill_defaults(params, expanded)
    if unbounded:
        return _bind_variadic_star(params, star_at, expanded, unbounded[0])
    return _bind_star_params(params, star_at, expanded, star_omitted=len(args) <= star_at and len(expanded) <= star_at)


def _is_param_expr(arg: RenderNode) -> bool:
    return arg is Ellipsis or isinstance(arg, list | ParamSpec) or get_origin(arg) is Concatenate


def _normalize_param_arg(param: TypeParam, arg: RenderNode) -> RenderNode:
    # typing turns a list filling a ParamSpec slot into a tuple on GenericAlias substitution; flatten unpacked fixed
    # tuples inside explicit ParamSpec parameter lists and reject multiple variadic unpacks
    if isinstance(param, ParamSpec) and isinstance(arg, list | tuple):
        expanded = [element for item in arg for element in _unpack_star_item(item)]
        return UNEXPANDED if sum(_unpacked_inner(item) is not None for item in expanded) > 1 else expanded
    return arg


def _bind_variadic_fixed(
    params: tuple[TypeParam, ...], expanded: tuple[RenderNode, ...], var_at: int
) -> dict[TypeParam, RenderNode | tuple[RenderNode, ...]] | None:
    prefix, suffix = expanded[:var_at], expanded[var_at + 1 :]
    if (elem := _variadic_tuple_element(expanded[var_at])) is None or len(prefix) + len(suffix) > len(params):
        return None
    return _fill_defaults(params, (*prefix, *(elem,) * (len(params) - len(prefix) - len(suffix)), *suffix))


def _variadic_tuple_element(item: RenderNode) -> RenderNode | None:
    if (
        (inner := _unpacked_inner(item)) is not None
        and get_origin(inner) is tuple
        and (inner_args := get_args(inner))[-1:] == (Ellipsis,)
    ):
        return inner_args[0]
    return None


def _fill_defaults(
    params: tuple[TypeParam, ...], args: tuple[RenderNode, ...]
) -> dict[TypeParam, RenderNode | tuple[RenderNode, ...]] | None:
    bound: dict[TypeParam, RenderNode | tuple[RenderNode, ...]] = {
        param: _normalize_param_arg(param, arg) for param, arg in zip(params, args, strict=False)
    }
    for param in params[len(args) :]:
        if (
            not getattr(param, "has_default", lambda: False)()
            or (value := _substitute_type_params(getattr(param, "__default__", None), bound)) is UNEXPANDED
        ):
            return None
        bound[param] = _normalize_param_arg(param, value)
    return bound


def _bind_variadic_star(
    params: tuple[TypeParam, ...], star_at: int, expanded: tuple[RenderNode, ...], var_at: int
) -> dict[TypeParam, RenderNode | tuple[RenderNode, ...]] | None:
    before, star, after = params[:star_at], params[star_at], params[star_at + 1 :]
    prefix, var_item, suffix = expanded[:var_at], expanded[var_at], expanded[var_at + 1 :]
    missing_before, missing_after = max(0, len(before) - len(prefix)), max(0, len(after) - len(suffix))
    if (missing_before or missing_after) and (elem := _variadic_tuple_element(var_item)) is None:
        return None
    elem = _variadic_tuple_element(var_item)
    before_args = (*prefix, *(elem,) * missing_before) if missing_before else prefix[: len(before)]
    mid_left = () if missing_before else prefix[len(before) :]
    after_cut = len(suffix) - len(after)
    after_args = (*(elem,) * missing_after, *suffix) if missing_after else suffix[after_cut:] if after else ()
    mid_right = () if missing_after else suffix[:after_cut] if after else suffix
    bound: dict[TypeParam, RenderNode | tuple[RenderNode, ...]] = {
        param: _normalize_param_arg(param, arg) for param, arg in zip(before, before_args, strict=True)
    }
    bound[star] = (*mid_left, var_item, *mid_right)
    bound.update((param, _normalize_param_arg(param, arg)) for param, arg in zip(after, after_args, strict=True))
    return bound


def _bind_star_params(
    params: tuple[TypeParam, ...], star_at: int, args: tuple[RenderNode, ...], *, star_omitted: bool
) -> dict[TypeParam, RenderNode | tuple[RenderNode, ...]] | None:
    before, star, after = params[:star_at], params[star_at], params[star_at + 1 :]
    if len(args) < len(before) + len(after):
        if after or (bound := _fill_defaults(before, args)) is None:
            return None
        star_end = star_at
    else:
        star_end = len(args) - len(after)
        bound = {param: _normalize_param_arg(param, arg) for param, arg in zip(before, args[:star_at], strict=True)}
    if star_omitted and getattr(star, "has_default", lambda: False)():
        if (default := _substitute_type_params(getattr(star, "__default__", None), bound)) is UNEXPANDED:
            return None
        bound[star] = (default,)
    else:
        bound[star] = args[star_at:star_end]
    bound.update((param, _normalize_param_arg(param, arg)) for param, arg in zip(after, args[star_end:], strict=True))
    return bound


def _substitute_type_params(
    value: RenderNode, bound: Mapping[TypeParam, RenderNode | tuple[RenderNode, ...]]
) -> RenderNode | UNEXPANDED:
    if isinstance(value, TypeVar | ParamSpec):
        return bound.get(value, value)
    if isinstance(value, TypeVarTuple) and value in bound:
        return UNEXPANDED
    if isinstance(value, list | tuple):
        if (items := _substitute_args(tuple(value), bound)) is None:
            return value
        return UNEXPANDED if items is UNEXPANDED else (list(items) if isinstance(value, list) else items)
    # a bare generic class or alias lists its own parameters, yet names the unsubscripted object itself
    if isinstance(value, type | str) or is_type_alias(value):
        return value
    return _substitute_compound(value, bound)


def _substitute_args(
    args: tuple[RenderNode, ...], bound: Mapping[TypeParam, RenderNode | tuple[RenderNode, ...]]
) -> tuple[RenderNode, ...] | UNEXPANDED | None:
    new_args: list[RenderNode] = []
    changed = False
    for item in args:
        if get_origin(item) is Unpack and isinstance(tvt := get_args(item)[0], TypeVarTuple):
            if tvt in bound:
                changed = True
                for element in cast("tuple[RenderNode, ...]", bound[tvt]):
                    new_args.extend(_unpack_star_item(element))
            else:
                new_args.append(item)
        else:
            if (substituted := _substitute_type_params(item, bound)) is UNEXPANDED:
                return UNEXPANDED
            if substituted is not item:
                changed = True
            new_args.append(substituted)
    return tuple(new_args) if changed else None


def _substitute_compound(
    value: RenderNode, bound: Mapping[TypeParam, RenderNode | tuple[RenderNode, ...]]
) -> RenderNode | UNEXPANDED:
    if (origin := get_origin(value)) is Callable and get_args(value):
        return _substitute_callable(value, bound)
    if origin is Concatenate:
        return _substitute_concatenate(value, bound)
    if (args := _subscript_args(value, origin)) is None or (new_args := _substitute_args(args, bound)) is None:
        return value
    return UNEXPANDED if new_args is UNEXPANDED else _rebuild_subscript(value, origin, new_args)


def _substitute_callable(
    value: RenderNode, bound: Mapping[TypeParam, RenderNode | tuple[RenderNode, ...]]
) -> RenderNode | UNEXPANDED:
    params_arg, ret_arg = get_args(value)
    new_params = _substitute_type_params(params_arg, bound)
    new_ret = _substitute_type_params(ret_arg, bound)
    if new_params is UNEXPANDED or new_ret is UNEXPANDED or not _is_param_expr(new_params):
        return UNEXPANDED
    return (typing.Callable if type(value).__module__ == "typing" else Callable)[  # ty: ignore[not-subscriptable]  # runtime Callable rebuild
        new_params, new_ret
    ]


def _substitute_concatenate(
    value: RenderNode, bound: Mapping[TypeParam, RenderNode | tuple[RenderNode, ...]]
) -> RenderNode | UNEXPANDED:
    *prefix, tail = get_args(value)
    new_prefix = _substitute_args(tuple(prefix), bound)
    new_tail = _substitute_type_params(tail, bound)
    if new_prefix is UNEXPANDED or new_tail is UNEXPANDED:
        return UNEXPANDED
    prefix_items = prefix if new_prefix is None else list(new_prefix)
    if isinstance(new_tail, list):
        return [*prefix_items, *new_tail]
    tail_args = get_args(new_tail) if get_origin(new_tail) is Concatenate else (new_tail,)
    try:
        return Concatenate[*prefix_items, *tail_args]
    except TypeError:
        return UNEXPANDED


def _subscript_args(value: RenderNode, origin: RenderNode) -> tuple[RenderNode, ...] | None:
    if origin is Literal:
        return None
    if origin is Annotated:
        return (get_args(value)[0],)
    if type(value) is GenericAlias or isinstance(value, UnionType) or origin in {Union, Unpack}:
        return get_args(value)
    if callable(getattr(value, "copy_with", None)) and isinstance(args := getattr(value, "__args__", None), tuple):
        return args
    return None


def _rebuild_subscript(value: RenderNode, origin: RenderNode, new_args: tuple[RenderNode, ...]) -> RenderNode:
    if type(value) is GenericAlias:
        rebuilt = GenericAlias(
            value.__origin__,  # ty: ignore[invalid-argument-type]  # any origin works at runtime
            new_args,
        )
        return cast(
            "RenderNode",
            Unpack[
                rebuilt  # ty: ignore[invalid-type-form]  # https://github.com/astral-sh/ty/issues/727
            ]
            if value.__unpacked__
            else rebuilt,
        )
    if isinstance(value, UnionType):
        return cast("RenderNode", reduce(or_, new_args))
    if origin is Union:
        # ruff:ignore[non-pep604-annotation-union]  # preserves Union on <3.14 and UnionType on 3.14+
        return Union[new_args]  # ty: ignore[not-subscriptable]  # runtime tuple of union members
    if origin is Annotated:
        return Annotated[new_args[0], *get_args(value)[1:]]
    if origin is Unpack:
        return cast("RenderNode", Unpack[new_args[0]])
    return value.copy_with(new_args)  # ty: ignore[unresolved-attribute]  # verified callable in _subscript_args


__all__ = [
    "UNEXPANDED",
    "alias_crossref",
    "alias_name_reference",
    "can_expand_alias",
    "expand_alias",
    "reaches_itself",
    "underlying_type_alias",
]
