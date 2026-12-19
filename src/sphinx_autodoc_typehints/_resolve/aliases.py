"""
Alias names for annotations.

They come from `autodoc_type_aliases`, the documented `py:type` entries, and module-level aliases such as
`Count = int` that the source writes an annotation as.
"""

from __future__ import annotations

__lazy_modules__ = [
    "sphinx.domains.python",
    f"{__spec__.parent.rsplit('.', 1)[0]}._objects",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._refs",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.overlay",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.guards.run",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.source",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

from typing import TYPE_CHECKING, override

from sphinx.domains.python import PythonDomain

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
    from collections.abc import Iterable, Iterator, Mapping
    from collections.abc import Set as AbstractSet

    from docutils.nodes import Node
    from sphinx.domains.python import ModuleEntry, ObjectEntry
    from sphinx.environment import BuildEnvironment

    from . import Documented, Hint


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
    domain = env.domains.python_domain
    py_objects = domain.objects
    for short_name, qualified_name in _documented_alias_candidates(domain, module_prefix):
        if qualified_name in alias_lookup_names(module_prefix, short_name, guarded=guarded):
            localns[short_name] = MyTypeAliasForwardRef(short_name, crossref=True)
    # under PEP 649 the annotations run on first access and may fail, naming what only a TYPE_CHECKING block binds or
    # subscripting a class that is not generic
    try:
        raw_annotations = getattr(obj, "__annotations__", {})
    except Exception:  # ruff:ignore[catch-exception-or-base-exception]  # an annotation runs user code, which may raise anything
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


def _documented_alias_candidates(domain: PythonDomain, module_prefix: str) -> Iterator[tuple[str, str]]:
    scopes = set(enclosing_scopes(module_prefix))
    if isinstance(domain, IndexedPythonDomain):
        yield from domain.aliases_in_scopes(scopes)
    else:
        for qualified_name, entry in domain.objects.items():
            if entry.objtype == "type":
                scope, _, short_name = qualified_name.rpartition(".")
                if scope in scopes:
                    yield short_name, qualified_name


class IndexedPythonDomain(PythonDomain):
    def __init__(self, env: BuildEnvironment) -> None:
        super().__init__(env)
        self._types_by_scope: dict[str, dict[str, ObjectEntry]] = {}
        self._types_by_doc: dict[str, set[str]] = {}
        for name, entry in self.objects.items():
            self._refresh_type_entry(name, entry)

    def _refresh_type_entry(self, name: str, entry: ObjectEntry) -> None:
        scope = name.rpartition(".")[0]
        self._remove_type_entry(scope, name)
        if entry.objtype == "type":
            self._types_by_scope.setdefault(scope, {})[name] = entry
            self._types_by_doc.setdefault(entry.docname, set()).add(name)

    def _remove_type_entry(self, scope: str, name: str) -> None:
        if (entries := self._types_by_scope.get(scope)) is None or (entry := entries.pop(name, None)) is None:
            return
        if not entries:
            del self._types_by_scope[scope]
        doc_entries = self._types_by_doc[entry.docname]
        doc_entries.remove(name)
        if not doc_entries:
            del self._types_by_doc[entry.docname]

    def aliases_in_scopes(self, scopes: Iterable[str]) -> Iterator[tuple[str, str]]:
        for scope in scopes:
            for name in self._types_by_scope.get(scope, {}):
                yield name.rpartition(".")[2], name

    @override
    def note_object(
        self,
        name: str,
        objtype: str,
        node_id: str,
        aliased: bool = False,
        location: str | tuple[str, int] | Node | None = None,
    ) -> None:
        super().note_object(name, objtype, node_id, aliased, location)
        self._refresh_type_entry(name, self.objects[name])

    @override
    def clear_doc(self, docname: str) -> None:
        for name in tuple(self._types_by_doc.get(docname, ())):
            self._remove_type_entry(name.rpartition(".")[0], name)
        super().clear_doc(docname)

    @override
    def merge_domaindata(
        self, docnames: AbstractSet[str], otherdata: dict[str, Mapping[str, ObjectEntry | ModuleEntry]]
    ) -> None:
        super().merge_domaindata(docnames, otherdata)
        for name, entry in otherdata["objects"].items():
            if entry.docname in docnames:
                self._refresh_type_entry(name, self.objects[name])


def written_type_alias(written: str, value: Hint, namespace: Mapping[str, Documented]) -> WrittenTypeAlias | None:
    """Return the module-level alias an annotation `written` as its bare name names, if it evaluated to `value`."""
    if written.startswith("_") or written not in namespace or namespace[written] is not value:
        return None
    # Sphinx knows which aliases the project documents only after reading every document, so rendering decides
    return WrittenTypeAlias(written, value)


__all__ = [
    "IndexedPythonDomain",
    "type_alias_namespace",
    "written_type_alias",
]
