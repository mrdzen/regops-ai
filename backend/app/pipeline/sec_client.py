"""Single-owner SEC HTTP client.

How it works:
- Every SEC request in the spike goes through `SecClient.get`.
- A process-wide limiter spaces requests at SEC_REQUESTS_PER_SECOND (default 2/s).
- Successful raw responses are cached under `raw_dir` (default fixtures/raw/<sha-of-url>); a cache hit makes
  no network call and does not count against the budget.
- Budget: 60 uncached requests per case and SEC_TOTAL_BUDGET (default 200) overall, read when the client is built.
  Exceeding it raises.
- Retries: bounded (3) with exponential backoff; Retry-After is honored. Persistent 403/429
  raises `SecBlocked` and the caller must stop live requests.
- Offline mode (`offline=True`) never touches the network: a cache miss raises `OfflineMiss`.
- Every attempt (hit or miss) is appended to `results_dir`/fetch_log.jsonl (default var/fetch/).
- The cache index and the manifest are written atomically (`write_atomic`).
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

from ..config import ROOT, get_settings

RAW_DIR = ROOT / "fixtures" / "raw"  # default raw cache
RESULTS = ROOT / "var" / "fetch"  # default run logs (fetch_log.jsonl, fetch_manifest.json); gitignored

PER_CASE_BUDGET = 60
DEFAULT_TOTAL_BUDGET = 200  # spike cap; SEC_TOTAL_BUDGET overrides it (eval follow-ups raised it)


def write_atomic(path: Path, data: str | bytes) -> None:
    """Write through a temporary file in the same directory and `os.replace` it, so an interrupted write never leaves
    a half-written file; on failure the old file stays and the temporary file is removed."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        if isinstance(data, bytes):
            tmp.write_bytes(data)
        else:
            tmp.write_text(data, encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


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
    raw_dir: Path = RAW_DIR
    results_dir: Path = RESULTS
    rps: float = 2.0  # SEC_REQUESTS_PER_SECOND overrides it; either way it is clamped to 2
    _last: float = 0.0
    _client: httpx.Client | None = None
    total_budget: int = field(init=False, default=DEFAULT_TOTAL_BUDGET)

    def __post_init__(self) -> None:
        s = get_settings()
        self.rps = min(s.sec_requests_per_second if s.sec_requests_per_second is not None else self.rps, 2.0)
        self.total_budget = s.sec_total_budget if s.sec_total_budget is not None else DEFAULT_TOTAL_BUDGET
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        index = self.cache_index
        self._index = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}
        self._counts = self._index.setdefault("_budget", {"total": 0, "per_case": {}})
        self.stats = {"network": 0, "cache_hit": 0}  # per-process counters, reported in each run output

    @property
    def cache_index(self) -> Path:
        return self.raw_dir / "index.json"

    @property
    def fetch_log(self) -> Path:
        return self.results_dir / "fetch_log.jsonl"

    @property
    def manifest_path(self) -> Path:
        return self.results_dir / "fetch_manifest.json"

    # --- networking -------------------------------------------------------
    def _http(self) -> httpx.Client:
        if self.offline:
            raise OfflineMiss("offline mode: network disabled")
        if self._client is None:
            ident = get_settings().edgar_identity.strip()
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
        if self._counts["total"] >= self.total_budget:
            raise BudgetExceeded(f"total uncached SEC budget {self.total_budget} exhausted")
        if per >= PER_CASE_BUDGET:
            raise BudgetExceeded(f"case {self.case_id} budget {PER_CASE_BUDGET} exhausted")
        self._counts["total"] += 1
        self._counts["per_case"][self.case_id] = per + 1

    def _log(self, **rec: object) -> None:
        with self.fetch_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": _now(), "case": self.case_id, "offline": self.offline, **rec}) + "\n")

    def _save_index(self) -> None:
        write_atomic(self.cache_index, json.dumps(self._index, indent=1, sort_keys=True))

    # --- public -----------------------------------------------------------
    def get(self, url: str) -> FetchResult:
        key = url_key(url)
        meta = self._index.get(key)
        path = self.raw_dir / key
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
        write_atomic(path, content)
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
