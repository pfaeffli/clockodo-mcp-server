# syntax=docker/dockerfile:1
# Runtime base: python:3.13-alpine. Measured 2026-12-05 against the old
# python:3.13-slim (Debian 13) image: 103 MB vs 181 MB, and no known CVE
# at any severity (Trivy) vs 47 HIGH / 62 MEDIUM / 72 LOW. The Debian base
# shipped util-linux, perl, ncurses, apt, systemd libs... that the server
# never uses, and their CVEs failed the weekly scan (#71-#76).
# See docs/decisions/0001-runtime-image.md.

# Stage 1: Builder. Installs the package (and git for setuptools-scm
# version discovery) into /install; nothing of this stage ships.
# Pinned by the multi-arch index digest; Dependabot (docker) bumps it.
FROM python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apk add --no-cache git

# Optional override for builds without a usable repository (e.g. worktrees)
ARG SETUPTOOLS_SCM_PRETEND_VERSION_FOR_CLOCKODO_MCP

# Copy project files including the repository metadata for version discovery
COPY . .

# Only binary wheels: a source build would need a compiler, which is not in
# this image, and would make the build depend on whatever the sdist runs.
RUN pip install --only-binary=:all: --no-binary=clockodo-mcp \
        --prefix=/install .

# Stage 2: Final. The installed package and its runtime dependencies only:
# no git, no pip, no compiler, no tests.
FROM python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Apply security patches; drop pip/ensurepip (unused at runtime, and pip's
# vendored packages carry their own CVEs) and stdlib parts no server needs.
RUN apk upgrade --no-cache \
    && python -m pip uninstall -y pip \
    && cd /usr/local/lib/python3.13 \
    && rm -rf ensurepip idlelib tkinter turtledemo pydoc_data \
    && rm -f /usr/local/bin/idle* /usr/local/bin/pydoc* \
    && adduser -D -s /sbin/nologin appuser

# Copy the installed files from the builder stage
COPY --from=builder /install /usr/local

# Default env vars for Clockodo (override at runtime)
ENV CLOCKODO_BASE_URL="https://my.clockodo.com/api/"

USER appuser
WORKDIR /home/appuser

# No HEALTHCHECK: the default transport is stdio, so there is no endpoint to
# probe, and spawning a second process only proves the entry point imports.
# Run SSE behind an orchestrator probe on the published port if needed.
#
# SSE example (binds all interfaces inside the container, so a bearer token is
# mandatory; publish the port on loopback only):
#   docker run -p 127.0.0.1:8000:8000 \
#     -e CLOCKODO_MCP_TRANSPORT=sse -e CLOCKODO_MCP_HOST=0.0.0.0 \
#     -e CLOCKODO_MCP_AUTH_TOKEN=... -e CLOCKODO_MCP_ALLOWED_HOSTS='localhost:*,127.0.0.1:*' \
#     clockodo-mcp

# Default command starts the MCP server entrypoint
ENTRYPOINT ["clockodo-mcp"]
