"""`regops openapi`: write the API's OpenAPI schema to `frontend/openapi.json` (SPEC-006), the file the UI's
TypeScript types are generated from. A test fails while the committed file differs from the app's schema."""

from __future__ import annotations

from typing import Annotated

import typer

from .cases import at_root


def openapi(
    out: Annotated[str, typer.Option("--out", help="Where to write it, from the repository root.")] = (
        "frontend/openapi.json"
    ),
) -> None:
    """Write the API's OpenAPI schema (no database, Redis or settings needed)."""
    from ..api.openapi import dumps, schema

    path = at_root(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(schema()), encoding="utf-8")
    typer.echo(f"wrote {path}")
