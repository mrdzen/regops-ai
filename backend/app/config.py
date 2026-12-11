"""Application-wide locations and settings (SPEC-005).

- `ROOT` is the repository root, where the data folders stay (`cases.json`, `fixtures/`, `golden/`, `results/`,
  `benchmarks/`, `spikes/`) while the code lives in `backend/app/`. This is the only module that computes it;
  `REGOPS_ROOT` overrides it (for an installed copy whose source path is not in the repository).
- `Settings` is every environment variable the code reads, in one typed class. Values come from the process
  environment first, then from `ROOT/.env` (as `load_dotenv` without override did); an empty value counts as unset.
- `get_settings()` builds a fresh `Settings` on every call, so a changed environment is seen at the next call (tests
  rely on this). `ENV_FILE` is the `.env` it reads; the tests set it to `None` so `monkeypatch` controls every value.
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(os.environ.get("REGOPS_ROOT", "") or Path(__file__).resolve().parents[2])
ENV_FILE: Path | None = ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    # SEC access (SecClient). The rate is clamped to 2 requests/s by SecClient, never rejected here.
    edgar_identity: str = ""
    sec_requests_per_second: float | None = None
    sec_total_budget: int | None = None  # None: SecClient's own default

    # The model provider. Prices stay strings: they are parsed to Decimal only when a call is priced, so a bad price
    # breaks pricing, not every command.
    openai_api_key: str = ""
    llm_model: str = ""
    llm_price_in_per_mtok: str = ""
    llm_price_out_per_mtok: str = ""

    # XBRL fact source: `edgartools` (default) or `own`; `xbrl_full == "1"` also fetches schema and linkbase files.
    xbrl_backend: str = "edgartools"
    xbrl_full: str = ""

    # PostgreSQL: the API tables (Alembic) and the agent checkpoints.
    database_url: str = ""

    # Redis: the Celery broker and the rate-limit counters.
    redis_url: str = ""

    # The HTTP API (SPEC-005). `cookie_secret` signs the visitor cookie; the API refuses to start without it.
    cookie_secret: str = ""
    cookie_secure: bool = False  # True behind HTTPS, so the browser sends the cookie only over TLS
    rate_limit_visitor_per_hour: int = 5  # POST /investigations per visitor cookie
    rate_limit_ip_per_hour: int = 20  # POST /investigations per client address
    redis_key_prefix: str = "regops"
    catalog_file: Path = ROOT / "datasets" / "demo" / "catalog.json"
    benchmark_summary: Path = ROOT / "benchmarks" / "eval4" / "summary.json"

    # Server-sent events: how often a stream polls the database, how long one connection lasts before the client is
    # asked to reconnect (it resumes from Last-Event-ID), and the keep-alive comment interval.
    sse_poll_interval_s: float = 0.5
    sse_max_duration_s: float = 600.0
    sse_keepalive_s: float = 15.0

    # The worker (SPEC-005). Its SEC fetch logs and report files go under `worker_data_dir` (gitignored), never
    # under the tracked `results/`. A run is delivered at most `worker_max_attempts` times; Redis redelivers an
    # unacknowledged run after `worker_visibility_timeout_s`, which must exceed a run's wall-clock budget.
    worker_data_dir: Path = ROOT / "var"
    worker_max_attempts: int = 3
    worker_visibility_timeout_s: int = 300


def get_settings() -> Settings:
    return Settings(_env_file=ENV_FILE)
