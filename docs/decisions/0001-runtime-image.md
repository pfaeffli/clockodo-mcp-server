# 0001: Runtime image on python:3.13-alpine; no Go rewrite (for now)

- Status: accepted
- Date: 2026-12-05
- Issues: #71–#76 (weekly Scheduled Security Scan failing since 2026-10-26)

## Context

The published image `ghcr.io/pfaeffli/clockodo-mcp-server:latest` (v0.8.0,
built 2026-10-03) was based on `python:3.13-slim` (Debian 13). It is only
rebuilt on a release tag, while the weekly scan pulls `:latest`. Debian keeps
publishing CVEs (and fixes) for packages the server never uses: util-linux,
ncurses, perl-base, apt, systemd libraries, shadow/login, tar. The image
drifted from "0 HIGH" at release to 57 HIGH + 1 CRITICAL (certifi) by
2026-12-05, so the gate failed every Monday and opened a new issue each time.

## Measurements (2026-12-05, Trivy, all severities, same source tree)

| Image                                   | Size   | Layers | CRIT | HIGH | MED | LOW | User      |
|-----------------------------------------|--------|--------|------|------|-----|-----|-----------|
| published v0.8.0 (`:latest`)            | 176 MB | 9      | 1    | 57   | 109 | n/a | appuser   |
| `python:3.13-slim`, rebuilt today       | 181 MB | 8      | 0    | 47   | 62  | 72  | appuser   |
| `distroless/python3-debian13:nonroot`   | 108 MB | 49     | 0    | 40   | 126 | 66  | 65532     |
| `chainguard/python:latest`              | 121 MB | 12     | 0    | 0    | 0   | 0   | 65532     |
| **`python:3.13-alpine` (chosen)**       | **103 MB** | **6** | **0** | **0** | **0** | **0** | appuser |

Every candidate listed the same tools per role over stdio (16 / 16 / 24 / 5 / 28
for default / employee / team_leader / hr_analytics / admin).

## Decision

1. **Runtime base `python:3.13-alpine`**: smallest and the only zero-CVE
   option with versioned, official tags. Multi-stage: git and the build happen
   in the builder; the final stage has no pip, no ensurepip/idlelib/tkinter,
   no compiler, no tests, and runs as the non-root `appuser`. Dependencies are
   installed from binary wheels only (`--only-binary=:all:`), so no sdist code
   runs at build time. musl wheels exist for every compiled dependency
   (cryptography, pydantic-core, rpds-py, cffi) on amd64 and arm64.
   - Chainguard was also clean but its free tier only offers a floating
     `latest` tag (no version pinning short of digests, Python minor floats).
   - Distroless-debian13 still carries Debian's system Python and libraries.
   The base is pinned by its multi-arch index digest in both stages;
   Dependabot (`docker` ecosystem) proposes digest bumps.
   What still ships, because the base image has it: busybox (`sh`, `wget`)
   and `apk`. Removing them would mean a distroless/static base (see above).
2. **`.trivyignore` emptied**: all Debian waivers are obsolete.
3. **Scheduled scan** comments on the open alert issue instead of opening a
   new one each week, and closes it once a scan passes.
4. **Dockle `DKL-DI-0004`** ("use apk add with --no-cache") is ignored in CI
   and `make docker-scan`: it is raised by a layer of the official
   `python:3.13-alpine` image itself, not by our Dockerfile.
5. **Smoke test in CI**: tests run on glibc (`Dockerfile.dev`), production on
   musl, so `docker-publish.yml` runs `scripts/smoke_image.py` against the
   built image (MCP stdio `initialize` + `tools/list` for every role).
6. **Drift remains possible** (a new Alpine CVE after a release), and merging
   this change fixes nothing until a release rebuilds `:latest`. The answer is
   a patch release, which rebuilds on the current base; the weekly scan is the
   trigger for it.

## Go rewrite: evaluated, not done

Rule adopted for this project: rewrite only if it shrinks the *optimised* image
by more than 50 % **and** full feature parity is proven by the same behaviour
tests and the live suite (`manual-test/live_test.py`).

- Size: a static Go binary (official `modelcontextprotocol/go-sdk`, net/http)
  on `scratch`/`distroless/static` would be roughly 10–20 MB, i.e. more than 50 %
  below 103 MB. The first condition would very likely hold.
- Parity: the 300+ behaviour tests are Python unit tests against Python
  internals (respx-mocked `ClockodoClient`, services, `build_server`). They
  cannot run against a Go binary without first being rewritten as black-box
  MCP-protocol tests, and the live suite does not run in CI yet (it needs a
  Clockodo trial company and its credentials as secrets). Parity can
  therefore not be *proven*, so the second condition fails.
- Benefit: the Python image is already zero-CVE; 103 MB is pulled once per
  host for a stdio server. A rewrite would double maintenance for a gain that
  is mostly cosmetic.

**Keep Python.** Revisit only if (a) the behaviour suite becomes black-box
(driving the server over MCP stdio with a mocked Clockodo HTTP endpoint) and
(b) the live suite runs in CI; both are worth doing on their own and would
make a parity proof cheap.
