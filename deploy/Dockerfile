# Agora packaged application image (spec §20.3, T8.2).
#
# Multi-stage:
#   1. frontend — build the Vite production SPA (tsc + vite build) with pnpm.
#   2. backend  — install Python dependencies from the pinned uv.lock (no dev
#                 group), then install the `agora` package itself.
#   3. runtime  — slim final image: python + nvidia-ml lib, non-root user,
#                 frontend + backend code, entrypoint that runs Alembic to
#                 head before starting the given command.
#
# The image carries NO package-registry access at runtime (SEC-13): it is a
# build-time only concern. The runtime network egress is declared in
# deploy/compose.yaml (the `app` profile), where it is scoped to the public
# research-fetch path and the validated host-inference bridge (§2.3).

ARG PYTHON_BASE=python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df
ARG NODE_BASE=node:20-alpine

# --- 1. frontend ----------------------------------------------------------------
FROM ${NODE_BASE} AS frontend
WORKDIR /src/frontend
# pnpm is the package manager pinned in package.json (12.21.0). corepack ships
# with node; enable it and let it resolve the pinned version.
RUN corepack enable && corepack prepare pnpm@12.21.0 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build
# Output is frontend/dist (Vite default outDir).

# --- 2. backend -----------------------------------------------------------------
FROM ${PYTHON_BASE} AS backend
WORKDIR /src/backend
# uv is the build/install tool the project standardizes on (spec §20.4).
RUN pip install --no-cache-dir uv
COPY backend/uv.lock backend/pyproject.toml backend/alembic.ini ./
COPY backend/src ./src
COPY backend/migrations ./migrations
# Production deps only (the dev group — pytest/ruff/mypy — is excluded). uv
# --frozen guarantees the exact pinned versions from the lockfile.
RUN uv sync --frozen --no-dev --no-install-project \
    && uv pip install --no-cache-dir --no-deps .

# --- 3. runtime -----------------------------------------------------------------
FROM ${PYTHON_BASE} AS runtime
# §19.2 GPU sampler: pynvml dlopens libnvidia-ml.so.1. Debian's libnvidia-ml1
# .deb (non-free) hard-Depends on nvidia-alternative, which drags in GLX
# alternatives this image must not carry — so the library is installed from
# the pinned, SHA256-verified .deb via `dpkg -x` (extract only: no
# dependency resolution, no maintainer scripts). ca-certificates is needed
# for the HTTPS research fetches (§12.3); procps gives the worker healthcheck
# its `pgrep`. Without the host /dev/nvidia* nodes (only the worker mounts
# them) the sampler degrades to "unavailable" (T7.2); the lib's presence
# alone never forces a GPU to be present.
ARG NVML_DEB_URL=http://deb.debian.org/debian/pool/non-free/n/nvidia-graphics-drivers/libnvidia-ml1_535.261.03-1_amd64.deb
ARG NVML_DEB_SHA256=c729da6ab729309dc3f481fe4d38f04ea03b0793154b0962b60117d2f37d082e
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl procps \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL "${NVML_DEB_URL}" -o /tmp/libnvidia-ml1.deb \
    && echo "${NVML_DEB_SHA256} /tmp/libnvidia-ml1.deb" | sha256sum -c - \
    && dpkg -x /tmp/libnvidia-ml1.deb /tmp/nvml \
    && install -m 755 /tmp/nvml/usr/lib/x86_64-linux-gnu/nvidia/current/libnvidia-ml.so.1 \
        /usr/lib/x86_64-linux-gnu/ \
    && ln -sf /usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1 /usr/lib/x86_64-linux-gnu/libnvidia-ml.so \
    && ldconfig \
    && rm -rf /tmp/nvml /tmp/libnvidia-ml1.deb
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    AGORA_FRONTEND_DIR=/app/frontend/dist
WORKDIR /app
# Non-root runtime user (SEC-2: least privilege; the app never needs root).
RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin agora
# Backend venv + package (from the backend stage).
COPY --from=backend /src/backend/.venv /app/.venv
COPY --from=backend /src/backend/src /app/src
COPY --from=backend /src/backend/migrations /app/migrations
COPY --from=backend /src/backend/alembic.ini /app/alembic.ini
# Frontend production build (served from the API, §20.3).
COPY --from=frontend /src/frontend/dist /app/frontend/dist
# Debate driver (ops/research): baked into /tmp so POST /api/operator/debate
# can spawn it without the host-side `docker cp` in launch_debate.sh.
COPY ops/research/debate_session.py ops/research/debate_arms.py ops/research/seat_telemetry.py /tmp/
# Entrypoint.
COPY deploy/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh
ENV PATH="/app/.venv/bin:$PATH"
USER agora
EXPOSE 8400
ENTRYPOINT ["/app/entrypoint.sh"]
# `python -m uvicorn` (not the console script): the uvicorn shebang in the
# venv points at the BUILD stage's venv path, which does not exist in the
# runtime image. `python -m` uses the runtime venv's interpreter directly.
CMD ["python", "-m", "uvicorn", "agora.main:build_app", "--factory", "--host", "0.0.0.0", "--port", "8400"]
