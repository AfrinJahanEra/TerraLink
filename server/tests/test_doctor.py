import fetch_models
import pytest

from scripts import doctor


@pytest.fixture
def weights_ok(monkeypatch):
    monkeypatch.setattr(fetch_models, "check", lambda *args, **kwargs: [])


def run(env=None, **overrides):
    options = dict(
        which=lambda name: f"/usr/bin/{name}", docker_up=lambda: True, version=(3, 12, 1), missing=lambda: []
    )
    options.update(overrides)
    return {check.name: check for check in doctor.run_checks(env or {}, **options)}


def test_load_env_reads_the_file_and_lets_the_environment_win(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nA=1\nB="two"\nC=\nD=from-file\n\nnot a setting\n')
    env = doctor.load_env(env_file, {"D": "from-environment", "E": ""})
    assert env == {"A": "1", "B": "two", "C": "", "D": "from-environment"}


def test_load_env_without_a_file_is_just_the_environment(tmp_path):
    assert doctor.load_env(tmp_path / "missing.env", {"X": "1"}) == {"X": "1"}


def test_phase_zero_passes_when_weights_and_config_are_fine(weights_ok):
    checks = run()
    assert all(check.ok for check in checks.values() if check.phase == 0)
    assert doctor.report(list(checks.values()), phase=0) == 0


def test_missing_later_phase_settings_do_not_fail_phase_zero(weights_ok, capsys):
    failed = doctor.report(list(run().values()), phase=0)
    out = capsys.readouterr().out
    assert failed == 0 and "later" in out and "MISSING" not in out


def test_phase_one_demands_docker_the_cli_and_the_supabase_settings(weights_ok):
    checks = run(which=lambda name: None, docker_up=lambda: False)
    failed = doctor.report(list(checks.values()), phase=1)
    assert failed == 6  # docker, CLI, and four Supabase settings
    assert not checks["Docker is running"].ok and not checks["Supabase CLI is installed"].ok


def test_phase_one_is_clean_once_everything_is_set(weights_ok):
    env = {key: "x" for key in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "DATABASE_URL")}
    assert doctor.report(list(run(env).values()), phase=1) == 0


def test_old_python_is_caught(weights_ok):
    assert not run(version=(3, 10, 0))["Python 3.12 or newer"].ok


def test_missing_weights_fail_phase_zero_with_the_fix(monkeypatch, capsys):
    monkeypatch.setattr(fetch_models, "check", lambda *args, **kwargs: ["missing: demo/a.onnx"])
    checks = run()
    assert not checks["Model weights v1"].ok
    assert doctor.report(list(checks.values()), phase=0) == 1
    assert "fetch_models.py --from-folder" in capsys.readouterr().out


def test_secret_values_are_never_printed(weights_ok, capsys):
    secret = "sk-ant-this-must-not-appear"
    env = {"ANTHROPIC_API_KEY": secret, "SUPABASE_SERVICE_ROLE_KEY": secret}
    doctor.report(list(run(env).values()), phase=8)
    assert secret not in capsys.readouterr().out


def test_gee_key_must_be_a_real_file(weights_ok, tmp_path):
    key = tmp_path / "gee.json"
    assert not run({"GEE_SERVICE_ACCOUNT_JSON": str(key)})["GEE service-account key file exists"].ok
    key.write_text("{}")
    assert run({"GEE_SERVICE_ACCOUNT_JSON": str(key)})["GEE service-account key file exists"].ok


def copy_server(tmp_path, monkeypatch, config_text):
    server = tmp_path / "server"
    (server / "supabase" / "migrations").mkdir(parents=True)
    (server / "supabase" / "config.toml").write_text(config_text)
    monkeypatch.setattr(doctor, "SERVER", server)
    return server


def test_open_sign_up_is_flagged(weights_ok, tmp_path, monkeypatch):
    copy_server(tmp_path, monkeypatch, "[auth]\nenable_signup = true\n[storage.buckets.media]\npublic = false\n")
    assert not run()["Supabase config is invite-only and private"].ok


def test_a_public_bucket_is_flagged(weights_ok, tmp_path, monkeypatch):
    copy_server(tmp_path, monkeypatch, "[auth]\nenable_signup = false\n[storage.buckets.media]\npublic = true\n")
    assert not run()["Supabase config is invite-only and private"].ok


def test_a_broken_config_is_reported_not_raised(weights_ok, tmp_path, monkeypatch):
    copy_server(tmp_path, monkeypatch, "this is = = not toml")
    assert not run()["Supabase config is invite-only and private"].ok


def test_no_migrations_is_flagged(weights_ok, tmp_path, monkeypatch):
    copy_server(tmp_path, monkeypatch, "[auth]\nenable_signup = false\n[storage.buckets.m]\npublic = false\n")
    assert not run()["Migrations folder has SQL files"].ok


def test_phase_one_notices_missing_api_packages(weights_ok):
    checks = {check.name: check for check in doctor.run_checks({}, missing=lambda: ["fastapi", "asyncpg"])}
    check = checks["Python packages for the API are installed"]
    assert check.phase == 1 and not check.ok
    assert "fastapi, asyncpg" in check.detail and "requirements-dev.txt" in check.fix
