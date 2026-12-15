"""Generate docs/api-coverage.md from the official Clockodo OpenAPI spec.

usage:
    curl -sL https://docs.clockodo.com/openapi.yaml -o /tmp/clockodo-openapi.yaml
    python3 -I scripts/gen_api_coverage.py /tmp/clockodo-openapi.yaml > docs/api-coverage.md

The decisions live in EXACT and PREFIX below; an operation without one
stops the script, so a new upstream endpoint cannot slip through unreviewed.
Needs PyYAML.
"""

import sys

import yaml

SPEC_VERSION_NOTE = "https://docs.clockodo.com/openapi.yaml"

# (method, path) -> (status, decision). Status: yes | new | no.
# Anything not listed falls back to the prefix rules below.
EXACT = {
    ("GET", "/v3/users"): ("yes", "`list_users` (team leader, HR, admin)"),
    ("GET", "/v4/users/me"): ("yes", "used to resolve the caller's own user id"),
    ("GET", "/v3/customers"): ("yes", "`list_customers`, resource `clockodo://customers`"),
    ("GET", "/v4/services"): ("yes", "`list_services`, resource `clockodo://services`"),
    ("GET", "/v4/projects"): ("yes", "`list_projects`, resource `clockodo://projects`"),
    ("GET", "/userreports"): ("yes", "HR compliance tools, `get_raw_user_reports` (admin)"),
    ("GET", "/v2/clock"): ("yes", "`get_my_clock`, resource `clockodo://current-entry`"),
    ("POST", "/v2/clock"): ("yes", "`start_my_clock`"),
    ("DELETE", "/v2/clock/{id}"): ("yes", "`stop_my_clock`"),
    ("GET", "/v2/entries"): ("yes", "`get_my_time_entries`, resource `clockodo://recent-entries`"),
    ("POST", "/v2/entries"): ("yes", "`add_my_time_entry`"),
    ("GET", "/v2/entries/{id}"): ("yes", "ownership checks before edit/delete"),
    ("PUT", "/v2/entries/{id}"): ("yes", "`edit_my_time_entry`, `edit_team_member_entry`"),
    ("DELETE", "/v2/entries/{id}"): ("yes", "`delete_my_time_entry`, `delete_team_member_entry`"),
    ("GET", "/v4/absences"): ("yes", "`get_my_absences`, `list_pending_vacation_requests`"),
    ("POST", "/v4/absences"): ("yes", "`add_my_vacation`, `add_my_sick_day`, `create_team_member_vacation`"),
    ("GET", "/v4/absences/{id}"): ("yes", "ownership checks"),
    ("PUT", "/v4/absences/{id}"): ("yes", "`edit_my_vacation`, approve/reject/adjust (team leader)"),
    ("DELETE", "/v4/absences/{id}"): ("yes", "`delete_my_vacation`"),
    # --- batch 1: read-only additions ---
    ("GET", "/v2/entrygroups"): ("new", "`get_my_time_summary` (own), `get_team_time_summary` (team leader: own teams only, no `texts_id` grouping; admin: company-wide)"),
    ("GET", "/v3/entriesTexts"): ("new", "`search_my_entry_texts` (own descriptions, for consistent wording)"),
    ("GET", "/v2/nonbusinessDays"): ("new", "`list_nonbusiness_days` (public holidays, any role with master data)"),
    ("GET", "/targethours"): ("new", "`get_my_target_hours` (own), `get_user_target_hours` (HR, admin)"),
    ("GET", "/v2/workTimes"): ("new", "`get_my_work_times` (own), `get_user_work_times` (HR, admin)"),
    ("GET", "/v2/holidaysQuota"): ("new", "part of `get_my_vacation_entitlement` / `get_user_vacation_entitlement`"),
    ("GET", "/v3/holidaysCarry"): ("new", "part of `get_my_vacation_entitlement` / `get_user_vacation_entitlement`"),
    ("GET", "/v3/overtimeCarry"): ("new", "`get_my_overtime_carry` (own), `get_user_overtime_carry` (HR, admin)"),
    ("GET", "/v3/teams"): ("new", "`list_teams` (team leader, HR, admin)"),
    ("GET", "/v4/lumpSumServices"): ("new", "`list_lump_sum_services` (master data; `price` only for admin)"),
    ("GET", "/v3/subprojects"): ("new", "`list_subprojects` (master data; budget and revenue fields only for admin)"),
    ("GET", "/v4/projects/reports"): ("new", "`list_project_reports` (admin only: company-wide budget and revenue)"),
    # --- reads deliberately not exposed ---
    ("GET", "/v3/customers/{id}"): ("no", "covered by `list_customers` (the list already returns every field); no extra tool"),
    ("GET", "/v4/projects/{id}"): ("no", "covered by `list_projects`"),
    ("GET", "/v4/services/{id}"): ("no", "covered by `list_services`"),
    ("GET", "/v3/users/{id}"): ("no", "covered by `list_users`"),
    ("GET", "/v3/teams/{id}"): ("no", "covered by `list_teams`"),
    ("GET", "/v4/lumpSumServices/{id}"): ("no", "covered by `list_lump_sum_services`"),
    ("GET", "/v3/subprojects/{id}"): ("no", "covered by `list_subprojects`"),
    ("GET", "/v2/nonbusinessDays/{id}"): ("no", "covered by `list_nonbusiness_days`"),
    ("GET", "/v2/holidaysQuota/{id}"): ("no", "covered by the entitlement tools"),
    ("GET", "/v3/holidaysCarry/{id}"): ("no", "covered by the entitlement tools"),
    ("GET", "/v3/overtimeCarry/{id}"): ("no", "covered by the overtime tools"),
    ("GET", "/targethours/{id}"): ("no", "covered by the target-hours tools"),
    ("GET", "/userreports/{id}"): ("no", "covered by `/userreports` (all users, one call)"),
    ("GET", "/v3/customers/countProjects"): ("no", "UI helper (project counts per customer); `list_projects` answers the same"),
    ("GET", "/v3/projects/reports"): ("no", "superseded by `/v4/projects/reports`"),
    ("GET", "/v2/subscription"): ("no", "billing data of the Clockodo account, not time tracking"),
    ("POST", "/register"): ("no", "creates a new Clockodo company; never something an assistant should do"),
    ("POST", "/v2/workTimes/changeRequests/{id}/decline"): ("no", "replaced upstream; the approve/decline flow is planned in batch 2"),
    ("GET", "/v2/nonbusinessGroups/{id}"): ("no", "covered by the planned list read (batch 2)"),
    ("GET", "/v3/usersNonbusinessGroups/{id}"): ("no", "covered by the planned list read (batch 2)"),
    ("GET", "/v3/overtimeReductions/{id}"): ("no", "covered by the planned list read (batch 2)"),
    # --- planned writes (batch 2, opt-in) ---
    ("PUT", "/v2/clock/{id}"): ("planned", "batch 2: `edit_my_clock` (USER_EDIT): fix the start time or text of the running clock"),
    ("GET", "/v2/favorites"): ("planned", "batch 2: `list_my_favorites` (USER_READ)"),
    ("POST", "/v2/favorites/{id}/start"): ("planned", "batch 2: `start_my_favorite` (USER_EDIT)"),
    ("GET", "/v2/workTimes/changeRequests"): ("planned", "batch 2: list change requests (team leader)"),
    ("POST", "/v2/workTimes/changeRequests"): ("planned", "batch 2: request a work-time change (USER_EDIT)"),
    ("DELETE", "/v2/workTimes/changeRequests/{id}"): ("planned", "batch 2: withdraw own change request (USER_EDIT)"),
    ("POST", "/v3/workTimes/changeRequests/{id}/approve"): ("planned", "batch 2: approve change request (team leader)"),
    ("GET", "/v2/usersNonbusinessDays"): ("planned", "batch 2: per-user non-business days, together with nonbusiness groups"),
    ("GET", "/v3/usersNonbusinessGroups"): ("planned", "batch 2: which holiday calendar applies to which user (pairs with `usersNonbusinessDays`)"),
    ("GET", "/v2/nonbusinessGroups"): ("planned", "batch 2: list holiday-calendar groups (pairs with `usersNonbusinessDays`)"),
    ("GET", "/v3/overtimeReductions"): ("planned", "batch 2: read overtime reductions (own / HR)"),
}

# Prefix rules for whole families (checked in order).
PREFIX = [
    ("/v2/accessGroups", "no", "access-rights administration: one wrong call locks users out; do it in the Clockodo UI"),
    ("/v2/individualUserAccess", "no", "access-rights administration (see access groups)"),
    ("/v2/users/{id}/access", "no", "access-rights administration (see access groups)"),
    ("/v4/rates", "no", "billing rates: pricing configuration, not time tracking; UI only"),
    ("/v2/nonbusinessGroups", "no", "company calendar configuration (writes); UI only"),
    ("/v2/nonbusinessDays", "no", "company calendar configuration (writes); UI only"),
    ("/v3/usersNonbusinessGroups", "no", "company calendar configuration (writes); UI only"),
    ("/v2/holidaysQuota", "no", "HR contract data (writes): changes vacation entitlements; UI only"),
    ("/v3/holidaysCarry", "no", "HR contract data (writes); UI only"),
    ("/v3/overtimeCarry", "no", "HR contract data (writes); UI only"),
    ("/v3/overtimeReductions", "no", "HR contract data (writes); UI only"),
    ("/targethours", "no", "HR contract data (writes): target hours drive overtime; UI only"),
    ("/v3/users", "no", "user administration (create/edit/delete users, licences); UI only"),
    ("/v3/teams", "no", "team administration (writes); UI only"),
    ("/v2/entrygroups", "no", "bulk edit/delete of every entry in a group: one call can rewrite months of data; single-entry tools cover the use case"),
    ("/v3/projects/{id}/setBilled", "planned", "batch 3 (ADMIN_EDIT, off by default): mark a project billed"),
    ("/v2/projects/{id}/createNextInterval", "planned", "batch 3 (ADMIN_EDIT): next interval of a recurring project"),
    ("/v3/customers", "planned", "batch 3 (ADMIN_EDIT, off by default): create/edit/archive master data"),
    ("/v4/projects", "planned", "batch 3 (ADMIN_EDIT, off by default): create/edit/complete projects"),
    ("/v4/services", "planned", "batch 3 (ADMIN_EDIT, off by default)"),
    ("/v3/subprojects", "planned", "batch 3 (ADMIN_EDIT, off by default)"),
    ("/v4/lumpSumServices", "planned", "batch 3 (ADMIN_EDIT, off by default)"),
    ("/v2/favorites", "planned", "batch 2: manage own favorites (USER_EDIT)"),
]

LABEL = {"yes": "yes", "new": "yes (new)", "planned": "no (planned)", "no": "no (skipped)"}


def decide(method, path):
    """Return (status, decision) for an operation; stop if none is recorded."""
    if (method, path) in EXACT:
        return EXACT[(method, path)]
    for prefix, status, decision in PREFIX:
        if path.startswith(prefix):
            return status, decision
    raise SystemExit(f"no decision for {method} {path}")


def main(spec_path):
    """Print docs/api-coverage.md for the spec at spec_path."""
    with open(spec_path, encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    rows = []
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            method = method.upper()
            status, decision = decide(method, path)
            resource = path.split("/")[2] if path.startswith("/v") else path.split("/")[1]
            if op.get("deprecated"):
                decision = "(deprecated upstream) " + decision
            rows.append((resource.lower(), path, method, status, decision))
    order = {"GET": 0, "POST": 1, "PUT": 2, "DELETE": 3}
    rows.sort(key=lambda r: (r[0], r[1], order.get(r[2], 9)))
    counts = {k: sum(1 for r in rows if r[3] == k) for k in LABEL}
    out = []
    out.append("# Clockodo API coverage\n")
    out.append(
        f"Compared against the official OpenAPI document ({SPEC_VERSION_NOTE}, "
        f"`info.version` {spec['info']['version']}), {len(rows)} operations. "
        "Generated by `scripts/gen_api_coverage.py` from the decisions kept in "
        "that script; regenerate when Clockodo publishes a new version.\n"
    )
    out.append(
        f"**Summary:** {counts['yes']} implemented before, {counts['new']} added in "
        f"batch 1 (read-only), {counts['planned']} planned, {counts['no']} skipped.\n"
    )
    out.append("## Rules\n")
    out.append(
        "- **Reads** that answer a question an employee, team leader or HR person "
        "would ask an assistant are exposed, gated by the existing roles. Employees "
        "only ever see their own data: the server fills in their own user id.\n"
        "- **Writes** are opt-in: own time data under `user_edit` (on for the "
        "employee role), team workflows under `team_leader`, master data under "
        "`admin_edit` (off unless set explicitly).\n"
        "- **Skipped:** account, access-rights, billing-rate, calendar and HR "
        "contract configuration. These change what other people may see or are "
        "owed; a mistaken tool call is costly and the Clockodo UI has the "
        "necessary confirmation steps. Single-object `GET /{id}` reads are skipped "
        "where a list tool already returns the object. Bulk entry-group writes are "
        "skipped because one call can rewrite months of entries.\n"
        "- **Money fields:** subproject budgets/revenue and lump-sum prices are "
        "only returned with `admin_read`. Known gaps, tracked for a follow-up: "
        "revenue figures inside `get_team_time_summary` groups for team leaders, "
        "and project budgets in `list_projects` / `clockodo://projects` for every "
        "role (both predate or sit outside the stripping rule).\n"
    )
    out.append("## Endpoints\n")
    out.append("| Resource | Method | Endpoint | Implemented | Decision |")
    out.append("|---|---|---|---|---|")
    for resource, path, method, status, decision in rows:
        out.append(f"| {resource} | {method} | `{path}` | {LABEL[status]} | {decision} |")
    out.append("")
    out.append("## Not in the official document\n")
    out.append(
        "- `GET /v2/aggregates/users/me` and `POST /v2/workTimes/changeRequests/{id}/approve`"
        " appear in the older copy in `specification/openapi.yaml` but no longer in the "
        "official document (the approve call moved to `/v3/...`). The server uses "
        "neither.\n"
    )
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
