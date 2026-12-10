"""Single-owner SEC HTTP client.

How it works:
- Every SEC request in the spike goes through `SecClient.get`.
- A process-wide limiter spaces requests at SEC_REQUESTS_PER_SECOND (default 2/s).
- Successful raw responses are cached under fixtures/raw/<sha-of-url>; a cache hit makes
  no network call and does not count against the budget.
- Budget: 60 uncached requests per case and 200 overall (spec section 5). Exceeding it raises.
- Retries: bounded (3) with exponential backoff; Retry-After is honored. Persistent 403/429
  raises `SecBlocked` and the caller must stop live requests.
- Offline mode (`offline=True`) never touches the network: a cache miss raises `OfflineMiss`.
- Every attempt (hit or miss) is appended to results/fetch_log.jsonl.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")  # before reading budget settings below
RAW_DIR = ROOT / "fixtures" / "raw"
RESULTS = ROOT / "results"
FETCH_LOG = RESULTS / "fetch_log.jsonl"
CACHE_INDEX = RAW_DIR / "index.json"

PER_CASE_BUDGET = 60
TOTAL_BUDGET = int(os.getenv("SEC_TOTAL_BUDGET", "200"))  # spike cap 200; eval follow-up raised it via env


class SecBlocked(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


class OfflineMiss(RuntimeError):
    pass


@dataclass
class FetchResult:
    url: str
    status: int
    content: bytes
    sha256: str
    retrieved_at: str
    from_cache: bool
    path: Path


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def url_key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:24]


@dataclass
class SecClient:
    offline: bool = False
    case_id: str = "global"
    run_case: str | None = None  # the run's own case id for manifest rows (e.g. P01_FILED); budgets use `case_id`
    rps: float = field(default_factory=lambda: float(os.getenv("SEC_REQUESTS_PER_SECOND", "2")))
    _last: float = 0.0
    _client: httpx.Client | None = None

    def __post_init__(self) -> None:
        load_dotenv(ROOT / ".env")
        self.rps = min(float(os.getenv("SEC_REQUESTS_PER_SECOND", self.rps)), 2.0)
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        RESULTS.mkdir(parents=True, exist_ok=True)
        self._index = json.loads(CACHE_INDEX.read_text()) if CACHE_INDEX.exists() else {}
        self._counts = self._index.setdefault("_budget", {"total": 0, "per_case": {}})
        self.stats = {"network": 0, "cache_hit": 0}  # per-process counters, reported in each run output

    # --- networking -------------------------------------------------------
    def _http(self) -> httpx.Client:
        if self.offline:
            raise OfflineMiss("offline mode: network disabled")
        if self._client is None:
            ident = os.getenv("EDGAR_IDENTITY", "").strip()
            if not ident or "@" not in ident:
                raise RuntimeError("EDGAR_IDENTITY (name + contact email) must be set in .env")
            self._client = httpx.Client(
                headers={"User-Agent": ident, "Accept-Encoding": "gzip, deflate"},
                timeout=httpx.Timeout(30.0),
                follow_redirects=True,
            )
        return self._client

    def _throttle(self) -> None:
        gap = 1.0 / self.rps
        wait = self._last + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _charge(self) -> None:
        per = self._counts["per_case"].get(self.case_id, 0)
        if self._counts["total"] >= TOTAL_BUDGET:
            raise BudgetExceeded(f"total uncached SEC budget {TOTAL_BUDGET} exhausted")
        if per >= PER_CASE_BUDGET:
            raise BudgetExceeded(f"case {self.case_id} budget {PER_CASE_BUDGET} exhausted")
        self._counts["total"] += 1
        self._counts["per_case"][self.case_id] = per + 1

    def _log(self, **rec: object) -> None:
        with FETCH_LOG.open("a") as f:
            f.write(json.dumps({"ts": _now(), "case": self.case_id, "offline": self.offline, **rec}) + "\n")

    def _save_index(self) -> None:
        CACHE_INDEX.write_text(json.dumps(self._index, indent=1, sort_keys=True))

    # --- public -----------------------------------------------------------
    def get(self, url: str) -> FetchResult:
        key = url_key(url)
        meta = self._index.get(key)
        path = RAW_DIR / key
        if meta and path.exists():
            content = path.read_bytes()
            sha = hashlib.sha256(content).hexdigest()
            if sha != meta["sha256"]:
                raise RuntimeError(f"cached fixture hash mismatch for {url}")
            self._log(url=url, status=meta["status"], cache="hit", sha256=sha)
            self.stats["cache_hit"] += 1
            return FetchResult(url, meta["status"], content, sha, meta["retrieved_at"], True, path)
        if self.offline:
            self._log(url=url, status=None, cache="miss-offline")
            raise OfflineMiss(url)

        client = self._http()
        attempt = 0
        while True:
            attempt += 1
            self._charge()
            self._throttle()
            self.stats["network"] += 1
            try:
                r = client.get(url)
            except httpx.TransportError as e:
                self._log(url=url, status=None, cache="miss", attempt=attempt, error=str(e))
                if attempt >= 3:
                    self._save_index()
                    raise
                time.sleep(2**attempt)
                continue
            self._log(url=url, status=r.status_code, cache="miss", attempt=attempt)
            if r.status_code in (403, 429) or r.status_code >= 500:
                if attempt >= 3:
                    self._save_index()
                    if r.status_code in (403, 429):
                        raise SecBlocked(f"{r.status_code} persisted for {url}")
                    r.raise_for_status()
                ra = r.headers.get("Retry-After")
                time.sleep(min(float(ra), 60) if ra and ra.isdigit() else 2**attempt * 2)
                continue
            break

        if r.status_code != 200:
            self._save_index()
            self._log(url=url, status=r.status_code, cache="miss", note="non-200 not cached")
            return FetchResult(
                url, r.status_code, r.content, hashlib.sha256(r.content).hexdigest(), _now(), False, path
            )

        content = r.content
        sha = hashlib.sha256(content).hexdigest()
        path.write_bytes(content)
        ts = _now()
        self._index[key] = {
            "url": url,
            "status": 200,
            "sha256": sha,
            "retrieved_at": ts,
            "content_type": r.headers.get("content-type"),
            "bytes": len(content),
        }
        self._save_index()
        return FetchResult(url, 200, content, sha, ts, False, path)

    def get_json(self, url: str) -> Any:
        return json.loads(self.get(url).content)

    def budget(self) -> dict[str, Any]:
        return dict(self._counts)
