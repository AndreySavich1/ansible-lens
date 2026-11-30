# syntax=docker/dockerfile:1

FROM node:22-bookworm-slim AS web-build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ENV NITRO_PRESET=node-server
RUN npm run build

FROM python:3.12-slim-bookworm AS api-deps
WORKDIR /app/backend
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates \
  && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml .
ENV PIP_DEFAULT_TIMEOUT=180 \
    PIP_RETRIES=10
# Install PyPI deps from pyproject only so code edits do not re-download wheels.
RUN --mount=type=cache,target=/root/.cache/pip \
    python -c "import pathlib, subprocess, sys, tomllib; deps=tomllib.loads(pathlib.Path('pyproject.toml').read_text())['project']['dependencies']; subprocess.check_call([sys.executable, '-m', 'pip', 'install', *deps])"

FROM python:3.12-slim-bookworm
WORKDIR /app
RUN apt-get update \
  && apt-get install -y --no-install-recommends curl git ca-certificates nginx openssh-client \
  && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
  && apt-get install -y nodejs \
  && rm -rf /var/lib/apt/lists/*

COPY --from=api-deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=api-deps /usr/local/bin /usr/local/bin
ENV PIP_DEFAULT_TIMEOUT=180 \
    PIP_RETRIES=10
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install ansible-core \
 && ansible-galaxy collection install ansible.posix community.general community.docker community.postgresql
COPY backend /app/backend
COPY docker /app/docker
COPY --from=web-build /app/.output /app/.output
RUN chmod +x /app/docker/entrypoint.sh

ENV DATABASE_PATH=/data/ansible-lens.db
ENV REPOS_ROOT=/data/repos
ENV HOST=0.0.0.0
ENV PORT=4242

EXPOSE 4242
VOLUME ["/data"]
ENTRYPOINT ["/app/docker/entrypoint.sh"]
