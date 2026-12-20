# SPEC-007: Deployment

Status: In progress
Date: 2026-12-11

Product spec: `.ai/specs/PRODUCT.md` §8 (deployment, Definition of Done), §7 (secrets, limits)

## TLDR

Put the API, the worker and the UI on one small server behind Cloudflare at `https://regops.mrdzen.com`, as a Docker
Compose stack that a GitHub Actions job updates after the checks pass on `main`. No pipeline, agent or decision code
changes, so no eval outcome moves.

## Decisions

- Q1 (name): `regops.mrdzen.com` — user (2026-12-11).
- Q2 (server): a dedicated DigitalOcean droplet for this project only, not the product owner's shared production
  server (it had about 900 MB of free memory and other live sites). Seen on 2026-12-11: Ubuntu 24.04, 1 vCPU, 1 GB of
  RAM, 26 GB of free disk, no swap, no Docker, only port 22 open. It stays at 1 GB, with 2 GB of swap added — user
  (2026-12-11). Consequence: images are never built on the server.
- Q3 (web server): nginx in a container, with a Cloudflare origin certificate. The DNS record is proxied by
  Cloudflare, so the visitor's certificate is Cloudflare's and the server needs one only for the Cloudflare-to-server
  hop; the zone's SSL mode must be "Full (strict)" — user (2026-12-11).
- Q4 (deploy): automatic. A `deploy` job runs on every push to `main` after the checks pass — user (2026-12-11).
  Only the product owner can trigger it: see "Who can deploy" below.
- Q5 (live mode and spend): live mode is on from the first day. The server uses its own OpenAI project and key with
  a hard monthly budget set in the OpenAI dashboard; there is no spend cap in code (SPEC-005 Q7) — user (2026-12-11).
- Q6 (backups): none. The database holds only visitors' run history and agent checkpoints; the replays are re-seeded
  from the repository on every deploy, the SEC cache refills itself, and the server is rebuilt from the runbook. This
  is a deliberate deviation from `PRODUCT.md` §8 ("backups") — user (2026-12-11).
- Q7 (server setup): the agent sets the server up over SSH as `root` (Docker, swap, firewall, the `deploy` user, the
  deploy key, an empty `.env`). The product owner issues the origin certificate, creates the OpenAI key and writes
  the OpenAI key, the model and `EDGAR_IDENTITY` into the server's `.env`. No application secret passes through the
  chat or GitHub — user (2026-12-11).
- Q8 (documents): the last phase rewrites `README.md` and adds `docs/adr/ADR-002-DEPLOYMENT.md`. The README stays
  short: what the product is, where to go (the demo URL), and one example report as a screenshot with an explanation
  of its parts. Everything else moves to linked documents — user (2026-12-11).
- The server address stays out of committed files; the workflow reads it from a GitHub secret. The repository is
  public and Cloudflare hides the origin address.
- The existing `docker-compose.yml` stays the development and test file; the production stack is a separate
  `compose.prod.yml` — the `AGENTS.md` Validation Commands depend on the first.
- uvicorn already trusts forwarded headers from the addresses in `FORWARDED_ALLOW_IPS` (its own setting), so
  `regops serve` needs no change — `backend/app/commands/serve.py`, `backend/app/api/deps.py`.
- `regops demo seed` is idempotent (`upsert_replay`), so it can run on every deploy —
  `backend/app/services/demo.py`.
- The events route sends keep-alive comments (FastAPI's `EventSourceResponse`), which keeps a quiet stream inside
  Cloudflare's 100-second idle limit — `backend/app/api/routes/events.py`.
- Python 3.12 in the image, the version CI tests — `.github/workflows/ci.yml`.

## Problem

The product runs only on a developer machine: `regops serve`, `regops worker` and `pnpm dev` started by hand.
`PRODUCT.md` §8 requires a public URL with working Replay and Live modes, HTTPS, secrets in the environment, a health
check, basic logs and deploy after tests. SPEC-005 and SPEC-006 left three items for this spec: the client address
behind a proxy for the per-address rate limit, running `alembic upgrade head` before the worker starts, and serving
the UI and the API on one origin without buffering the events route.

## Approach

### The stack (`compose.prod.yml`)

| Service | Image | What it does | Memory limit |
|---|---|---|---|
| `web` | `ghcr.io/mrdzen/regops-ai-web` (nginx with the built UI) | Port 443; static files; proxies `/api/` and `/health` to `api` | 32 MB |
| `api` | `ghcr.io/mrdzen/regops-ai-backend` | `regops serve --host 0.0.0.0` | 256 MB |
| `worker` | the same backend image | `regops worker` | 512 MB |
| `migrate` | the same backend image | One shot: `alembic upgrade head`, then `regops demo seed` | 256 MB |
| `postgres` | `postgres:17` | Named volume `pgdata`; `shared_buffers=64MB` | 192 MB |
| `redis` | `redis:7-alpine` | Named volume; `maxmemory 32mb`, `noeviction` | 48 MB |

- `api` and `worker` start only after `migrate` has exited with success and `postgres` and `redis` are healthy.
- Only `web` publishes a port (443). The other services are reachable only inside the Compose network.
- The limits are ceilings, not reservations. Their sum is above the server's RAM on purpose: the swap absorbs a
  peak, and a service that passes its own ceiling is killed alone instead of taking the server down. Phase 4 measures
  real use and adjusts the numbers.
- Every service has `restart: unless-stopped` (except `migrate`) and Docker's `json-file` log driver with
  `max-size: 10m`, `max-file: 3`. There is no log service and no error tracker.
- The image tag comes from `IMAGE_TAG` (the commit sha), so the server runs exactly what CI built, and a rollback is
  `IMAGE_TAG=<older sha> docker compose up -d`.
- Settings come from `/srv/regops/.env` on the server (mode 600): `POSTGRES_PASSWORD`, `COOKIE_SECRET`,
  `OPENAI_API_KEY`, `LLM_MODEL`, the two price variables, `EDGAR_IDENTITY`. The Compose file sets the rest:
  `DATABASE_URL` and `REDIS_URL` (service names), `COOKIE_SECURE=true`, `REGOPS_ROOT=/srv/regops`,
  `FORWARDED_ALLOW_IPS=*`. The last one is safe because nothing but `web` can reach `api`.

### The backend image (`backend/Dockerfile`)

Two stages. The first installs the locked dependencies with `uv sync --frozen --no-dev`; the second is
`python:3.12-slim` with that virtual environment, running as a non-root user. `REGOPS_ROOT` is `/srv/regops`, laid
out as the repository is:

- `backend/` (the `app` package, `alembic.ini`),
- `datasets/demo/` (the catalog and the recorded runs),
- `benchmarks/eval4/summary.json` (the published scores the benchmarks page shows),
- `benchmarks/dev/cases.json` (public inputs; lets the SEC connectivity check run one case),
- `fixtures/raw/` and `var/` as named volumes that start empty: the SEC cache and the worker's output.

The build context is the repository root with an allowlist `.dockerignore`: everything is ignored, then only the
paths above and the frontend sources are allowed. So `benchmarks/dev/golden/`, `benchmarks/eval4/golden.json`, eval results and
logs, `spikes/`, `fixtures/raw/` and `.env` cannot enter an image even by a careless `COPY`.

### The web image (`frontend/Dockerfile`, `frontend/nginx.conf`)

Two stages: `node:24` runs `pnpm install --frozen-lockfile` and `pnpm build`; `nginx:alpine` gets `dist/` and the
configuration:

- `listen 443 ssl` with the origin certificate mounted read-only from `/etc/regops/tls/` on the server.
- `location /api/` and `location = /health` proxy to `api:8000`.
- The events route (`/api/v1/investigations/<id>/events`) has `proxy_buffering off`, HTTP/1.1 to the upstream and a
  read timeout above `SSE_MAX_DURATION_S` (600 s).
- Everything else is the single-page app: `try_files $uri /index.html`; files under `/assets/` (hashed names) are
  cached for a year, `index.html` is not cached.
- The visitor's address: nginx takes it from `CF-Connecting-IP`, but only when the connection comes from
  Cloudflare's published address ranges (`set_real_ip_from`), and passes it on as the only value of
  `X-Forwarded-For`. A request that reaches the server directly with a forged header keeps its real address. The
  ranges are listed in the configuration with the date they were copied.
- Three response headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`.

### CI and deploy (`.github/workflows/ci.yml`)

- New job `images`, on every PR and push: builds both images, starts the whole production stack on the runner with
  a self-signed certificate and a throwaway `.env`, and checks it (the checks are listed in Phase 1). It needs no
  secret, so it runs for forks too.
- New job `deploy`, only on a push to `main`, after `test`, `frontend` and `images`, in the GitHub environment
  `production`:
  1. pushes the two images to GHCR under the commit sha and `latest` (the job's own `GITHUB_TOKEN` with
     `packages: write`);
  2. copies `compose.prod.yml` to `/srv/regops/` over SSH;
  3. logs the server in to GHCR with the job's own short-lived token, writes `IMAGE_TAG=<sha>` into the server's
     `.env`, runs `docker compose pull` and `docker compose up -d --wait` there, then logs out and prunes old images;
  4. requests `https://regops.mrdzen.com/health` until it answers 200 with the status `ok` (through Cloudflare, the
     visitor's path), and fails after a minute.
- SSH is the runner's own `ssh` and `scp` with three environment secrets: `DEPLOY_HOST`, `DEPLOY_SSH_KEY`,
  `DEPLOY_KNOWN_HOSTS`. No third-party action gets the key.
- The workflow's `concurrency` stops cancelling runs on `main` (it still cancels superseded PR runs), and `deploy`
  has its own group, so two deploys never overlap and none is cut off halfway.
- The server pulls with the job's token, so the GHCR packages work whether private or public and nobody has to
  change a package setting. They hold only code from the public repository, so making them public later is safe.

### Who can deploy

- `deploy` runs only for a push to `main`, and `protect-main` lets changes into `main` only through a PR that a
  person with write access merges.
- The secrets live in the environment `production`, restricted to the branch `main`: a run from any other branch or
  from a fork cannot read them, even with an edited workflow.
- The workflow never uses `pull_request_target`.

### The server (`deploy/setup-server.sh`, `docs/DEPLOYMENT.md`)

One idempotent script, run once as `root`: installs Docker Engine with the Compose plugin from Docker's repository,
adds a 2 GB swap file, enables `ufw` with ports 22 and 443 open (Cloudflare reaches the server on 443 only), creates
the user `deploy` (in the `docker` group, no `sudo`) with the deploy public key, creates `/srv/regops/` owned by
`deploy` and `/etc/regops/tls/`, and writes `/srv/regops/.env` with a generated `POSTGRES_PASSWORD` and
`COOKIE_SECRET` and empty placeholders for the rest, without printing them. `docs/DEPLOYMENT.md` is the runbook:
the script, the product owner's steps, the launch checks, how to read logs, roll back and rebuild the server.

**Rejected alternatives:**
- The shared production server — its free memory would put the other sites' database at risk.
- Caddy — its automatic certificates add nothing behind Cloudflare's proxy with an origin certificate, and nginx
  uses less memory.
- Building on the server (`git pull` and `docker compose build`) — 1 GB of RAM is not enough for the frontend build.
- `docker save | ssh docker load` instead of a registry — no registry to manage, but every deploy uploads several
  hundred megabytes and old versions are not kept for rollback.
- A deploy key limited to one forced command — tighter, but the script then has to fetch the Compose file itself;
  the risk it removes is listed under Risks instead.

## Invariants Touched

| Invariant (AGENTS.md) | How it stays intact |
|---|---|
| All SEC HTTP through `SecClient` (Always 4) | The connectivity check is `regops investigate` for one case; nothing on the server calls SEC any other way |
| Golden answers read only by `evaluate.py` (Never) | The allowlist `.dockerignore` keeps them out of the image; the `images` job fails if any golden file is in it |
| Never commit `.env` or API keys (Never) | Application secrets exist only in `/srv/regops/.env`; GitHub holds only the deploy address, key and host key |
| `SEC_REQUESTS_PER_SECOND` at most 2 (Never) | Not set on the server: the default applies, and one worker at concurrency 1 is the only caller |
| Ask before a live SEC run beyond one case and before any live model run (Ask First) | Phase 4 runs one case without a model; the live agent run is asked for separately with its cost ceiling |

## Eval Predictions

No file under `backend/app/pipeline/` or `backend/app/agent/` changes, so no past case can move.

| Case | Today | Expected after | Why |
|---|---|---|---|
| Every eval, eval2, eval3 and eval4 case | as scored | the same (must not move) | Packaging and hosting only |
| The recorded replays in `datasets/demo/runs/` | as recorded | byte-identical reports through the public URL | Seeded unchanged |

## Phases

### Phase 1: Images and the production stack, checked without a server
- 1.1 `.dockerignore` (allowlist), `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`,
  `compose.prod.yml`.
- 1.2 The `images` job. Its checks, also runnable locally as `deploy/smoke.sh`:
  - `GET /health` through nginx answers 200 with `"status":"ok"`;
  - `GET /` returns the app's `index.html`, and an unknown path such as `/runs/x` returns it too;
  - `GET /api/v1/demo-cases` returns the catalog, and a seeded replay's report is returned by id;
  - the events route of a replay streams its recorded events and ends (that a live run's events pass one by one
    is a Phase 4 check: a finished run sends everything at once, so buffering cannot be seen here);
  - a second `migrate` run exits 0 and leaves the same number of replay rows;
  - negative: the backend image has no `benchmarks/dev/golden/`, no file named `golden*.json`, no `fixtures/raw/` content, no
    `.env`, and its process does not run as root;
  - negative: `regops serve` in the image exits with "the API needs these settings: COOKIE_SECRET" when it is
    empty, and Compose refuses to start the stack without it.
- 1.3 The workflow's `concurrency` change. Tests: `backend/tests/test_harness.py` gains a check that
  `compose.prod.yml` publishes a port only on `web` and that the workflow has no `pull_request_target`.

### Phase 2: The server
- 2.1 `deploy/setup-server.sh` and `docs/DEPLOYMENT.md`; the agent runs the script over SSH and reports what
  changed (Docker version, swap, firewall rules, users).
- 2.2 The agent creates the deploy key pair, installs the public half, and stores `DEPLOY_HOST`, `DEPLOY_SSH_KEY`
  and `DEPLOY_KNOWN_HOSTS` in the environment `production` (restricted to `main`); the local private key is deleted.
- 2.3 The product owner: the origin certificate and key in `/etc/regops/tls/`, Cloudflare SSL mode "Full (strict)",
  the OpenAI key with its monthly budget, and `OPENAI_API_KEY`, `LLM_MODEL`, `EDGAR_IDENTITY` in `/srv/regops/.env`.
- Checks: `ssh deploy@<server> docker ps` works with the deploy key; `sudo` is refused for `deploy`; `ufw status`
  shows only 22 and 443; password login over SSH is off.

### Phase 3: Automatic deploy
- 3.1 The `deploy` job. The first run happens when this spec's PR is merged, so the product owner's steps of
  Phase 2.3 must be finished before the merge.
- Checks: the job is green; `docker compose ps` on the server shows every service healthy and the image tags equal
  to the merged commit; a PR from a branch shows `deploy` skipped.

### Phase 4: Launch checks on the public URL
- 4.1 A replay opens at `https://regops.mrdzen.com`, its trace and report render, and its events arrive one by one
  through Cloudflare (the browser's network panel shows the stream open, not one late response).
- 4.2 The visitor cookie is `Secure` and `HttpOnly`; the API log shows the visitor's own address, not Cloudflare's
  or the container network's.
- 4.3 SEC answers this server: one case, `regops investigate --case P01_FILED --mode live --no-llm`, run inside the
  `worker` image with its output under `var/`.
- 4.4 One live agent run from the UI, after asking the product owner and naming the case and the cost ceiling.
  Record its duration and the peak memory of `worker` (`docker stats`), and adjust the limits if needed.
- 4.5 Restart test: `docker compose restart` during a replay stream; the page reconnects and finishes.
- 4.6 The product owner confirms the OpenAI monthly budget is set.
- A failed check is fixed in this spec or listed in its Changelog as a known limitation before the README names
  the URL.

### Phase 5: Documents
- 5.1 `README.md`, short: what the product answers, the demo URL, one example report as a screenshot
  (`docs/images/`, taken from a replay on the public URL) with a legend of its parts (status, the two values and the
  delta, the cited SEC documents, the cause claim and its support label, the limitations), the eval4 headline in one
  line with a link to `benchmarks/eval4/RESULTS.md`, and links to the rest. It says that no license has been chosen.
- 5.2 `docs/DEVELOPMENT.md` takes the setup and command sections the README has today, unchanged in content.
- 5.3 `docs/adr/ADR-002-DEPLOYMENT.md`: one server, Compose, Cloudflare in front, images from CI, no backups; the
  reasons, the alternatives above, and the review triggers (memory pressure, a second instance, data worth keeping).
- 5.4 `AGENTS.md`: the status paragraph, a Task Router row for deployment, the `images` check in the CI notes.
  `images` is added to the required checks of `protect-main`, as `frontend` was in SPEC-006.
- 5.5 `Status: Done`, `git mv` to `implemented/`, links updated (`PRODUCT.md` §9, `AGENTS.md`).

## Implementation Status

| Phase | Status | Date | Notes |
|---|---|---|---|
| 1. Images and the production stack | Done | 2026-12-11 | `deploy/smoke.sh` passes locally; 915 tests pass, 0 skipped (`fixtures/raw/` present) |
| 2. The server | Done | 2026-12-11 | The origin certificate was issued from a request generated on the server |
| 3. Automatic deploy | In progress | 2026-12-11 | The job is written; its first run is the merge of this PR |
| 4. Launch checks | Done | 2026-12-11 | One live run; a stream cut in mid-run and a large filing were not exercised (see Changelog) |
| 5. Documents | In progress | 2026-12-11 | 5.1–5.4 done; 5.5 (`Done`, move to `implemented/`) waits for the first green `deploy` job |

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A live run on a large filing exceeds the worker's memory or, through swap, its 120 s time budget | Medium | none: the run ends `failed` or with the agent's stop reason, never with a number | Memory ceiling per service; Celery re-delivers a killed run, which resumes from its checkpoint, up to 3 attempts; Phase 4.4 measures | Some live cases may fail on 1 GB; the fix is a 2 GB droplet (ADR-002 trigger) |
| An empty SEC cache makes the first live run of each case slow | Low | none | The cache volume persists across deploys | First run per company is slower |
| A golden file enters the public image | High | leakage, not a wrong answer | Allowlist `.dockerignore`; the `images` job checks the image | None known |
| The deploy key leaks or a malicious change is merged | High | none (security) | Environment secrets limited to `main`; no `pull_request_target`; `deploy` has no `sudo`; application secrets are not in GitHub | The `docker` group is root-equivalent on that server; it hosts nothing else |
| Unbounded model spend | Low | none (cost) | Rate limits; one run at a time; the hard monthly budget on a separate OpenAI project | The budget can be used up; replays keep working |
| Cloudflare buffers or cuts the events stream | Medium | none: the page falls back to polling the run | Keep-alive comments; no buffering in nginx; Phase 4.1 and 4.5 check it | If it fails, the record is turned to "DNS only" with a Let's Encrypt certificate (a follow-up change) |
| Cloudflare changes its address ranges | Low | none: rate limits count Cloudflare's address instead of the visitor's | The ranges and their date are in `nginx.conf`; ADR-002 lists the check | Stale until someone updates them |
| A failed migration leaves the stack down | Medium | none | `migrate` must succeed before `api` and `worker` start; the old containers keep running until then; rollback by `IMAGE_TAG` | A schema change that is not backward compatible needs a planned deploy |
| The server is lost | Low | none | The runbook rebuilds it; replays come from the repository | Visitors' run history is gone (accepted, Q6) |

## Done Criteria

- `uv run pytest -q` green (state skips), `ruff`, `ruff format --check` and `mypy` clean; the frontend commands green.
- The `images` job is green on the PR, and `deploy` is green on `main`.
- `https://regops.mrdzen.com` passes every Phase 4 check, or the failed ones are listed as known limitations.
- No application secret and no server address is in the repository or in a workflow log.
- `README.md` names the demo URL and shows the example report; `ADR-002` is accepted.

## Changelog

### 2026-12-11
- Skeleton with open questions
- Q1–Q8 resolved; the target moved from the shared server to a dedicated 1 GB droplet behind Cloudflare; full design;
  `Status: Ready`
- Phase 1 done: `.dockerignore` (allowlist), `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`,
  `compose.prod.yml`, `deploy/smoke.sh`, the CI job `images`, two harness tests. Notes:
  - The backend image is about 960 MB (EdgarTools and its data libraries); the web image about 90 MB.
  - nginx resolves `api` through Docker's DNS on every request, so a re-created API container needs no nginx reload.
  - The web image builds with `vite build` only; the type check stays in the CI job `frontend`.
  - The harness test reads `compose.prod.yml` as text: PyYAML is only a transitive dependency.
- Phase 2.1 and 2.2 done: `deploy/setup-server.sh` ran on the server (Docker 29.10 with Compose 5.8, 2 GB of swap,
  `ufw` with 22 and 443 only, the user `deploy` without `sudo`, `/srv/regops/.env` with generated secrets);
  password login over SSH was already off. The GitHub environment `production` is limited to `main` and holds
  `DEPLOY_HOST`, `DEPLOY_SSH_KEY` and `DEPLOY_KNOWN_HOSTS`; the local private key is deleted. `docs/DEPLOYMENT.md`
  is the runbook.
- Phase 3 written: the `deploy` job. Changed from the first design: the server pulls with the job's token instead
  of public packages, and `IMAGE_TAG` and `COMPOSE_FILE` live in the server's `.env`, so plain `docker compose`
  commands work there. The job `images` is green on the PR.
- Phase 2.3 done: the origin certificate covers `regops.mrdzen.com` only and was issued from a request generated on
  the server, so its private key never left it (the runbook describes this way); the server's `.env` is complete.
- First start, by hand, before the merge: both images were built locally for amd64 and loaded over SSH, and the
  stack came up healthy on the server. Phase 4 so far:
  - `/health`, the app, a replay's report and its events answer through Cloudflare at `https://regops.mrdzen.com`.
  - 4.2 passes: the cookie is `Secure`, `HttpOnly`, `SameSite=Lax`; the API logs the visitor's own address, and a
    request sent straight to the server with a forged `CF-Connecting-IP` is logged under its real address.
  - 4.3 passes: `P01_FILED` live without a model ran on the server in 16 s with 9 SEC requests.
  - Idle memory: about 315 MB for the five services (worker 172 MB, API 93 MB, PostgreSQL 32 MB, nginx 12 MB,
    Redis 5 MB).
  - A re-created API container is found by nginx without a reload.
  - `http://regops.mrdzen.com` answered 522 (nothing listens on port 80). Fixed by turning on "Always Use HTTPS"
    for the zone in Cloudflare (product owner's decision); it now redirects to HTTPS.
- Phase 4 finished with one live agent run from the public URL (`P01_FILED`, approved by the product owner):
  - It completed in 25 s as `confirmed_correction` for 0.0204 USD, on the first attempt.
  - 4.1 passes: each of the 12 step events reached the client through nginx and Cloudflare within a second of
    being written to the database; nothing was held back until the end.
  - 4.4: the worker peaked at 395 MB of its 512 MB ceiling and settled at 286 MB; swap use rose from 134 to
    276 MB. The limits stay as designed.
  - 4.5, partly: the API container was re-created during the run. uvicorn finished the open stream before it
    stopped, so the stream was not cut; a reconnect with `Last-Event-ID` of the last event then returned only the
    end event, with no repeats. A stream cut in the middle of a run was not exercised on the server (the UI tests
    cover the page's side of it).
  - 4.6: the product owner confirmed the OpenAI project's monthly budget.
  - Not exercised: a live run on a large filing. The memory risk in the table above stays open.
  - Seen in the API log: the per-address limit counts a full IPv6 address, so a visitor with a /64 can rotate
    addresses; the per-visitor cookie limit and the OpenAI budget still apply.
- Phase 5.1–5.4 done: a short `README.md` (what it answers, the demo URL, one example report as
  `docs/images/report.png` with a legend, the eval4 headline, links); the former README is `docs/DEVELOPMENT.md`
  with its content unchanged; `docs/adr/ADR-002-DEPLOYMENT.md`; `AGENTS.md` (status, Ask First and Never rules for
  the server and secrets, the `images` and `deploy` jobs, a Task Router row, the architecture list). `images` is now
  a required check of `protect-main`.
