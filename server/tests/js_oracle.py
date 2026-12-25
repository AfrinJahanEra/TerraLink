"""Asks the frontend's real JavaScript what it computes, so the backend can be tested against it (not against a copy)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "js"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")


def ask_js(script: str, payload: dict) -> dict:
    # TZ matters: isTaskOverdue uses the local day, and the backend uses the Dhaka day.
    env = {"PATH": shutil.which("node").rsplit("/", 1)[0] + ":/usr/bin:/bin", "TZ": "Asia/Dhaka"}
    # Node on Windows cannot start its random-number generator without SystemRoot, so pass it through when present.
    for name in ("SYSTEMROOT", "SystemRoot", "WINDIR"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    run = subprocess.run(
        ["node", "--no-warnings", "--import", (SCRIPTS / "register.mjs").as_uri(), str(SCRIPTS / script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    )
    if run.returncode:
        raise RuntimeError(run.stderr[-2000:])
    return json.loads(run.stdout)


def pilot_sites() -> list[dict]:
    return ask_js("derive_oracle.mjs", {"listPilotSites": True})
