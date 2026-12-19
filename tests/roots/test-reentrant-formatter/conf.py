from __future__ import annotations

from pathlib import Path
from sys import path
from typing import TYPE_CHECKING, Any

from sphinx_autodoc_typehints._docstring.handler import process_docstring

path.insert(0, str(Path(__file__).parent))

master_doc = "index"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx_autodoc_typehints",
]

if TYPE_CHECKING:
    from sphinx.application import Sphinx
    from sphinx.config import Config


def setup(app: Sphinx) -> None:
    """Install a formatter that documents a second object, re-entering the docstring handler."""

    def inner(flag: str) -> str: ...

    def formatter(annotation: Any, config: Config) -> None:  # ruff:ignore[unused-function-parameter]  # Sphinx calls the formatter with both arguments
        if annotation is bool:
            process_docstring(app, "function", "inner_mod.inner", inner, None, ["Inner.", "", ":return: it"])

    app.config.typehints_formatter = formatter
