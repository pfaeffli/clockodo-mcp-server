# syntax=docker/dockerfile:1
# Runtime base: python:3.13-alpine, trimmed and flattened to one layer.
# Measured 2026-12-05: 81 MB (103 MB before trimming, 181 MB for the old
# python:3.13-slim/Debian 13 image) and no known CVE at any severity (Trivy)
# vs 47 HIGH / 62 MEDIUM / 72 LOW. The Debian base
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

# Stage 2: Trim. The runtime base plus the installed package, patched and
# stripped of what a stdio/SSE server never uses. Nothing here ships as a layer
# (see stage 3).
FROM python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e AS trim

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

# Measured trims (docs/decisions/0001-runtime-image.md), each verified by the
# smoke test and the black-box suite against the built image:
#  - tests/ directories and .pyi stubs of the installed packages;
#  - stdlib and extension modules a server never imports (unittest, sqlite3,
#    dbm, curses, the REPL, C test modules, build-only config dir);
#  - the stdlib as .pyc only. The official image ships it without bytecode, so
#    every start compiled ~400 modules from source (2.2 s to answer tools/list
#    instead of 1.1 s). Installed packages keep their sources.
# cryptography (15 MB) stays: mcp imports it unconditionally.
RUN set -eu; \
    py=/usr/local/lib/python3.13; sp=$py/site-packages; \
    find "$sp" \( -name tests -o -name test \) -type d -prune -exec rm -rf {} +; \
    find "$sp" -name '*.pyi' -delete; \
    cd "$py"; \
    rm -rf unittest doctest.py turtle.py sqlite3 dbm curses _pyrepl \
        config-3.13-x86_64-linux-musl __hello__.py __phello__ antigravity.py; \
    rm -f lib-dynload/_test*.so lib-dynload/_xx*.so lib-dynload/xx*.so \
        lib-dynload/_ctypes_test*.so lib-dynload/_tkinter*.so \
        lib-dynload/_curses*.so lib-dynload/_gdbm*.so lib-dynload/_dbm*.so \
        lib-dynload/_sqlite3*.so; \
    python -m compileall -b -q -j0 -x site-packages . >/dev/null; \
    find . -path ./site-packages -prune -o -name '*.py' -type f -print | xargs rm -f; \
    find . -path ./site-packages -prune -o -name __pycache__ -type d -print | xargs rm -rf

# Stage 3: Final. One layer: deletions in the trim stage would otherwise stay
# in the base image's layers and still be pulled (the base's own layer holds
# 18 MB that stage 2 removes). `scratch` has no ENV: PATH and LANG are what
# the python image sets; PYTHON_VERSION/GPG_KEY are informational only.
FROM scratch

COPY --from=trim / /

ENV PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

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
