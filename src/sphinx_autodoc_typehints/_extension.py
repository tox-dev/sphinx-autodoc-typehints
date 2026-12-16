"""
The top layer: `setup` wires the extension into Sphinx.

It registers the options, roles, directive, post-transform and event handlers, and installs the monkeypatches.
"""

from __future__ import annotations

__lazy_modules__ = [
    "docutils",
    "sphinx.domains.python",
    "pathlib",
    f"{__spec__.parent}._config",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._docstring",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._patches",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._render",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._resolve",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._signature",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.version",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

from pathlib import Path
from typing import TYPE_CHECKING, cast, override

from docutils import nodes
from sphinx.domains.python import ObjectEntry, PythonDomain

from ._config import (
    OPTIONS,
    cache_annotated_description,
    cache_annotated_metadata,
    cache_fixup_module_name,
    cache_formatter,
    store_type_mapping,
    validate_config,
)
from ._docstring import (
    DEPRECATED_DIRECTIVE,
    DeprecatedDirective,
    mark_numpy_returns,
    note_attributes_before_napoleon,
    place_rtype,
    process_docstring,
)
from ._patches import (
    BUILDING,
    patch_autodoc_type_hints,
    patch_napoleon_attr_annotations,
    patch_overload_capture,
    patch_signature_lines,
)
from ._render import (
    ALIAS_CHOICE_ROLE,
    CONSTANT_ROLE,
    ENUM_MEMBER_ROLE,
    VALUE_ROLE,
    VALUE_STYLESHEET,
    AliasChoiceCollector,
    DeferAliasChoice,
    alias_choice_role,
    constant_role,
    enum_member_role,
    link_enum_member_owner,
    note_builder,
    unescape,
    value_role,
)
from ._resolve import forget_reads
from ._signature import (
    add_type_params,
    process_bases,
    process_signature,
    render_header_types,
)
from .version import __version__

if TYPE_CHECKING:
    from collections.abc import Set as AbstractSet

    from docutils.nodes import Node
    from docutils.parsers.rst import states
    from sphinx.application import Sphinx
    from sphinx.environment import BuildEnvironment


class _TypeIndexedPythonDomain(PythonDomain):
    """Python domain that indexes `type` entries by scope for alias lookups."""

    def __init__(self, env: BuildEnvironment) -> None:
        super().__init__(env)
        self.type_alias_entries: dict[str, dict[str, str]] = {}
        self._type_entries: dict[str, tuple[str, str, str]] = {}
        self._type_entries_by_doc: dict[str, set[str]] = {}
        for name in self.objects:
            self._refresh_type_entry(name)

    @override
    def note_object(
        self,
        name: str,
        objtype: str,
        node_id: str,
        aliased: bool = False,
        location: object | None = None,
    ) -> None:
        super().note_object(name, objtype, node_id, aliased, location)
        self._refresh_type_entry(name)

    @override
    def clear_doc(self, docname: str) -> None:
        for name in tuple(self._type_entries_by_doc.get(docname, ())):
            self._remove_type_entry(name)
        super().clear_doc(docname)

    @override
    def merge_domaindata(self, docnames: AbstractSet[str], otherdata: dict[str, object]) -> None:
        super().merge_domaindata(docnames, otherdata)
        objects = cast("dict[str, ObjectEntry]", otherdata["objects"])
        for name, entry in objects.items():
            if entry.docname in docnames:
                self._refresh_type_entry(name)

    def _refresh_type_entry(self, name: str) -> None:
        self._remove_type_entry(name)
        entry = self.objects.get(name)
        if entry is None or entry.objtype != "type":
            return
        scope, _, short_name = name.rpartition(".")
        self.type_alias_entries.setdefault(scope, {})[short_name] = name
        self._type_entries[name] = (scope, short_name, entry.docname)
        self._type_entries_by_doc.setdefault(entry.docname, set()).add(name)

    def _remove_type_entry(self, name: str) -> None:
        if (record := self._type_entries.pop(name, None)) is None:
            return
        scope, short_name, docname = record
        scope_entries = self.type_alias_entries[scope]
        del scope_entries[short_name]
        if not scope_entries:
            del self.type_alias_entries[scope]
        doc_entries = self._type_entries_by_doc[docname]
        doc_entries.remove(name)
        if not doc_entries:
            del self._type_entries_by_doc[docname]


def setup(app: Sphinx) -> dict[str, bool | int | str]:
    """
    Register the configuration values, roles, directives and event handlers of the extension on `app`.

    :param app: the Sphinx application the extension registers itself with
    :returns: the metadata Sphinx reads, marking the extension safe to read and write in parallel
    """
    app.setup_extension("sphinx.ext.autodoc")
    app.add_domain(_TypeIndexedPythonDomain, override=True)
    for option in OPTIONS:
        app.add_config_value(option.name, option.default, option.rebuild, option.types)
    app.add_role("sphinx_autodoc_typehints_type", _sphinx_autodoc_typehints_type_role)
    app.add_role(ALIAS_CHOICE_ROLE, alias_choice_role)
    app.add_role(ENUM_MEMBER_ROLE, enum_member_role)
    app.add_role(VALUE_ROLE, value_role)
    app.add_role(CONSTANT_ROLE, constant_role)
    app.add_static_dir(Path(__file__).parent / "_static")
    app.add_css_file(VALUE_STYLESHEET)
    app.add_directive(DEPRECATED_DIRECTIVE, DeprecatedDirective)
    app.add_post_transform(DeferAliasChoice)
    app.add_env_collector(AliasChoiceCollector)
    app.connect("config-inited", cache_fixup_module_name)
    app.connect("config-inited", cache_formatter)
    app.connect("config-inited", cache_annotated_description)
    app.connect("config-inited", cache_annotated_metadata)
    app.connect("builder-inited", note_builder)
    # after intersphinx, at the default priority, had its chance to link the member itself
    app.connect("missing-reference", link_enum_member_owner, priority=900)
    app.connect("env-before-read-docs", validate_config)
    app.connect("env-before-read-docs", store_type_mapping)
    app.connect("autodoc-process-signature", process_signature)
    app.connect("autodoc-process-bases", process_bases)
    # napoleon and numpydoc rewrite the docstring between these, at the default priority of 500; above it the fields
    # they write exist whichever order `extensions` lists them in
    app.connect("autodoc-process-docstring", note_attributes_before_napoleon, priority=499)
    app.connect("autodoc-process-docstring", mark_numpy_returns, priority=499)
    app.connect("autodoc-process-docstring", process_docstring, priority=501)
    # before Sphinx groups the fields by type, and before autodoc merges the type hints into them
    app.connect("object-description-transform", place_rtype, priority=400)
    app.connect("object-description-transform", add_type_params)
    app.connect("object-description-transform", render_header_types)
    patch_overload_capture()
    patch_signature_lines()
    patch_autodoc_type_hints()
    patch_napoleon_attr_annotations()
    # `builder-inited` fires while the app is created, so an app never built would count as building for good
    app.connect("env-before-read-docs", lambda sphinx_app, _env, _docnames: BUILDING.add(id(sphinx_app)))
    # a module edited and imported again since the last build in this process finds other stubs and binds other names
    app.connect("env-before-read-docs", lambda _sphinx_app, _env, _docnames: forget_reads())
    app.connect("build-finished", lambda sphinx_app, _exception: BUILDING.discard(id(sphinx_app)))
    return {
        "version": __version__,
        "env_version": 1,
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }


def _sphinx_autodoc_typehints_type_role(
    _role: str,
    _rawtext: str,
    text: str,
    lineno: int,
    inliner: states.Inliner,
    _options: dict[str, object]  # simplint: ignore[imprecise-annotation]  # docutils options vary
    | None = None,
    _content: list[str] | None = None,
) -> tuple[list[Node], list[Node]]:
    # a type is inline text, a block parse would turn one such as `- item` into a list
    children, messages = inliner.parse(unescape(text), lineno, inliner, inliner.parent)
    return [nodes.inline(text, "", *children, classes=["sphinx_autodoc_typehints-type"])], messages


__all__ = [
    "setup",
]
