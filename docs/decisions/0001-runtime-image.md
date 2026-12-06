# 0001: Runtime image on python:3.13-alpine, trimmed; no Go rewrite (for now)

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
   - Round 2 (below) flattened the final stage into one layer and trimmed it:
     81 MB instead of 103 MB, and half the start-up time.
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
4. **Dockle `DKL-DI-0004`** ("use apk add with --no-cache") was raised by a
   layer of the official `python:3.13-alpine` image and was ignored in round 1.
   The flattened image of round 2 has no base layer, so the ignore is gone.
5. **Smoke test in CI**: tests run on glibc (`Dockerfile.dev`), production on
   musl, so `docker-publish.yml` runs `scripts/smoke_image.py` against the
   built image (MCP stdio `initialize` + `tools/list` for every role) and the
   black-box behaviour suite `tests/blackbox` (46 tests, MCP over stdio against
   a fake Clockodo API) against the amd64 image.
6. **Drift remains possible** (a new Alpine CVE after a release), and merging
   this change fixes nothing until a release rebuilds `:latest`. The answer is
   a patch release, which rebuilds on the current base; the weekly scan is the
   trigger for it.

## Round 2: trimming the Python image (2026-12-05, measured)

Image `Size` from `docker image inspect` (sum of layers), amd64, same source
tree. "Flattened" means the same content as one layer (`--squash-all`); every
other row is one change applied to that. Start-up is the median of 7 runs of
`initialize` + `tools/list` (admin role) inside the container.

| Variant                                              | Size     | Start-up | Verdict |
|------------------------------------------------------|----------|----------|---------|
| Round 1 image (6 layers)                             | 102.7 MB | 2.22 s   | |
| Same content as one layer                            | 84.3 MB  | 2.22 s   | **kept** (-18.4 MB: the base image's own layer still holds what the later `rm` deleted) |
| + remove every `__pycache__`                         | 72.9 MB  | 3.46 s   | rejected: -11 MB but +56 % start-up (non-root, no bytecode cache) |
| + remove `tests/`, `test/`, `*.pyi` of packages      | 83.4 MB  | 2.21 s   | **kept** (-0.8 MB) |
| + remove stdlib/C modules no server imports*         | 81.8 MB  | 2.28 s   | **kept** (-2.5 MB) |
| both of the above                                    | 80.9 MB  | 2.24 s   | |
| + compile the whole stdlib, keep sources             | 90.5 MB  | 1.15 s   | rejected: +9.6 MB |
| + stdlib as `.pyc` only (no `.py`)                   | **81.2 MB** | **1.14 s** | **kept**: the official image ships no stdlib bytecode, so each start compiled ~400 modules; stdlib frames in tracebacks have no source lines (accepted for the stdlib only; packages keep their sources) |
| + `.pyc` only for packages as well                   | 71.6 MB  | 1.17 s   | rejected: -9.6 MB more, but dependency tracebacks lose their source lines |
| + remove `cryptography`, `cffi`, `pycparser`         | 63.6 MB  | n/a      | rejected: `mcp` imports `cryptography` unconditionally (`mcp/server/request_state.py`), the server no longer starts; it is also a declared dependency of `mcp` (`pyjwt[crypto]`) |

\* `unittest`, `doctest`, `turtle`, `sqlite3`, `dbm`, `curses`, the REPL
(`_pyrepl`), the build-only `config-3.13-*` directory, C test modules
(`_test*`, `xx*`), `_tkinter`, `_curses*`, `_gdbm`, `_dbm`, `_sqlite3`.

**Result: 81.2 MB (-21 %), one layer, 0 vulnerabilities at any severity
(Trivy, Alpine 3.24), tools/list in 1.14 s instead of 2.22 s.** Where the 81 MB
go: `cryptography` 16 MB, `pydantic_core` 6 MB, `pydantic` 4 MB, `libpython`
6 MB, `tzdata` 3 MB, `mcp` 3 MB, the Alpine base 9 MB, the rest of the stdlib
and packages.

Verification of the kept variant: `scripts/smoke_image.py` (5 roles), the
black-box suite run inside the image against its own `clockodo-mcp` entry point
(36 passed, 10 expected failures, see `tests/blackbox/README.md`; unittest was
only available to pytest, not to the server), SSE start-up (`GET /sse` answers
`event: endpoint`), and Trivy on the saved image.

The flattening needs a `FROM scratch` final stage, which has no ENV: `PATH` and
`LANG` are set again by hand; the base image's informational `PYTHON_VERSION`
and `GPG_KEY` are not carried over.

## Go rewrite: evaluated, not done

Rule adopted for this project: rewrite only if it shrinks the *optimised* image
by more than 50 % **and** full feature parity is proven by the same behaviour
tests and the live suite (`manual-test/live_test.py`).

- **Size, now computed.** A prototype with the official
  `modelcontextprotocol/go-sdk` (v1.9.0, Go 1.25.14): one tool (`health`) over
  stdio plus an `net/http` GET to a configurable URL, built with
  `CGO_ENABLED=0 -trimpath -ldflags="-s -w"` (binary 8.1 MB), on `scratch` with
  the CA bundle and a numeric non-root user: **8.3 MB image**. It answered
  `initialize` and `tools/list` over stdio and returned an `isError` result
  with the cause for an unreachable API. Against the optimised Python image
  (81.2 MB) that is -90 %, so **the size condition holds** (it would have held
  against 103 MB as well). The real server has 28 tools, prompts, resources, SSE
  and HTTP paging/retry code, which adds some MB but not enough to approach the
  limit (50 % of 81.2 MB is 40.6 MB).
- **Parity, not proven.** What exists now: a black-box suite (`tests/blackbox`,
  46 tests) that drives a server only through MCP stdio with a fake Clockodo API
  and can run against any command (`BLACKBOX_SERVER_CMD`); it already passes
  against the source tree and the built image. What is missing:
  1. A Go implementation of all 28 tools, the 5 role gates, prompts, resources,
     the SSE transport with bearer token / Host allow-list, time-zone handling,
     paging and retry. None exists.
  2. Black-box coverage of what the 300+ Python unit tests check but the 46
     black-box tests do not yet: the HR compliance maths, absence/team-leader
     edge cases, paging and retry behaviour, SSE auth. Unit tests against
     Python internals cannot run against Go.
  3. The error-cause tests (#70) must run as hard requirements
     (`BLACKBOX_REQUIRE_CAUSE=1`); on this branch they are expected failures
     because #70 is not merged.
  4. The live suite (`manual-test/live_test.py`) run against a Clockodo trial
     company for both implementations. It has never run in CI (it needs the
     trial company's credentials as secrets), so this condition is open.
- Benefit: the Python image is already zero-CVE and pulled once per host for a
  stdio server; a rewrite would double maintenance (or replace it) and add its
  own dependency surface (the Go SDK pulls `golang-jwt`, `oauth2`, ...).

**Keep Python.** The size condition is met; the parity condition is not, because
there is no Go implementation and the live suite has not run. Revisit only if
someone commits to items 1 to 4; items 2 to 4 are worth doing on their own.
