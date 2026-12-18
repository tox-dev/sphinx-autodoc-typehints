"""
The type hints of a documented object, backfilled from a type comment or a stub when it carries none.

It also types a C data descriptor from the stub of its class.
"""

from __future__ import annotations

__lazy_modules__ = [
    "ast",
    "functools",
    "inspect",
    "operator",
    "sphinx_autodoc_typehints._resolve.source",
    "types",
    f"{__spec__.parent.rsplit('.', 1)[0]}._refs",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._warnings",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.backfill.stubs.context",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.backfill.stubs.extract",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.backfill.stubs.find",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.backfill.type_comments",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.evaluate.expression",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.evaluate.type_hints",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.generics",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.overlay",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.parse",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.run",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

from ast import AnnAssign, ClassDef, FunctionDef, If, Name, stmt, unparse
from functools import reduce
from inspect import get_annotations, getmodule, isclass, isroutine
from operator import or_
from types import GenericAlias, GetSetDescriptorType, MemberDescriptorType, ModuleType, UnionType
from typing import TYPE_CHECKING, NewType, ParamSpec, TypeVar, TypeVarTuple, Union, get_origin

from .._refs import is_type_alias  # simplint: ignore[private-import-path]  # init cycle
from .._warnings import warn  # simplint: ignore[private-import-path]  # init cycle
from .backfill.stubs.context import stub_context, type_parameters
from .backfill.stubs.extract import find_ast_node, stub_annotations
from .backfill.stubs.find import parse_stub_ast, stub_path
from .backfill.type_comments import backfill_type_hints
from .evaluate.expression import resolve_string_annotations, unevaluated_annotations
from .evaluate.type_hints import type_hints
from .generics import type_params_of
from .guards.overlay import SHADOWED_BY_GUARD, annotation_globals, guarded_names
from .guards.parse import guard_binds
from .guards.run import guard_bound, resolve_type_guarded_imports
from .source import function_annotations

if TYPE_CHECKING:
    from ast import AsyncFunctionDef
    from collections.abc import Callable, Mapping, Sequence

    from . import Documented, Hint, TypeParam


def get_all_type_hints(
    autodoc_mock_imports: list[str],
    # any documented callable, method or class, may lack hints
    obj: Callable[..., object],  # simplint: ignore[callable-ellipsis]
    name: str,
    localns: Mapping[str, Documented],
    *,
    use_type_comments: bool = True,
) -> dict[str, Hint]:
    """
    Return the type hints of `obj`, documented as `name`, backfilled from type comments or a stub when it has none.

    The annotations of `obj` stay as they were, as the object belongs to the user and other code reads them.
    """
    if result := resolve_annotations(autodoc_mock_imports, obj, name, localns):
        return result
    stub_obj = obj
    if isclass(obj):
        if obj.__init__ is not object.__init__:
            stub_obj = obj.__init__
        elif obj.__new__ is not object.__new__:
            stub_obj = obj.__new__
    stub_localns, crossrefs, owner_module = (
        stub_context(stub_obj, name)
        if not (result := backfill_type_hints(stub_obj, name) if use_type_comments else {})
        and (result := stub_annotations(stub_obj, name))
        else ({}, {}, "")
    )

    def resolve(hints: dict[str, str], overload_parameters: dict[str, TypeParam]) -> dict[str, Hint]:
        try:
            runtime = obj.__annotations__
            obj.__annotations__ = hints
        except (AttributeError, TypeError):
            return resolve_string_annotations(obj, hints, combined_localns | overload_parameters, owner_module)
        try:
            return resolve_annotations(
                autodoc_mock_imports, obj, name, combined_localns, overload_parameters=overload_parameters
            )
        finally:
            obj.__annotations__ = runtime

    combined_localns = {**stub_localns, **localns, **crossrefs}
    if not isinstance(result, list):
        return resolve(result, {})
    return _resolve_stub_overloads(result, resolve)


def resolve_annotations(
    autodoc_mock_imports: list[str],
    obj: Documented,
    name: str,
    localns: Mapping[str, Documented],
    *,
    overload_parameters: Mapping[str, TypeParam] | None = None,
) -> dict[str, Hint]:
    """Resolve the annotations `obj` itself carries, without backfilling it from a stub or type comments."""
    resolve_type_guarded_imports(autodoc_mock_imports, obj)
    # a class reads the guard of the module defining each of its bases in that base's globals, not in shared locals
    scope = {**({} if isclass(obj) else guarded_names(obj)), **_build_localns(obj, localns)}
    scope.update(overload_parameters or {})
    try:
        if getattr(obj, "__no_type_check__", False):
            # typing.get_type_hints returns {} for a @typing.no_type_check target, while inspect.get_annotations still
            # reads its annotations for the rendered docs (#680)
            return get_annotations(obj, locals=scope, eval_str=True)
        # copied into a dict that also takes what the fallback leaves unevaluated, as a dict is invariant in its values
        return dict(type_hints(obj, annotation_globals(obj) if hasattr(obj, "__globals__") else None, scope))
    except RecursionError:
        return {}
    except Exception as exc:  # ruff:ignore[catch-exception-or-base-exception]  # an annotation runs user code, which may raise anything
        # `_t.Alias` can name an attribute bound only by `_t`'s type guard
        if (
            isinstance(exc, AttributeError)
            and isinstance(module := exc.obj, ModuleType)
            and exc.name
            and guard_binds(module, {exc.name})
        ):
            if module.__name__ not in SHADOWED_BY_GUARD:
                with guard_bound(autodoc_mock_imports, module):
                    return resolve_annotations(
                        autodoc_mock_imports, obj, name, localns, overload_parameters=overload_parameters
                    )
        elif isinstance(exc, NameError | AttributeError | SyntaxError):
            warn(
                "forward_reference",
                'Cannot resolve forward reference in type annotations of "%s" (module %s): %s',
                name,
                getattr(obj, "__module__", "?"),
                exc,
                at=obj,
            )
        return resolve_string_annotations(obj, unevaluated_annotations(obj), scope)


def _build_localns(obj: Documented, localns: Mapping[str, Documented]) -> dict[str, Documented]:
    result = dict(localns)
    result.update({param.__name__: param for param in type_params_of(obj, legacy=False)})
    parts = (getattr(obj, "__qualname__", "") or "").split(".")
    if len(parts) <= 1:
        return result
    current = _enter_scopes(obj, parts[:-1], result)
    if isroutine(obj) and isclass(current):
        # nested classes, type variables and aliases resolve as they do when annotations evaluate at definition, but
        # other members (a method named list, a field defaulting to None) must not shadow the module globals
        # get_type_hints resolves against
        result = {
            **{
                key: value
                for key, value in vars(current).items()
                if isclass(value)
                or isinstance(value, TypeVar | ParamSpec | TypeVarTuple | NewType)
                or get_origin(value) is not None
                or is_type_alias(value)
            },
            **result,
        }
    return result


def _enter_scopes(obj: Documented, parts: Sequence[str], result: dict[str, Documented]) -> Documented:
    if not (namespace := (module.__dict__ if (module := getmodule(obj)) else getattr(obj, "__globals__", None))):
        return None
    current: Documented = None
    for part in parts:
        current = (
            (namespace if current is None else current.__dict__).get(part)
            if current is None or hasattr(current, "__dict__")
            else None
        )
        if current is None:
            break
        if isclass(current):
            result[part] = current
        result.update({param.__name__: param for param in type_params_of(current, legacy=False)})
    return current


def _resolve_stub_overloads(
    variants: list[FunctionDef | AsyncFunctionDef],
    resolve: Callable[[dict[str, str], dict[str, TypeParam]], dict[str, Hint]],
) -> dict[str, Hint]:
    annotations = [function_annotations(node) for node in variants]
    shared = [key for key in annotations[0] if all(key in hints for hints in annotations)]
    parameters: dict[tuple[str, type], TypeParam] = {}
    resolved: list[dict[str, Hint]] = []
    for node, hints in zip(variants, annotations, strict=True):
        overload_parameters: dict[str, TypeParam] = {}
        for key, parameter in type_parameters(node).items():
            # Reusing the same parameter keeps repeated declarations from rendering as T | T.
            overload_parameters[key] = parameters.setdefault((key, type(parameter)), parameter)
        resolved.append(resolve({key: hints[key] for key in shared}, overload_parameters))
    merged: dict[str, Hint] = {}
    for key in shared:
        if any(key not in hints for hints in resolved):
            continue
        members = tuple(hints[key] for hints in resolved)
        if any(isinstance(member, str) for member in members):
            merged[key] = " | ".join(dict.fromkeys(hints[key] for hints in annotations))
        elif all(type(member) in {type, GenericAlias, UnionType} for member in members):
            # Before Python 3.14 the renderer distinguishes X | Y from typing.Union[X, Y].
            merged[key] = reduce(or_, members)
        else:
            # A mock can reject | and a metaclass can redefine it.
            merged[key] = Union[*members]  # ty: ignore[invalid-type-form]  # https://github.com/astral-sh/ty/issues/727
    return merged


def get_descriptor_type_hint(obj: GetSetDescriptorType | MemberDescriptorType) -> Hint | None:
    """
    Return the type the stub of its class gives a C data descriptor, `None` when it gives none.

    Getset and member descriptors carry no annotations at runtime, so only the stub of the owning class types them, by
    the return annotation of a `@property` or by an annotated assignment of the same name in the class body. The
    backfill working from signatures skips these objects, as they are not callable. Evaluating the annotation in the
    namespace of the stub resolves aliases and forward references the way it does for a function signature.
    """
    if (path := stub_path(obj)) is None or (tree := parse_stub_ast(path)) is None:
        return None
    if not isinstance(node := find_ast_node(tree.body, obj.__objclass__.__qualname__.split(".")), ClassDef):
        return None
    members: list[stmt] = list(node.body)
    while members:
        member = members.pop()
        if isinstance(member, If):
            # stubs guard members behind `if sys.version_info >= ...` blocks (numpy's ndarray does)
            members.extend(member.body)
            members.extend(member.orelse)
            continue
        if isinstance(member, AnnAssign) and isinstance(member.target, Name) and member.target.id == obj.__name__:
            annotation = unparse(member.annotation)
            break
        if not isinstance(member, FunctionDef) or member.name != obj.__name__ or member.returns is None:
            continue
        if any(isinstance(decorator, Name) and decorator.id == "property" for decorator in member.decorator_list):
            annotation = unparse(member.returns)
            break
    else:
        return None
    localns, crossrefs, owner_module = stub_context(obj)
    return resolve_string_annotations(obj, {"return": annotation}, localns | crossrefs, owner_module)["return"]


__all__ = [
    "get_all_type_hints",
    "get_descriptor_type_hint",
    "resolve_annotations",
]
