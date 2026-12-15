# Live QA suite

`manual-test/live_test.py` exercises the server code against a REAL Clockodo
company and prints a PASS/FAIL table. It complements the mocked unit tests and
guards regressions that only show against the real API.

> **WARNING:** the suite writes and deletes time entries and absences. Run it
> only against a throwaway Clockodo trial company, never production.

## Scenarios

| # | Scenario | Expected |
|---|---|---|
| 1 | tools/list for every role | non-empty; employee does NOT expose `list_users` / `get_raw_user_reports` |
| 2 | identity | list-based user id equals `v4/users/me` |
| 3 | clock start/get/stop | stopped entry keeps text and billable |
| 4 | time zones (naive, +02:00, Z, -05:00, DST day) | stored instant equals independently computed UTC; naive = `CLOCKODO_TIMEZONE` local |
| 5 | entry ownership | editing/deleting/moving others' entries raises `PermissionError` |
| 6 | vacation create/list/edit, half day | edited = 3 days, half = 0.5, multi-day half day raises `ValueError` |
| 7 | sick days | types 4 and 5; type 4 without `sick_note` rejected by API |
| 8 | delete lifecycle | service delete of approved absence fails without `auto_cancel`; `delete_my_vacation` tool removes it |
| 9 | team leader | create + approve for employee (0 to 1); self-approval raises `PermissionError` |
| 10 | HR summary | non-empty |
| 11 | resources | current-entry with idle clock reports no running entry; recent-entries only own entries |
| 12 | cleanup | nothing left behind |

## Setup

1. Create a Clockodo trial company with an admin user, one extra employee user,
   a team (admin as leader, employee as member), a customer and a service,
   **and a customer named exactly `clockodo-mcp-live-test-marker`**. Without
   that marker the suite refuses to run, so credentials of a real company
   cannot be written to by mistake.
2. `cp manual-test/.env.live.template manual-test/.env.live` and fill in the
   credentials. Names default to "Demo Customer", "Demo Service",
   "Demo Employee" (override with `LIVE_CUSTOMER`, `LIVE_SERVICE`,
   `LIVE_EMPLOYEE`).
3. Test dates are based on the Monday `LIVE_WEEK` (default `2026-10-12`); the
   suite uses that week, the following week and the DST change day 2026-10-25.
   Pick a different Monday if those days are already used in your company.

`manual-test/.env.live` is git-ignored.

## Run

```bash
make live-test
```

Runs in the test Docker image with only the project directory mounted
read-only. The exit code is non-zero if any scenario FAILs or ERRORs. Secrets
are masked in output.

## Cleanup

Everything created is deleted at the end, even if a scenario failed. Running
clocks are stopped; approved absences are cancelled before deletion; items that
are already gone (404) count as cleaned. A cleanup row of FAIL lists what must
be removed by hand.

## In CI

`.github/workflows/live-test.yml` runs the same suite against the trial
company, using the repository secrets `CLOCKODO_TEST_API_USER`,
`CLOCKODO_TEST_API_KEY` (and the optional variable `CLOCKODO_TEST_BASE_URL`):

- **PRs labelled `live-test`**: from the PR's source tree. Required before
  merging any PR that changes API behaviour; the PASS/FAIL table lands in the
  job summary.
- **After a release** (`docker-publish.yml` succeeded on a `v*.*.*` tag): the
  published image is pulled, `scripts/smoke_image.py` checks `tools/list` for
  every role, and the suite runs *inside* the published image. A release is
  only done when this job is green.
- **Manually** via *Run workflow*, optionally with a published image tag.

Notes:

- Runs are serialised (one job-level concurrency group), because they all
  write to the same company. A newer queued run replaces an older *queued*
  one; re-run a cancelled release verification by hand.
- `docker-publish.yml` concludes "failure" on a tag until the GitHub release
  exists (its `attach-sbom` job). The release verification runs anyway, as
  soon as the image is pushed; if it was never pushed, the pull fails.
  Re-running `attach-sbom` after publishing the release completes
  docker-publish again and runs the verification a second time; that is
  expected and harmless.
- CI passes no `LIVE_CUSTOMER` / `LIVE_SERVICE` / `LIVE_EMPLOYEE` /
  `LIVE_WEEK`, so the trial company must use the default names ("Demo
  Customer", "Demo Service", "Demo Employee") and keep week 2026-10-12 free.
- The base URL defaults to `https://my.clockodo.com/api/`; override it with
  the repository *variable* `CLOCKODO_TEST_BASE_URL`.
- Fork PRs never receive the secrets.
