# The backend image (SPEC-007): the API, the worker and the one-shot migration. Build from the repository root:
#   docker build -f backend/Dockerfile -t regops-backend .
# The image mirrors the repository layout under REGOPS_ROOT, with the SEC cache and the worker output as volumes.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv/regops/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY backend/alembic.ini ./
COPY backend/app ./app
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 regops
ENV REGOPS_ROOT=/srv/regops PATH=/srv/regops/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /srv/regops/backend
COPY --from=build /srv/regops/backend ./
COPY datasets/demo /srv/regops/datasets/demo
COPY benchmarks/eval4/summary.json /srv/regops/benchmarks/eval4/summary.json
COPY benchmarks/dev/cases.json /srv/regops/benchmarks/dev/cases.json
# Named volumes take their owner from these folders the first time they are mounted.
RUN mkdir -p /srv/regops/fixtures/raw /srv/regops/var && chown regops:regops /srv/regops/fixtures/raw /srv/regops/var
USER regops
EXPOSE 8000
CMD ["regops", "serve", "--host", "0.0.0.0"]
