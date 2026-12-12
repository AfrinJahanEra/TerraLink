import re
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import SERVER_DIR, Settings
from app.main import create_app


def settings(**values) -> Settings:
    """Settings that ignore server/.env, so a developer's real keys never change a test."""
    return Settings(_env_file=None, **values)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in list(Settings.model_fields):
        monkeypatch.delenv(name.upper(), raising=False)


def test_defaults_work_for_a_local_stack():
    s = settings()
    assert s.app_env == "local" and s.demo_mode is False
    assert s.supabase_url == "http://127.0.0.1:54321"
    assert s.database_url.endswith("@127.0.0.1:54322/postgres")
    assert s.sat_waste_model == "segformer_b0"
    assert s.model_dir == SERVER_DIR / "models"


def test_environment_variables_are_read_case_insensitively(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("SAT_WASTE_MODEL", "unet_r34")
    s = Settings(_env_file=None)
    assert s.demo_mode is True and s.sat_waste_model == "unet_r34"


def test_an_empty_value_means_use_the_default(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "")
    monkeypatch.setenv("DATABASE_URL", "")
    s = Settings(_env_file=None)
    assert s.cors_origin_list == ["http://localhost:5173"]
    assert s.database_url.startswith("postgresql://postgres:postgres@127.0.0.1")


def test_an_env_file_is_read_and_unknown_keys_are_ignored(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SMTP_USER=someone@example.com\nGEE_PROJECT=my-project\nHF_TOKEN=\n")
    s = Settings(_env_file=env_file)
    assert s.gee_project == "my-project" and s.hf_token == ""


def test_cors_origins_are_split_and_trimmed():
    s = settings(cors_origins="http://localhost:5173, https://terralink.vercel.app ,")
    assert s.cors_origin_list == ["http://localhost:5173", "https://terralink.vercel.app"]


def test_openrouter_waste_defaults_and_model_chain():
    s = settings()
    assert s.openrouter_api_key == ""
    assert s.openrouter_waste_model == "nvidia/nemotron-3.5-super-vl:free"
    assert s.openrouter_waste_model_chain == [
        "nvidia/nemotron-3.5-super-vl:free",
        "google/gemma-4-31b-it:free",
        "openrouter/free",
    ]
    custom = settings(
        openrouter_waste_model="google/gemma-4-31b-it:free",
        openrouter_waste_fallback_models=" google/gemma-4-31b-it:free , openrouter/free , ",
    )
    assert custom.openrouter_waste_model_chain == ["google/gemma-4-31b-it:free", "openrouter/free"]


def test_openrouter_waste_bounds_are_validated():
    with pytest.raises(ValidationError):
        settings(openrouter_waste_min_confidence=1.5)
    with pytest.raises(ValidationError):
        settings(openrouter_waste_timeout_seconds=0)


def test_an_unknown_satellite_model_is_refused():
    with pytest.raises(ValidationError):
        settings(sat_waste_model="gpt")


def production(**overrides):
    values = dict(
        app_env="production", supabase_service_role_key="srv", supabase_anon_key="anon", cors_origins="https://a.app"
    )
    values.update(overrides)
    return settings(**values)


def test_a_sound_production_setup_is_accepted():
    assert production().is_production


@pytest.mark.parametrize(
    "override, message",
    [
        ({"demo_mode": True}, "DEMO_MODE"),
        ({"supabase_service_role_key": ""}, "SERVICE_ROLE"),
        ({"supabase_anon_key": ""}, "ANON_KEY"),
        ({"cors_origins": "*"}, "CORS_ORIGINS"),
    ],
)
def test_production_refuses_unsafe_settings(override, message):
    with pytest.raises(ValidationError, match=message):
        production(**override)


def test_every_fastapi_key_in_env_example_is_a_setting():
    """A key added to .env.example but not to Settings would silently do nothing."""
    node_keys = {"SMTP_USER", "SMTP_PASS", "SMTP_HOST", "SMTP_PORT", "SMTP_FROM_NAME", "SMTP_REPLY_TO", "APP_URL"}
    node_keys |= {"DISCORD_TOKEN", "DISCORD_APP_ID", "DISCORD_GUILD_ID", "DISCORD_FORUM_CHANNEL_ID"}
    node_keys |= {"TERRALINK_API_URL", "DISCORD_IN_DEV_SERVER"}  # where the bot reads from, and where it runs
    node_keys |= {"SUPABASE_AUTH_EMAIL_SMTP_ENABLED"}  # read by `supabase start` (supabase/config.toml)
    text = (Path(SERVER_DIR) / ".env.example").read_text()
    keys = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, flags=re.MULTILINE)) - node_keys
    assert keys, "no keys found"
    assert keys <= {name.upper() for name in Settings.model_fields}, keys - {n.upper() for n in Settings.model_fields}


async def test_cors_allows_the_frontend_origin_and_refuses_others():
    app = create_app(settings(cors_origins="http://localhost:5173"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        ask = {"Access-Control-Request-Method": "GET", "Origin": "http://localhost:5173"}
        allowed = await http.options("/health", headers=ask)
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
        refused = await http.options("/health", headers={**ask, "Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in refused.headers
