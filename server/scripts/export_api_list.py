#!/usr/bin/env python3
"""Write the API's endpoint list into the app, for the /docs page to show when no server answers, and the shape of each
request (query parameters, body fields) for the page's request examples.

    cd server && python -m scripts.export_api_list

The list is read from the API's own OpenAPI description, the same way the running server builds it for /docs, so it is
the real set of endpoints. Run it after adding, removing or renaming an endpoint; tests/test_docs.py fails until you do.
"""

import json
from pathlib import Path

from fastapi import FastAPI

from app.main import API_VERSION, create_app
from app.services.docs import api_groups

TARGET = Path(__file__).resolve().parents[2] / "app" / "src" / "features" / "docs" / "apiList.json"


def _type(schema: dict, spec: dict) -> str:
    """A field's type in one word: string, integer, number, boolean, array, object or file (an upload)."""
    if "$ref" in schema:
        return _type(spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]], spec)
    if schema.get("format") == "binary" or schema.get("contentMediaType") == "application/octet-stream":
        return "file"
    for option in schema.get("anyOf", []) + schema.get("oneOf", []):
        if option.get("type") != "null":
            return _type(option, spec)
    if schema.get("type") == "array" and _type(schema.get("items", {}), spec) == "file":
        return "file"
    return schema.get("type", "object") if "enum" not in schema else "string"


def _fields(schema: dict, spec: dict) -> list[dict]:
    if "$ref" in schema:
        schema = spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
    required = set(schema.get("required", []))
    return [
        {"name": name, "type": _type(field, spec), "required": name in required}
        for name, field in schema.get("properties", {}).items()
    ]


def request_shapes(app: FastAPI) -> dict:
    """For each endpoint that takes input: its query parameters and its body (JSON or a form with files), with the name
    and type of each field and whether it is required. The /docs page writes its request examples from this."""
    spec = app.openapi()
    shapes: dict[str, dict] = {}
    for path, methods in sorted(spec.get("paths", {}).items()):
        for method, operation in methods.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            query = [
                {"name": p["name"], "type": _type(p.get("schema", {}), spec), "required": bool(p.get("required"))}
                for p in operation.get("parameters", [])
                if p.get("in") == "query"
            ]
            content = operation.get("requestBody", {}).get("content", {})
            body = None
            if "multipart/form-data" in content:
                body = {"kind": "form", "fields": _fields(content["multipart/form-data"].get("schema", {}), spec)}
            elif "application/json" in content:
                body = {"kind": "json", "fields": _fields(content["application/json"].get("schema", {}), spec)}
            if query or body:
                shapes[f"{method.upper()} {path}"] = {"query": query, "body": body}
    return shapes


def endpoint_list() -> dict:
    app = create_app()
    groups, total, public = api_groups(app)
    return {
        "about": "Written by server/scripts/export_api_list.py from the API's OpenAPI description. Do not edit.",
        "version": API_VERSION,
        "api_total": total,
        "api_public": public,
        "api": [group.model_dump() for group in groups],
        "requests": request_shapes(app),
    }


def main() -> None:
    TARGET.write_text(json.dumps(endpoint_list(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    data = json.loads(TARGET.read_text(encoding="utf-8"))
    print(f"Wrote {data['api_total']} endpoints ({data['api_public']} public) to {TARGET}")


if __name__ == "__main__":
    main()
