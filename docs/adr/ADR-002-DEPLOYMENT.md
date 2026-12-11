# ADR-002: Hosting and deployment of the public demo

- **Status:** accepted (2026-12-11)
- **Decision owner:** RegOps AI product owner
- **Basis:** SPEC-007 (`.ai/specs/implementation/SPEC-007-DEPLOYMENT.md`) and its launch checks

## 1. Context

`PRODUCT.md` §8 asks for a public URL with working replay and live modes, HTTPS, secrets outside the repository, a
health check, logs and deploy after tests. The demo is a portfolio project with a handful of visitors and one live
run at a time. The product owner already runs a server with other production sites and has the domain on Cloudflare.

## 2. Decision

1. **One dedicated small server** (1 vCPU, 1 GB of RAM, 2 GB of swap), used by nothing else.
2. **Docker Compose** (`compose.prod.yml`): nginx with the built UI, the API, one worker, a one-shot migration,
   PostgreSQL and Redis. Only nginx publishes a port. Every service has a memory ceiling.
3. **Cloudflare in front**, proxied, SSL mode "Full (strict)" with an origin certificate whose key was generated on
   the server. nginx takes the visitor's address from Cloudflare's header only on connections from Cloudflare.
4. **Images are built in CI**, never on the server, and pushed to GHCR under the commit sha.
5. **Automatic deploy** on every push to `main` after the checks, over SSH as a user without `sudo`. The deploy
   secrets live in a GitHub environment that only runs from `main` can read. Application secrets exist only in a
   file on the server.
6. **No backups, no spend cap in code, no log service.** The database holds nothing that cannot be re-created;
   spend is bounded by rate limits and a monthly budget at the model provider.

## 3. Alternatives

- **The existing shared server.** Rejected: about 900 MB of free memory next to other sites' database.
- **A platform such as Railway** (`PRODUCT.md` §8 named it as an option). Not chosen: the product owner decided on
  their own server and domain (2026-12-11).
- **Caddy instead of nginx.** Its automatic certificates add nothing behind Cloudflare's proxy.
- **Building on the server.** 1 GB of RAM cannot build the frontend.
- **A larger server (2 GB).** Deferred: the first live runs fit (the worker peaked at 395 MB of its 512 MB ceiling).

## 4. Consequences

- A lost server loses visitors' run history. It is rebuilt from `docs/DEPLOYMENT.md`; the replays come from the
  repository.
- A merged change is public within minutes; a bad one is rolled back by image tag, but a migration is not undone.
- Anyone with write access to the repository can deploy, and the deploy user can run any container on that server.
- Cloudflare's address ranges are copied into `frontend/nginx.conf` and go stale when Cloudflare changes them.

## 5. Review triggers

- A live run fails for lack of memory, or swap use stays high: move to 2 GB.
- Data appears that is worth keeping (accounts, saved work): add backups.
- More than one live run at a time is needed: a second worker changes the SEC rate-limit design first.
- Model spend approaches the monthly budget: add a daily cap in code (SPEC-005 Q7 left it out).
- Cloudflare publishes new address ranges: update `frontend/nginx.conf`.
