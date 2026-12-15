# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Read-only Clockodo coverage (see docs/api-coverage.md). Own data (`USER_READ`): `get_my_time_summary`, `search_my_entry_texts`, `get_my_target_hours`, `get_my_work_times`, `get_my_vacation_entitlement`, `get_my_overtime_carry`. Master data: `list_nonbusiness_days`, `list_lump_sum_services`, `list_subprojects`. User directory (`TEAM_LEADER`, `HR_READONLY`, `ADMIN_READ`): `list_teams`. `TEAM_LEADER`: `get_team_time_summary`, limited to the teams the caller leads (company-wide and `texts_id` grouping with `ADMIN_READ`). `ADMIN_READ`: `list_project_reports`. Without `ADMIN_READ`, `list_subprojects` and `list_lump_sum_services` omit `budget`, `billed_money`, `revenue_factor` and `price`. `HR_READONLY` / `ADMIN_READ`: `get_user_target_hours`, `get_user_work_times`, `get_user_vacation_entitlement`, `get_user_overtime_carry`.

## [0.9.0] - 2026-12-07

### Added
- `make live-test`: live end-to-end QA suite (`manual-test/live_test.py`) against a Clockodo trial company, with regression assertions for the 0.8.0 review fixes.

### Changed
- **Runtime image on `python:3.13-alpine`** (#71–#76): 103 MB instead of 176 MB, 6 layers, 0 known CVEs at any severity (was 1 CRITICAL / 57 HIGH on the published 0.8.0). Binary wheels only, no pip/ensurepip in the final stage, non-root. Entrypoint unchanged. Rationale and numbers: `docs/decisions/0001-runtime-image.md`.
- **Dev toolchain** updated: ruff 0.17.6, black 26.12.0, mypy 2.4.1, pylint 4.1.5, pytest 9.2.0, isort 9.0.2; `requirements/dev.txt` recompiled. New lint findings fixed in code (e.g. `__version__` fallback now catches only `PackageNotFoundError`).
- **CI actions** bumped within their major versions, still pinned by commit SHA: `anchore/sbom-action` v0.24.4, `anthropics/claude-code-action` v1.0.296, `github/codeql-action/upload-sarif` v4.39.5 (#92). Major bumps via Dependabot: `actions/checkout` v7.0.1 (#84), `docker/build-push-action` v7.4.0 (#83), `actions/github-script` v9.0.0 (#80).
- **Dependabot** configured for the Docker base image, GitHub Actions and pip (#79).

### Fixed
- **Tool errors name their cause** (#70): network failures (`Clockodo API unreachable: Temporary failure in name resolution (my.clockodo.com)`), timeouts, HTTP errors (status, method, path and Clockodo's message) and argument/permission checks now reach the MCP client instead of the bare `Error executing tool <name>`. Only this package's own argument/permission errors and Clockodo HTTP errors are reported; anything else (e.g. a non-JSON body from a proxy) stays generic. HTTP errors carry Clockodo's `error.message`, not the whole body.

### Security
- `.trivyignore` emptied: all Debian waivers are obsolete.
- The weekly scan comments on the open alert issue instead of opening a new one each week.
- Error texts redact `CLOCKODO_API_USER` / `CLOCKODO_API_KEY`, and protocol errors (which quote raw header values) get a fixed text (#70).
- `CLOCKODO_API_USER` / `CLOCKODO_API_KEY` are stripped of surrounding whitespace, so a trailing newline from a CRLF `.env` no longer breaks every request.
- The retry warning logs only the exception type, not its text (could quote a header value).
- "Could not find user" no longer quotes the API user's e-mail.
- `certifi>=2026.10.18` (runtime): drops the distrusted emSign roots (CVE-2026-144304, critical).
- Dev tools: `black` 26.10.1 (CVE-2026-114134), `pylint` 4.0.9 (CVE-2026-114608). `requirements/dev.txt` recompiled on Python 3.13 (was 3.10, which the project never runs on).

## [0.8.0] - 2026-10-04

### Breaking
- **SSE** binds `127.0.0.1` by default; a non-loopback host requires `CLOCKODO_MCP_AUTH_TOKEN`, and the Host header must match `CLOCKODO_MCP_ALLOWED_HOSTS` (#54).
- **Times without a zone** are now read as `CLOCKODO_TIMEZONE` (default Europe/Zurich) instead of UTC (#52).
- **Employee role** no longer gets `list_users` or `get_raw_user_reports`; admin placeholder tools are gone (#53).
- **`edit_my_time_entry` / `edit_team_member_entry`** take typed parameters instead of a `data` dict (#56).
- **Unknown `CLOCKODO_MCP_ROLE` / `CLOCKODO_MCP_TRANSPORT`** values now fail at startup (#54).

### Added
- **Date range limits** (#58): `get_my_time_entries` refuses ranges longer than 366 days or with `time_until` not after `time_since` (`ValueError`).
- **Error-path tests** (#58): `_request` is tested for 401/403/404/422/500/timeout.
- **`ClockodoClient.get_me()`** (#55): `GET v4/users/me`. `UserService.get_current_user_id` uses it and only falls back to the old email scan of `v3/users` on a 404.

### Removed
- **Dead code** (#58): the empty `models` package and the unused `get_user_profile_resource`.

### Changed
- **Error details** (#58): the `Details:` text appended to API errors is cut to 500 characters and logged at WARNING instead of ERROR.
- **HR service** (#58): `check_overtime_compliance` and `check_vacation_compliance` derive their violations from `hr_analyzer.get_hr_violations`; output unchanged.
- **Docs and config** (#58): README, `.env.example` and `docker-compose.yml` now match the current env vars and mcp >= 2.3.
- **Typed edit tools** (#56): `edit_my_time_entry` and `edit_team_member_entry` take explicit optional params (`time_since`, `time_until`, `text`, `customers_id`, `services_id`, `projects_id`, `billable` 0/1/2) instead of a free-form `data` dict. Times are normalised to UTC like in `add_my_time_entry`; only passed fields are sent and at least one is required. `users_id` can no longer be passed, so entries can't be moved to another user.
- **`create_team_member_vacation`** (#56): `auto_approve` now defaults to `False`.
- **`delete_my_vacation`** (#56): withdraws (cancels) an approved absence before deleting it; Clockodo refuses to delete approved absences otherwise.
- **Fail-fast config** (#54): unknown `CLOCKODO_MCP_ROLE` or `CLOCKODO_MCP_TRANSPORT` raise `ValueError` at startup instead of silently falling back.
- **`--version`** (#54): `clockodo-mcp --version` prints the version and exits. The Docker `HEALTHCHECK` (`clockodo-mcp --help`) is removed: stdio has no endpoint to probe.
- **Shared HTTP client with retry** (#55): Requests go through one lazily created `httpx.Client` per `ClockodoClient` instead of opening a connection each time. GET, PUT and DELETE are retried up to 3 times (0.5 s, 1 s, 2 s backoff, `Retry-After` honoured up to 10 s) on 429, 502, 503, 504 and transport errors. POST is never retried.
- **`delete_my_vacation(auto_cancel=True)`** (#55): Only 4xx errors from the cancel step are ignored (logged at INFO); other errors are raised. Ownership is checked once.
- **CI hardening** (#57): the Tests workflow now runs `make format-check`, `make lint`, `make type` and `make test` in Docker (the unused host Python setup is gone; job name `test (3.12)` unchanged). Image publishing on version tags now waits for a passing `make test`. Coverage fails below 90%. All actions are pinned by commit SHA and Dockle by version and digest.

### Fixed
- **Pagination** (#55): `list_users`, `list_customers`, `list_projects`, `list_services` and `list_entries` read only page 1; they now fetch all pages (capped at 100) and return the combined list.
- **`get_user_reports` errors** (#55): Goes through the shared request path, so Clockodo's error details are kept in the message.
- **Claude review bot** (#57): the review workflow ended after 2 turns without commenting because `--allowedTools` allowed only the inline-comment tool, so Claude could neither read the PR nor post. It now also allows `gh pr diff/view/comment`, `Read`, `Grep` and `Glob`, and the job has `pull-requests: write`.
- **Time zones** (#52): naive times are now interpreted as `Europe/Zurich` (configurable via `CLOCKODO_TIMEZONE`) and every time is sent to Clockodo as UTC `...Z`; offsets like `+02:00`/`-05:00` are converted instead of being passed through or rejected; date-only input is refused. `clockodo://recent-entries` no longer sends a rejected space-separated format and only lists the current user's entries; `clockodo://current-entry` no longer crashes when no clock runs.
- **Entry reassignment**: `edit_my_time_entry` refused other users' entries but still let `data={"users_id": …}` move your own entry to someone else. Changing `users_id` to another user is now refused.

### Security
- **Team leader safeguards** (#56): `approve_vacation_request`, `reject_vacation_request` and `adjust_vacation_dates` refuse the team leader's own absence (a team leader's assistant could approve the leader's own absence); `create_team_member_vacation` refuses `auto_approve` for yourself. The current user comes from the new `ClockodoClient.get_me()`.
- **Role gate** (#53): every tool, resource and prompt is now registered according to the configured role via `build_server(cfg)`. Employees no longer get `list_users` (everyone's names and e-mail addresses), `get_raw_user_reports` (admin only) or resources they have no tool for; `list_users` needs team_leader, hr_analytics or admin. Prompts are registered only with `USER_EDIT`. The admin placeholder tools ("coming soon") are removed. All tools carry MCP annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`) so clients can ask before writes, and tools returning Clockodo free text state that it is data, not instructions. Role tests now assert the real registration instead of a hand-written list.
- **SSE hardening** (#54): `CLOCKODO_MCP_HOST` now defaults to `127.0.0.1` (was `0.0.0.0`). DNS-rebinding protection is always enabled with hosts from the new `CLOCKODO_MCP_ALLOWED_HOSTS` (default `127.0.0.1:*,localhost:*`). SSE on a non-loopback host refuses to start without `CLOCKODO_MCP_AUTH_TOKEN`; when a token is set it is enforced as a bearer token on every request (constant-time compare). **Docker users of SSE must now set `CLOCKODO_MCP_HOST=0.0.0.0` and `CLOCKODO_MCP_AUTH_TOKEN`.**
- **manual-test Jupyter** (#54): bound to `127.0.0.1`, token login restored, `GRANT_SUDO` removed, image pinned, only `manual-test/` and `src/` mounted, credentials via `env_file`. The notebook skips all writing cells unless `ALLOW_WRITES = True`.
- **`.dockerignore`** (#54): `.env*`, `.git`, caches and `manual-test` no longer enter the build context.

## [0.7.0] - 2026-10-03

### Added
- **Sick days** (#30): New `add_my_sick_day(date_since, date_until, sick_note=False, child=False)` tool (absence type 4, or 5 for a sick day of a child). `create_team_member_vacation` accepts `sick_note` and sends `False` for types 4 and 5 when omitted, as Clockodo requires the field there.

### Fixed
- **API error details** (#30): Clockodo's JSON error body is now included in the raised error message (`... - Details: ...`); previously it was swallowed and only the bare HTTP error was shown.
- **Own-record checks** (#43): `cancel_my_vacation`, `delete_my_vacation`, `edit_my_entry` and `delete_my_entry` now refuse absences and entries that belong to other users, even with a team-leader API key, like `edit_my_vacation` already did.

### Changed
- **Code-scanning noise** (#34): Trivy SARIF uploads are limited to CRITICAL/HIGH (`limit-severities-for-sarif`), matching the CI gate. Previously the arm64 upload listed every MEDIUM/LOW base-image finding as an open alert; MEDIUM stays visible in the informational table step.
- **mcp 2.x SDK** (#36): Moved from the `mcp<2` pin to `mcp>=2.3,<3`. `FastMCP` is now `MCPServer` (`mcp.server.mcpserver`), and the SSE host and port are passed to `run()` instead of the constructor. Tools, resources and transports behave as before.

## [0.6.0] - 2026-10-03

### Added
- **Half-day vacations** (#39, #42, #44): `add_my_vacation` takes `half_day=True` for a single-day half-day absence (Clockodo rejects multi-day half days, so the tool does too before calling the API). New `edit_my_vacation(absence_id, date_since, date_until, half_day)` changes the dates or half-day flag of your own absence, e.g. to turn a 4-day vacation into 3.5 days: shorten it to the full days and add the half day separately. It refuses absences that belong to other users, even with a team-leader API key.

### Changed
- **SBOM release upload** (#41): A separate `attach-sbom` job with only `contents: write` uploads the per-arch SBOMs to the GitHub release; `build-and-scan` stays read-only. Publish the release right after pushing the tag, or re-run `attach-sbom` afterwards.

## [0.5.0] - 2026-10-02

### Added
- **Self-Service Absence Listing** (#25, #27): New `get_my_absences(year, absence_type=None)` tool lists the authenticated user's absences for a year across all statuses (enquired, approved, declined, cancelled). Each entry includes the `id` required by `delete_my_vacation` / `adjust_vacation_dates`, plus `date_since`, `date_until`, `type`, `status` and `count_days`. Filtering by user and type happens server-side via `filter[users_id]` / `filter[type]`.
- **Claude Code GitHub workflows** (#32): Automatic Claude code review on same-repo PRs (skipped for forks, superseded runs cancelled) and `@claude` mentions in issues and PRs.

### Fixed
- **HR Overtime Double-Count** (#24): `get_hr_summary` / `check_overtime_compliance` no longer add the prior-year overtime carryover on top of `diff`. Clockodo's `diff` already includes the carryover, so the previous behaviour inflated balances and produced false-positive `excessive_overtime` violations. `overtime_hours` now equals `diff / 3600`.
- **Absence type docs**: Docstrings for `add_absence` / team-leader absence tools now match Clockodo's codes (2 = special leave, 3 = overtime reduction, 4 = sick day); type 2 was previously documented as "Illness".

### Security
- **Dependabot alerts cleared** (#28, #31): Runtime floors `anyio>=4.14.2` (critical TLS host-name spoofing) and `idna>=3.15`; dev dependencies bumped (black, wheel, pytest, python-dotenv, pygments).
- **Trivy waivers** (#29, #31): Unfixable Debian base-image CVEs triaged in `.trivyignore` with expiry dates and reachability notes; expired waivers refreshed; `pip` dropped from the runtime image.
- **CI determinism**: Pinned `mcp<2` and `ruff` to match the lockfile.

## [0.4.1] - 2026-05-10

See the [v0.4.1 release notes](https://github.com/pfaeffli/clockodo-mcp-server/releases/tag/v0.4.1).

## [0.4.0] - 2026-02-15

See the [v0.4.0 release notes](https://github.com/pfaeffli/clockodo-mcp-server/releases/tag/v0.4.0).

## [0.3.2] - 2026-02-10

See the [v0.3.2 release notes](https://github.com/pfaeffli/clockodo-mcp-server/releases/tag/v0.3.2).

## [0.3.1] - 2026-01-14

### Added
- **Automated Versioning**: Implemented `setuptools-scm` to synchronize project version with Git tags automatically.
- **Dynamic Version Discovery**: Updated package to retrieve version information at runtime using `importlib.metadata`.

### Fixed
- **Development Environment**: Fixed `Dockerfile.dev` build failure by providing a fallback version for `setuptools-scm` during the build phase.
- **Code Quality**: Excluded auto-generated `_version.py` from Black, isort, Ruff, and Pylint to prevent pipeline failures.
- **CI/CD Pipeline**: Fixed persistent permission errors in the linting pipeline by disabling Ruff's cache (`--no-cache`) and redirecting other tool caches to `/tmp`. Removed unsupported `--no-cache` flag from `isort`.

### Security
- **Multi-stage Docker Build**: Optimized Docker image by using a multi-stage build, excluding build-time dependencies like `git` and the `.git` directory from the final deliverable.

## [0.3.0] - 2026-01-14
(This version was used for testing automated tagging)

## [0.2.0] - 2026-01-14

### Added
- **Project Discovery**: Added `list_projects` tool to discover Clockodo projects.
- **Project Resource**: Added `clockodo://projects` resource for LLM context.
- **Enhanced Tools**: Support for `projects_id` in `start_my_clock` and `add_my_time_entry`.
- **API Version Documentation**: New section in `README.md` explaining version handling strategy.

### Changed
- **API Modernization**: Upgraded all endpoints to latest stable versions:
    - **v4**: Projects, Services, Absences.
    - **v3**: Users, Customers.
    - **v2**: Clock, Time Entries.
- **Robust Client**: Implemented `__post_init__` URL normalization to handle malformed `CLOCKODO_BASE_URL` (e.g., stripping `/v2/` suffixes).
- **Response Normalization**: Unified data structures by mapping generic `data` keys to plural resource keys (e.g., `users`, `projects`).
- **Improved User Service**: Enhanced `get_current_user_id` to reliably identify authenticated users across different API response patterns.
- **Manual Testing**: Expanded Jupyter notebook with comprehensive end-to-end workflows.

### Fixed
- **404 Route Not Found**: Resolved issues where incorrect base URLs led to invalid API paths (e.g., `.../api/v2/v3/users`).
- **Inconsistent Responses**: Fixed parsing errors for v3/v4 endpoints that returned data under a generic `data` key instead of plural keys.
- **User Discovery**: Fixed failure to identify the authenticated user when the email address matched but the response structure was unexpected.

### Security
- **Pipeline Verification**: Verified with full suite of security scans (Trivy, Dockle, License check).
