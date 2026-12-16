"""
Alias names for annotations.

They come from `autodoc_type_aliases`, the documented `py:type` entries, and module-level aliases such as
`Count = int` that the source writes an annotation as.
"""

from __future__ import annotations

__lazy_modules__ = [
    f"{__spec__.parent.rsplit('.', 1)[0]}._objects",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._refs",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.overlay",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.run",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.source",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

from typing import TYPE_CHECKING, Protocol, cast

from .._objects import (  # simplint: ignore[private-import-path]  # init cycle
    alias_lookup_names,
    enclosing_scopes,
)
from .._refs import (  # simplint: ignore[private-import-path]  # init cycle
    MyTypeAliasForwardRef,
    WrittenTypeAlias,
)
from .guards.overlay import annotation_globals, guarded_names
from .guards.run import resolve_type_guarded_imports
from .source import written_annotations

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sphinx.environment import BuildEnvironment

    from . import Documented, Hint


class _TypeIndexedPythonDomain(Protocol):  # simplint: ignore[missing-from-all]  # module-local type
    type_alias_entries: Mapping[str, Mapping[str, str]]


def type_alias_namespace(
    type_aliases: Mapping[str, str], obj: Documented, module_prefix: str, env: BuildEnvironment | None
) -> tuple[dict[str, MyTypeAliasForwardRef], dict[str, WrittenTypeAlias]]:
    """
    Return the names the annotations of `obj` resolve to an alias, and the annotations written as an alias.

    The annotations of `obj` add nothing to either when reading them fails.
    """
    localns = {name: MyTypeAliasForwardRef(value, configured=True) for name, value in type_aliases.items()}
    if env is None:
        return localns, {}
    resolve_type_guarded_imports(env.config.autodoc_mock_imports, obj)
    guarded = guarded_names(obj)
    python_domain = cast("_TypeIndexedPythonDomain", env.domains.python_domain)
    py_objects = env.domains.python_domain.objects
    localns.update(
        _documented_type_aliases(python_domain, set(enclosing_scopes(module_prefix)), module_prefix, guarded)
    )
    # under PEP 649 the annotations run on first access and may fail, naming what only a TYPE_CHECKING block binds or
    # subscripting a class that is not generic
    try:
        raw_annotations = getattr(obj, "__annotations__", {})
    except Exception:  # ruff:ignore[blind-except]  # an annotation runs user code, which may raise anything
        return localns, {}
    if not raw_annotations:
        return localns, {}
    obj_globals = annotation_globals(obj) if hasattr(obj, "__globals__") else {}
    # an alias evaluates to the object it names (`Count = int`), so only the annotation as written tells them apart;
    # a module or class holds no globals to find the alias in, so its source is not worth parsing
    written = written_annotations(obj) if obj_globals else {}
    written_as: dict[str, WrittenTypeAlias] = {}
    for name, annotation in raw_annotations.items():
        if isinstance(annotation, str):
            if any(
                candidate in py_objects and py_objects[candidate].objtype == "type"
                for candidate in alias_lookup_names(module_prefix, annotation, guarded=guarded)
            ):
                localns[annotation] = MyTypeAliasForwardRef(annotation, crossref=True)
        elif (
            (source := written.get(name))
            and (source not in guarded or alias_lookup_names(module_prefix, source, guarded=guarded))
            and (alias := written_type_alias(source, annotation, obj_globals))
        ):
            written_as[name] = alias
    return localns, written_as


def _documented_type_aliases(
    python_domain: _TypeIndexedPythonDomain,
    scopes: set[str],
    module_prefix: str,
    guarded: Mapping[str, object],
) -> dict[str, MyTypeAliasForwardRef]:
    return {
        short_name: MyTypeAliasForwardRef(short_name, crossref=True)
        for scope in scopes
        for short_name, qualified_name in python_domain.type_alias_entries.get(scope, {}).items()
        if qualified_name in alias_lookup_names(module_prefix, short_name, guarded=guarded)
    }


def written_type_alias(written: str, value: Hint, namespace: Mapping[str, Documented]) -> WrittenTypeAlias | None:
    """Return the module-level alias an annotation `written` as its bare name names, if it evaluated to `value`."""
    if written.startswith("_") or written not in namespace or namespace[written] is not value:
        return None
    # Sphinx knows which aliases the project documents only after reading every document, so rendering decides
    return WrittenTypeAlias(written, value)


__all__ = [
    "type_alias_namespace",
    "written_type_alias",
]
