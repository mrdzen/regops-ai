# Deployment

The demo runs at <https://regops.mrdzen.com>: one small server behind Cloudflare, a Docker Compose stack
(`compose.prod.yml`), updated by the `deploy` job in `.github/workflows/ci.yml` on every push to `main`. The design
and its reasons are in `.ai/specs/implementation/SPEC-007-DEPLOYMENT.md` and `docs/adr/ADR-002-DEPLOYMENT.md`. The
server's address is not written in this repository; it is the GitHub secret `DEPLOY_HOST`.

## How a change goes live

1. A PR is merged into `main`.
2. The jobs `test`, `frontend` and `images` run; `images` builds both images and checks the whole stack on the runner
   (`deploy/smoke.sh`, which also runs locally).
3. `deploy` pushes the images to GHCR under the commit sha, copies `compose.prod.yml` to the server, runs
   `docker compose pull` and `docker compose up -d --wait` there, and then requests `/health` on the public URL.
   The one-shot service `migrate` applies the database migrations and re-seeds the recorded replays before the API
   and the worker start.

Only a push to `main` can deploy, and only runs from `main` can read the secrets of the GitHub environment
`production`.

## Setting up a server

Ubuntu 24.04 with 1 GB of RAM or more.

1. Create a key pair for the deploy job and run the setup script as `root`:

   ```bash
   ssh-keygen -t ed25519 -N "" -C regops-deploy -f deploy_key
   ssh root@<server> 'bash -s' -- "'$(cat deploy_key.pub)'" < deploy/setup-server.sh
   ```

   It installs Docker, adds 2 GB of swap, opens ports 22 and 443 only, creates the user `deploy` (Docker, no `sudo`),
   and writes `/srv/regops/.env` with a generated database password and cookie secret.
2. Store three secrets in the GitHub environment `production` (restricted to the branch `main`), then delete the
   local private key:

   ```bash
   gh secret set DEPLOY_HOST --env production --body "<server address>"
   gh secret set DEPLOY_SSH_KEY --env production < deploy_key
   ssh-keyscan <server> | gh secret set DEPLOY_KNOWN_HOSTS --env production
   ```

3. In Cloudflare: an A record for the host name, proxied, and SSL mode "Full (strict)". Then an origin certificate
   whose private key never leaves the server. On the server, as `root`:

   ```bash
   cd /etc/regops/tls && umask 077 && openssl genrsa -out origin.key 2048
   openssl req -new -key origin.key -subj "/CN=<host name>" -addext "subjectAltName=DNS:<host name>"
   ```

   Paste the printed request into SSL/TLS → Origin Server → Create Certificate → "Use my private key and CSR", with
   the host name as the only hostname, and save the certificate Cloudflare returns as
   `/etc/regops/tls/origin.pem` (owner `root`, mode 600, like the key).
4. Fill in the empty values of `/srv/regops/.env`: `EDGAR_IDENTITY` (a name and an e-mail address, which SEC
   requires), `OPENAI_API_KEY` (a key of its own project with a hard monthly budget), `LLM_MODEL` and, optionally,
   the two price variables.
5. Merge to `main`, or re-run the last `deploy` job.

Docker publishes port 443 itself, past `ufw`; the firewall rules matter for everything else on the server.

## Operating it

As `deploy` in `/srv/regops` (the `.env` there names the Compose file and the running version):

```bash
docker compose ps                         # every service and its health
docker compose logs -f --tail 100 api     # or worker, web, migrate, postgres, redis
docker stats --no-stream                  # memory against each service's ceiling
docker compose restart worker
```

- **Roll back**: `IMAGE_TAG=<older commit sha> docker compose up -d --wait`. The images of every deployed commit
  stay in GHCR (while the packages are private, `docker login ghcr.io` first). A rollback does not undo a database
  migration.
- **Change a secret**: edit `/srv/regops/.env`, then `docker compose up -d`.
- **Check that SEC answers this server** (one case, no model; the output stays in the worker's volume):

  ```bash
  docker compose run --rm worker regops investigate --case P01_FILED --mode live --no-llm \
    --out var/check --results-dir var/check
  ```

- **Cloudflare's address ranges** are listed in `frontend/nginx.conf` with the date they were copied. If they
  change, update the list; until then the per-address rate limit counts Cloudflare's address for the new ranges.

## What is not there

- No backups: the database holds visitors' run history and agent checkpoints only. The replays are re-seeded from
  `datasets/demo/runs/` on every deploy, the SEC cache refills itself, and a lost server is rebuilt with the steps
  above.
- No spend cap in code: the limits are the per-visitor and per-address rate limits, one run at a time, and the
  monthly budget of the OpenAI project.
- No log service or error tracker: `docker compose logs`, with rotation at 10 MB per service.
