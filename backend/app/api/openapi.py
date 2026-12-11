"""The OpenAPI schema of the API (SPEC-006): what the UI's TypeScript types are generated from.

FastAPI builds the schema from the routes. Two things it cannot see are added here, once per app:

- The events route streams `step` events carrying `RunEventOut` and one `end` event carrying `InvestigationOut`. An
  SSE route puts neither into `components.schemas`, so the generated types would miss them: their schemas are added
  and the stream's item schema names them.
- The events route's error answers (404, 422) are JSON, not an event stream.

`schema()` builds the app with placeholder settings and never starts its lifespan, so it makes no connection and
needs no `.env`: `regops openapi` writes it to `frontend/openapi.json`, and a test compares that file with it.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from pydantic.json_schema import models_json_schema

from .schemas import InvestigationOut, RunEventOut

EVENTS_PATH = "/api/v1/investigations/{run_id}/events"
REF = "#/components/schemas/{model}"


def _sse_item(event: str, model: str, with_id: bool) -> dict[str, Any]:
    props: dict[str, Any] = {
        "event": {"const": event},
        "data": {
            "type": "string",
            "contentMediaType": "application/json",
            "contentSchema": {"$ref": REF.format(model=model)},
        },
    }
    if with_id:
        props["id"] = {"type": "string", "description": "The step's `seq`; send it back as `Last-Event-ID`."}
    return {"type": "object", "properties": props, "required": sorted(props)}


def build(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
    _, defs = models_json_schema(
        [(RunEventOut, "serialization"), (InvestigationOut, "serialization")], ref_template=REF
    )
    components = schema.setdefault("components", {}).setdefault("schemas", {})
    for name, body in defs.get("$defs", {}).items():
        components.setdefault(name, body)
    op = schema["paths"][EVENTS_PATH]["get"]
    op["responses"]["200"]["content"] = {
        "text/event-stream": {
            "itemSchema": {
                "oneOf": [_sse_item("step", "RunEventOut", True), _sse_item("end", "InvestigationOut", False)]
            }
        }
    }
    for code, resp in op["responses"].items():
        if code != "200":
            resp["content"] = {"application/json": resp["content"]["text/event-stream"]}
    app.openapi_schema = schema
    return schema


def install(app: FastAPI) -> None:
    app.openapi = lambda: build(app)  # type: ignore[method-assign]


def schema() -> dict[str, Any]:
    """The app's schema, built with placeholder settings; the lifespan never runs, so nothing is connected."""
    from ..config import Settings
    from .main import create_app

    placeholder = Settings(
        cookie_secret="openapi-export", database_url="postgresql://openapi-export", redis_url="redis://openapi-export"
    )
    return create_app(placeholder, enqueue=lambda run_id: None).openapi()


def dumps(data: dict[str, Any]) -> str:
    """The committed form of the schema: sorted keys, two-space indent, a trailing newline."""
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
