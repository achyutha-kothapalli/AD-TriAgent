FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ARG APP_USER=triagent
ARG APP_UID=10001
ARG APP_GID=10001

# MetaDrive is installed from its pinned Git revision during uv sync.
RUN apt-get update \
    && apt-get install --no-install-recommends -y ca-certificates git gosu \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid "${APP_GID}" "${APP_USER}" \
    && useradd --system --uid "${APP_UID}" --gid "${APP_GID}" --home-dir /app --no-create-home "${APP_USER}"

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock /app/backend/
RUN cd /app/backend && uv sync --frozen --no-dev
COPY backend /app/backend
COPY customer_profiles /app/customer_profiles
RUN mkdir -p /app/data/runtime \
    && chown "${APP_USER}:${APP_USER}" /app/data/runtime
COPY --chmod=755 backend/docker-entrypoint.sh /usr/local/bin/triagent-entrypoint

WORKDIR /app/backend
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
ENTRYPOINT ["triagent-entrypoint"]
CMD ["/app/backend/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
