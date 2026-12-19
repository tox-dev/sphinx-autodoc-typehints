"""Adds the fields about the object as a whole, such as its overloads and the member it overrides."""

from __future__ import annotations

__lazy_modules__ = [
    "functools",
    "inspect",
    "sphinx.util.inspect",
    f"{__spec__.parent.rsplit('.', 1)[0]}._documented",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._objects",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._render",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._resolve",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent.rsplit('.', 1)[0]}._state",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
    f"{__spec__.parent}.parameters",  # ty: ignore[unresolved-attribute]  # imported modules have a spec
]

from functools import partial
from inspect import Parameter, Signature, isclass, signature
from typing import TYPE_CHECKING

from sphinx.util.inspect import object_description

from .._documented import (  # simplint: ignore[private-import-path]  # root API stays unchanged
    OVERLOADED_KINDS,
    as_written,
    documenting_class,
    overload_skip,
    resolved_type_hints,
    typed_overloads,
)
from .._objects import (  # simplint: ignore[private-import-path]  # init cycle
    documented_owner,
    stored_name,
    unwrapped,
)
from .._render import (  # simplint: ignore[private-import-path]  # root API stays unchanged
    as_field_type,
    fixup_module_name,
    inventory,
    value_markup,
)
from .._resolve import (  # simplint: ignore[private-import-path]  # root API stays unchanged
    bound_type_args,
    resolve_overloads,
)
from .._state import written_signatures  # simplint: ignore[private-import-path]  # init cycle
from .parameters import VARIADIC_STARS

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from sphinx.application import Sphinx

    from .._documented import (  # simplint: ignore[private-import-path]  # root API stays unchanged
        Entry,
    )
    from . import Documented, Hint, WrittenTypeAlias


def inject_overloads(
    entry: Entry,
    obj: Callable[  # simplint: ignore[callable-ellipsis]  # autodoc documents any callable, function or method
        ..., object
    ],
    lines: list[str],
) -> bool:
    """
    List the overloads of `obj`, the callable `entry` documents, below the summary, and return whether it has some.

    With `typehints_use_signature` the signature lines show them instead, so they are only reported.
    """
    app, what, name = entry.app, entry.what, entry.name
    # strip the directive first, as it must not show even where overloads are not rendered
    if (
        directive_at := next((at for at, line in enumerate(lines) if line.strip() == ":no-overloads:"), None)
    ) is not None:
        del lines[directive_at]
        return False
    if (
        what not in OVERLOADED_KINDS
        or not app.config.typehints_document_overloads
        or (overloads := resolve_overloads(obj)) is None
    ):
        return False
    # the signature lines show them then, unless a written signature took their place
    if app.config.typehints_use_signature and name not in written_signatures(app.env):
        return True
    # a class documents its constructor's overloads, which return the instance like the class signature shows
    if isclass(entry.obj):
        overloads = [overload.replace(return_annotation=Signature.empty) for overload in overloads]
    arguments = bound_type_args(*documenting_class(name, entry.obj))
    render = partial(as_field_type, config=app.config)
    listed = ["", ":Overloads:"]
    for parameters, hints in typed_overloads(app, name, obj, overloads, overload_skip(entry), arguments):
        listed.append(_overload_line(parameters, hints, render))
    summary_at = summary_end(lines)
    lines[summary_at:summary_at] = [*listed, ""]
    return True


def _overload_line(
    parameters: list[Parameter],
    hints: Mapping[str, Hint | WrittenTypeAlias],
    render: Callable[[Hint | WrittenTypeAlias], str],
) -> str:
    entries = _overload_parameters(parameters, hints, render)
    returned = (
        f" → {return_type}"
        if (return_hint := hints["return"]) is not Signature.empty and (return_type := render(return_hint))
        else ""
    )
    return f"   * {', '.join(entries) or '()'}{returned}"


def _overload_parameters(
    parameters: list[Parameter],
    hints: Mapping[str, Hint | WrittenTypeAlias],
    render: Callable[[Hint | WrittenTypeAlias], str],
) -> list[str]:
    entries: list[str] = []
    for at, param in enumerate(parameters):
        if param.kind is param.KEYWORD_ONLY and (
            not at or parameters[at - 1].kind in {param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD}
        ):
            entries.append("\\*")
        hint = hints[param.name]
        entries.append(
            f"**{VARIADIC_STARS.get(param.kind.name, '')}{param.name}**"
            f"{f' ({typed})' if hint is not Parameter.empty and (typed := render(hint)) else ''}"
            f"{'' if param.default is param.empty else f' = {value_markup(object_description(param.default))}'}"
        )
        if param.kind is param.POSITIONAL_ONLY and (
            at + 1 == len(parameters) or parameters[at + 1].kind is not param.POSITIONAL_ONLY
        ):
            entries.append("/")
    return entries


def summary_end(lines: list[str]) -> int:
    """Return the index past the summary paragraph, so overloads land below it and autosummary still reads it (#730)."""
    if (start := next((i for i, line in enumerate(lines) if line.strip()), None)) is None:
        return len(lines)
    end = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    if not lines[end - 1].rstrip().endswith("::"):
        return end
    # a summary introducing a literal block owns the indented lines after it, so nothing can go between them
    return next((i for i in range(end, len(lines)) if lines[i].strip() and not lines[i][:1].isspace()), len(lines))


def inject_setter_type(
    app: Sphinx, name: str, obj: Documented, getter_hints: Mapping[str, Hint], lines: list[str]
) -> None:
    """Show the type a property's setter accepts where it differs from the getter's, the one its header shows."""
    if not isinstance(obj, property) or obj.fset is None or any(line.startswith(":Setter accepts:") for line in lines):
        return
    # property() takes any object as its setter, and pygments passes a docstring there
    if not callable(setter := unwrapped(obj.fset)):
        return
    try:
        parameters = list(signature(setter).parameters)
    except (ValueError, TypeError):
        return
    if not parameters:
        return
    resolved = resolved_type_hints(app, name, setter, setter, setter)
    param = parameters[-1]
    accepted = resolved.types.get(param, Parameter.empty)
    if accepted is Parameter.empty:
        return
    try:
        matches_getter = accepted == getter_hints.get("return", Parameter.empty)
    except Exception:  # ruff:ignore[catch-exception-or-base-exception]  # annotation metadata may define arbitrary equality
        matches_getter = False
    if matches_getter is True or not (
        accepted_type := as_field_type(
            as_written(accepted, resolved.written_as.get(param)), app.config, kind="parameter"
        )
    ):
        return
    lines.extend(["", f":Setter accepts: {accepted_type}"])


def inject_override(
    app: Sphinx,
    what: str,
    name: str,
    obj: Callable[..., object],  # simplint: ignore[callable-ellipsis]  # a method or property of any signature
    lines: list[str],
) -> None:
    if what not in {"method", "property"} or getattr(obj, "__override__", False) is not True:
        return
    owner, attribute = documented_owner(name)
    if not isinstance(owner, type):
        return
    stored = stored_name(owner, attribute)
    # an inherited member overrides what its defining class's bases define, not what that class itself does
    if (base := next(iter([klass for klass in owner.__mro__ if stored in klass.__dict__][1:]), None)) is None:
        return
    target = f"{fixup_module_name(app.config, base.__module__)}.{base.__qualname__}.{attribute}"
    linked_owner = base
    roles = ("py:property", "py:attribute") if what == "property" else ("py:method",)
    targets = inventory(app.env)
    for klass in owner.__mro__[1 : owner.__mro__.index(base) + 1]:
        candidate = f"{fixup_module_name(app.config, klass.__module__)}.{klass.__qualname__}.{attribute}"
        if any(candidate in targets.get(role, {}) for role in roles):
            target = candidate
            linked_owner = klass
            break
    # the class names which override this is, a bare member name would not; an explicit title keeps the parentheses
    # Sphinx adds to a bare method reference out of it
    label = target if app.config.typehints_fully_qualified else f"{linked_owner.__qualname__}.{attribute}"
    lines.extend(["", f":Overrides: :py:{'attr' if what == 'property' else 'meth'}:`{label} <{target}>`"])


__all__ = [
    "inject_overloads",
    "inject_override",
    "inject_setter_type",
    "summary_end",
]
