#!/usr/bin/env python3
"""Write the API's endpoint list into the app, for the /docs page to show when no server answers.

    cd server && python -m scripts.export_api_list

The list is read from the API's own OpenAPI description, the same way the running server builds it for /docs, so it is
the real set of endpoints. Run it after adding, removing or renaming an endpoint; tests/test_docs.py fails until you do.
"""

import json
from pathlib import Path

from app.main import API_VERSION, create_app
from app.services.docs import api_groups

TARGET = Path(__file__).resolve().parents[2] / "app" / "src" / "features" / "docs" / "apiList.json"


def endpoint_list() -> dict:
    groups, total, public = api_groups(create_app())
    return {
        "about": "Written by server/scripts/export_api_list.py from the API's OpenAPI description. Do not edit.",
        "version": API_VERSION,
        "api_total": total,
        "api_public": public,
        "api": [group.model_dump() for group in groups],
    }


def main() -> None:
    TARGET.write_text(json.dumps(endpoint_list(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    data = json.loads(TARGET.read_text(encoding="utf-8"))
    print(f"Wrote {data['api_total']} endpoints ({data['api_public']} public) to {TARGET}")


if __name__ == "__main__":
    main()
