#!/usr/bin/env python3
"""Say what is ready for the backend and what is missing. Standard library only: runs before anything is installed.

    python3 server/scripts/doctor.py                 # is Phase 0 done?
    python3 server/scripts/doctor.py --phase 1       # what does Phase 1 need on top?
    python3 server/scripts/doctor.py --env-file ~/secrets/terralink.env

Checks for the chosen phase and earlier ones must pass (exit code 1 if not); checks for later phases are listed as
"later" so you can see what is coming. Secret values are never printed, only whether they are set.
Settings come from server/.env (or --env-file); a variable already in the environment wins.
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
REPO = SERVER.parent
sys.path.insert(0, str(REPO / "ml"))

PHASES = {0: "Phase 0", 1: "Phase 1", 4: "Phase 4", 5.5: "Phase 5b", 7: "Phase 7", 8: "Phase 8"}


@dataclass
class Check:
    name: str
    phase: float
    ok: bool
    detail: str = ""
    fix: str = ""


def load_env(env_file, environ):
    """KEY=VALUE lines of the env file, overridden by variables already in the environment."""
    values = {}
    if env_file and Path(env_file).is_file():
        for line in Path(env_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    values.update({key: value for key, value in environ.items() if value})
    return values


def docker_running():
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


API_PACKAGES = ("fastapi", "uvicorn", "asyncpg", "jwt", "httpx", "pydantic_settings", "shapely")


def missing_packages(modules=API_PACKAGES):
    return [name for name in modules if importlib.util.find_spec(name) is None]


def setting(env, key, phase, fix):
    return Check(f"{key} is set", phase, bool(env.get(key)), "set" if env.get(key) else "empty", fix)


def run_checks(
    env,
    which=shutil.which,
    docker_up=docker_running,
    version=sys.version_info,
    model_dir=None,
    missing=missing_packages,
):
    import fetch_models

    checks = []

    # Phase 0: what must work on a laptop
    checks.append(
        Check(
            "Python 3.12 or newer",
            0,
            tuple(version[:2]) >= (3, 12),
            f"{version[0]}.{version[1]}",
            "Install Python 3.12 (for example `uv python install 3.12`)",
        )
    )
    manifest = json.loads(fetch_models.MANIFEST.read_text(encoding="utf-8"))
    folder = Path(model_dir or env.get("MODEL_DIR") or fetch_models.DEFAULT_DEST)
    problems = fetch_models.check(manifest, folder)
    checks.append(
        Check(
            f"Model weights {manifest['version']}",
            0,
            not problems,
            f"all present, checksums match ({folder})"
            if not problems
            else f"{len(problems)} problem(s), first: {problems[0]}",
            "python3 ml/fetch_models.py --from-folder <your models folder>",
        )
    )
    try:
        config = tomllib.loads((SERVER / "supabase" / "config.toml").read_text(encoding="utf-8"))
        invite_only = config["auth"]["enable_signup"] is False
        private = all(not bucket.get("public", True) for bucket in config["storage"]["buckets"].values())
        detail = "sign-ups off, buckets private" if invite_only and private else "sign-ups are on or a bucket is public"
        checks.append(
            Check(
                "Supabase config is invite-only and private",
                0,
                invite_only and private,
                detail,
                "Fix server/supabase/config.toml: [auth] enable_signup = false, buckets public = false",
            )
        )
    except (OSError, KeyError, tomllib.TOMLDecodeError) as error:
        checks.append(
            Check(
                "Supabase config is invite-only and private",
                0,
                False,
                str(error),
                "Restore server/supabase/config.toml",
            )
        )
    migrations = sorted((SERVER / "supabase" / "migrations").glob("*.sql"))
    checks.append(
        Check(
            "Migrations folder has SQL files",
            0,
            bool(migrations),
            f"{len(migrations)} file(s)",
            "Restore server/supabase/migrations",
        )
    )

    # Phase 1: the foundation needs a database
    absent = missing()
    checks.append(
        Check(
            "Python packages for the API are installed",
            1,
            not absent,
            "all installed" if not absent else f"missing: {', '.join(absent)}",
            "uv pip install -r requirements-dev.txt   (run from server/, in your virtual environment)",
        )
    )
    checks.append(
        Check(
            "Docker is running",
            1,
            bool(which("docker")) and docker_up(),
            "running" if which("docker") and docker_up() else "not running or not installed",
            "Install Docker Desktop and start it",
        )
    )
    checks.append(
        Check(
            "Supabase CLI is installed",
            1,
            bool(which("supabase")),
            which("supabase") or "not found",
            "brew install supabase/tap/supabase",
        )
    )
    for key in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "DATABASE_URL"):
        checks.append(
            setting(env, key, 1, "Run `supabase start` in server/ and copy the keys it prints into server/.env")
        )

    # Later phases
    checks.append(setting(env, "WORKSPACE_SERVICE_TOKEN", 4, "openssl rand -hex 32"))
    gee_key = env.get("GEE_SERVICE_ACCOUNT_JSON")
    checks.append(
        setting(env, "GEE_PROJECT", 5.5, "Earth Engine is registered: copy the Cloud project ID from your registration")
    )
    checks.append(
        Check(
            "GEE service-account key file exists",
            5.5,
            bool(gee_key) and Path(gee_key).expanduser().is_file(),
            "found" if gee_key and Path(gee_key).expanduser().is_file() else "not set or not a file",
            "Cloud Console > IAM > Service accounts: create one, register it for Earth Engine, download its JSON key",
        )
    )
    checks.append(
        setting(env, "GEMINI_API_KEY", 7, "Blocker B4: create a free key at https://aistudio.google.com/apikey")
    )
    checks.append(
        setting(
            env,
            "ASSISTANT_DB_PASSWORD",
            7,
            "openssl rand -hex 24, then: python -m app.db.assistant_login (see .env.example)",
        )
    )
    checks.append(setting(env, "TURNSTILE_SECRET", 8, "Create a Cloudflare Turnstile site and copy its secret"))
    return checks


def report(checks, phase):
    width = max(len(check.name) for check in checks)
    failed = 0
    for check in checks:
        if check.phase <= phase:
            mark = "ok" if check.ok else "MISSING"
            failed += not check.ok
        else:
            mark = "ok" if check.ok else "later"
        label = PHASES.get(check.phase, f"Phase {check.phase}")
        print(f"[{mark:<7}] {check.name:<{width}}  {label:<9} {check.detail}")
        if not check.ok and check.phase <= phase and check.fix:
            print(f"{' ' * 10}fix: {check.fix}")
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=float, default=0, help="require checks up to this phase (default 0)")
    parser.add_argument("--env-file", default=str(SERVER / ".env"), help="default server/.env")
    args = parser.parse_args()

    env = load_env(args.env_file, os.environ)
    failed = report(run_checks(env), args.phase)
    label = PHASES.get(args.phase, f"phase {args.phase}")
    if failed:
        sys.exit(f"\n{failed} thing(s) to sort out before {label} is ready.")
    print(f"\n{label} is ready on this machine.")


if __name__ == "__main__":
    main()
