import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
ON_VERCEL = bool(os.environ.get("VERCEL"))
DEV_SECRET = "dev-only-change-me"


def _default_database_url() -> str:
    # Hosted Postgres integrations (Neon, Vercel) export DATABASE_URL / POSTGRES_URL.
    for name in ("DATABASE_URL", "POSTGRES_URL"):
        if os.environ.get(name):
            return os.environ[name]
    return f"sqlite:///{ROOT / 'data' / 'shotrecall.db'}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="SHOTRECALL_", extra="ignore")

    database_url: str = Field(default_factory=_default_database_url)
    # "local" keeps files on disk; "database" keeps them in Postgres (serverless hosts
    # such as Vercel have no persistent disk).
    storage_backend: str = "database" if ON_VERCEL else "local"
    storage_dir: Path = ROOT / "data" / "storage"
    video_uploads: bool = True
    # "server": the API stores the video and a worker runs MediaPipe (local, Docker).
    # "browser": the browser runs MediaPipe and sends the pose track; the video goes
    # straight to private Vercel Blob storage (serverless hosting).
    upload_mode: str = "browser" if ON_VERCEL else "server"
    secret_key: str = DEV_SECRET
    public_api_url: str = "http://localhost:8000"
    web_origin: str = "http://localhost:3000"  # comma-separated; the first one builds review links
    ranker_path: Path = ROOT / "ml" / "models" / "ranker.json"
    eval_results_path: Path = ROOT / "docs" / "evaluation" / "results.json"
    model_cache_dir: Path = ROOT / "data" / "models"
    jobs_inline: bool = ON_VERCEL  # run indexing inside the request (tests / no worker)
    token_ttl_hours: int = 24 * 14
    media_url_ttl_seconds: int = 3600
    upload_url_ttl_seconds: int = 900
    review_link_days: int = 7
    max_upload_mb: int = 200
    demo_email: str = "demo@shotrecall.app"
    demo_coach_email: str = "coach@shotrecall.app"
    invite_days: int = 14

    @property
    def web_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.web_origin.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if ON_VERCEL and s.secret_key == DEV_SECRET:
        raise RuntimeError("Set SHOTRECALL_SECRET_KEY before deploying.")
    return s
