"""Every setting of the backend, read from the environment and server/.env (see .env.example for what each one does)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # extra="ignore": server/.env also holds the Node backend's SMTP_* and DISCORD_* values.
    # env_ignore_empty: a line such as `HF_TOKEN=` in .env.example means "use the default", not "empty string".
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    app_env: Literal["local", "production"] = "local"
    # Turns on POST /admin/reset-demo and the seeded demo admin. Never allowed in production.
    demo_mode: bool = False
    # Comma separated browser origins allowed to call the API.
    cors_origins: str = "http://localhost:5173"

    supabase_url: str = "http://127.0.0.1:54321"
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    # Only for Supabase stacks that sign tokens with a shared secret (HS256). Newer stacks publish keys (JWKS) instead.
    supabase_jwt_secret: str = ""
    # Optional: refuse tokens whose issuer differs (for example http://127.0.0.1:54321/auth/v1). Off by default, because
    # inside Docker the API reaches Supabase on a different address than the one Auth puts in its tokens.
    supabase_jwt_issuer: str = ""
    database_url: str = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"

    model_dir: Path = SERVER_DIR / "models"
    model_hf_repo: str = ""
    hf_token: str = ""
    sat_waste_model: Literal["segformer_b0", "unet_r34"] = "segformer_b0"
    sat_waste_min_pixels: int = 3
    sat_waste_oil_threshold: float = 0.8
    # Where uploaded photos are kept: a folder on this machine (a Docker volume in docker-compose.yml), with the bucket
    # name as its first folder. A Supabase Storage backend can replace it behind app/integrations/storage.py.
    storage_dir: Path = SERVER_DIR / "storage"
    # The phone-photo waste detector: RF-DETR Nano. 0.214 is the score the training run chose on its validation set.
    waste_threshold: float = 0.214
    # Optional OpenRouter free-tier vision fallback: called only when RF-DETR finds no waste.
    openrouter_api_key: str = ""
    openrouter_waste_model: str = "nvidia/nemotron-3.5-super-vl:free"
    openrouter_waste_fallback_models: str = "google/gemma-4-31b-it:free,openrouter/free"
    openrouter_waste_min_confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    openrouter_waste_timeout_seconds: float = Field(default=8.0, gt=0.0, le=60.0)

    # Email over SMTP. For Gmail, SMTP_PASS is a 16-character app password (spaces are ignored). Without SMTP_USER
    # and SMTP_PASS the server still runs: each email is recorded as "failed: email is not set up" in the history.
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from_name: str = "TerraLink"
    smtp_reply_to: str = ""
    # Where the app is served: the buttons in emails and Discord posts link here (task pages, the budget page).
    app_url: str = "http://localhost:5173"

    gee_project: str = ""
    gee_service_account_json: str = ""
    # The assistant (BACKEND_PLAN.md §4d). Free key from Google AI Studio.
    gemini_api_key: str = ""
    # More keys, comma separated, tried in turn when a key runs out of quota or is refused (app/integrations/
    # gemini_keys.py). Quotas belong to a Google Cloud project: a key adds quota only if it comes from another project.
    gemini_fallback_api_keys: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # The assistant's last resort when every Gemini key fails: a small model served by Ollama (ml/raw_model/README.md).
    # Empty means off. From inside Docker, Ollama on this machine is http://host.docker.internal:11434.
    ollama_url: str = ""
    ollama_model: str = "terralink-qwen"
    # A small model on a laptop processor takes tens of seconds, more for the first question after it was unloaded.
    ollama_timeout_seconds: float = Field(default=180.0, gt=0.0, le=900.0)
    # Document search (docs/DOCUMENT_SEARCH.md): the model that turns passages and questions into vectors, and how close
    # (cosine similarity, 0 to 1) a passage must be to count as a match. 0.45 is a starting point: tune it with
    # `python -m scripts.docs_eval` on your own questions.
    gemini_embedding_model: str = "gemini-embedding-001"
    docs_min_similarity: float = Field(default=0.45, ge=0.0, le=1.0)
    # The graph of links between things the documents name (docs/DOCUMENT_SEARCH.md, "Graph"). Off by default: reading
    # the links costs about one Gemini call per six passages. Hops is how far a question's passages are followed through
    # shared entities; extra is how many linked passages may be added to an answer.
    docs_graph_enabled: bool = False
    docs_graph_hops: int = Field(default=2, ge=1, le=3)
    docs_graph_extra: int = Field(default=3, ge=0, le=6)
    # Password of the read-only database login its queries will run as (app/db/assistant_login.py).
    assistant_db_password: str = ""
    # n8n (n8n/README.md). The password of the database login n8n uses to start the scheduled jobs
    # (app/db/scheduler_login.py), and the n8n webhook that sends a resident's WhatsApp update with the secret it
    # checks. Without the webhook the manager sends updates from their own WhatsApp, as before.
    scheduler_db_password: str = ""
    n8n_whatsapp_webhook_url: str = ""
    n8n_webhook_secret: str = ""
    turnstile_secret: str = ""
    workspace_service_token: str = ""
    # Which request header carries the caller's real address, for the rate limits. Empty (the safe default) counts by
    # the socket address. Set it only when a proxy you run sets that header and removes any copy the client sent:
    # "cf-connecting-ip" behind Cloudflare, "x-forwarded-for" behind Caddy or nginx (then CLIENT_IP_HOPS is how many of
    # your own proxies are in front of the API, counted from the right).
    client_ip_header: str = ""
    client_ip_hops: int = Field(default=1, ge=1, le=10)
    # Which jobs a worker takes: "all" (the default, one worker does everything), "light" (emails, reminders, clean-up)
    # or "heavy" (satellite scenes, the models, PDFs). Run one of each (docker-compose.yml) so a slow satellite run
    # never delays an email.
    worker_lane: Literal["all", "light", "heavy"] = "all"
    # The interactive API pages (/docs, /redoc, /openapi.json) are off in production unless this is true.
    expose_api_docs: bool = False

    @property
    def waste_model_path(self) -> Path:
        return self.model_dir / "waste-detection" / "rfdetr_nano" / "model.onnx"

    @property
    def sat_waste_model_path(self) -> Path:
        return self.model_dir / "satellite-waste" / self.sat_waste_model / f"{self.sat_waste_model}.onnx"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def openrouter_waste_model_chain(self) -> list[str]:
        """Primary OpenRouter vision model followed by deduplicated fallback models."""
        candidates = [self.openrouter_waste_model, *self.openrouter_waste_fallback_models.split(",")]
        return list(dict.fromkeys(model.strip() for model in candidates if model.strip()))

    @property
    def gemini_api_key_chain(self) -> list[str]:
        """GEMINI_API_KEY followed by the fallback keys, without blanks or repeats."""
        candidates = [self.gemini_api_key, *self.gemini_fallback_api_keys.split(",")]
        return list(dict.fromkeys(key.strip() for key in candidates if key.strip()))

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def refuse_unsafe_production(self):
        if not self.is_production:
            return self
        problems = []
        if self.demo_mode:
            problems.append("DEMO_MODE must be false (it seeds a known admin password)")
        if not self.supabase_service_role_key:
            problems.append("SUPABASE_SERVICE_ROLE_KEY is required")
        if not self.supabase_anon_key:
            problems.append("SUPABASE_ANON_KEY is required")
        if "*" in self.cors_origin_list:
            problems.append("CORS_ORIGINS must name the allowed origins, not *")
        if problems:
            raise ValueError("APP_ENV=production: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
