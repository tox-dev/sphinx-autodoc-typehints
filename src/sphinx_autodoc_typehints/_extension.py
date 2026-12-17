"""
The top layer: `setup` wires the extension into Sphinx.

It registers the options, roles, directive, post-transform and event handlers, and installs the monkeypatches.
"""

from __future__ import annotations

__lazy_modules__ = [
    "docutils",
    "pathlib",
    "sphinx.domains.python",
    f"{__spec__.parent}._config",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._docstring",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._patches",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._render",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._resolve",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}._signature",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.version",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

from pathlib import Path
from typing import TYPE_CHECKING

from docutils import nodes
from sphinx.domains.python import PythonDomain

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
from ._resolve import IndexedPythonDomain, forget_reads
from ._signature import (
    add_type_params,
    process_bases,
    process_signature,
    render_header_types,
)
from .version import __version__

if TYPE_CHECKING:
    from docutils.nodes import Node
    from docutils.parsers.rst import states
    from sphinx.application import Sphinx
    from sphinx.config import Config


def setup(app: Sphinx) -> dict[str, bool | int | str]:
    """
    Register the configuration values, roles, directives and event handlers of the extension on `app`.

    :param app: the Sphinx application the extension registers itself with
    :returns: the metadata Sphinx reads, marking the extension safe to read and write in parallel
    """
    app.setup_extension("sphinx.ext.autodoc")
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
    app.connect("config-inited", _index_python_domain)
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


def _index_python_domain(app: Sphinx, _config: Config) -> None:
    if app.registry.domains["py"] is PythonDomain:
        app.add_domain(IndexedPythonDomain, override=True)


__all__ = [
    "setup",
]
