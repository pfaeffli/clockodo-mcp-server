"""
Black-box behaviour tests: the server is driven only through MCP over stdio,
with a fake Clockodo HTTP API behind it. No server internals are imported, so
the same tests can run against a container or another implementation
(BLACKBOX_SERVER_CMD, see README.md).
"""

from __future__ import annotations

import json

import pytest
from conftest import API_KEY, dead_port_url, expect_cause
from fake_clockodo import ME_ID, OTHER_ID
from mcp_client import McpError, data_of

EMPLOYEE_TOOLS = {
    "health",
    "list_customers",
    "list_projects",
    "list_services",
    "get_my_clock",
    "get_my_time_entries",
    "get_my_absences",
    "start_my_clock",
    "stop_my_clock",
    "add_my_vacation",
    "add_my_sick_day",
    "edit_my_vacation",
    "add_my_time_entry",
    "edit_my_time_entry",
    "delete_my_time_entry",
    "delete_my_vacation",
}
TEAM_LEADER_EXTRA = {
    "list_users",
    "list_pending_vacation_requests",
    "approve_vacation_request",
    "reject_vacation_request",
    "adjust_vacation_dates",
    "create_team_member_vacation",
    "edit_team_member_entry",
    "delete_team_member_entry",
}
HR_TOOLS = {
    "health",
    "list_users",
    "check_overtime_compliance",
    "check_vacation_compliance",
    "get_hr_summary",
}
ADMIN_TOOLS = (
    EMPLOYEE_TOOLS
    | TEAM_LEADER_EXTRA
    | {
        "check_overtime_compliance",
        "check_vacation_compliance",
        "get_hr_summary",
        "get_raw_user_reports",
    }
)

ROLE_TOOLS = {
    None: EMPLOYEE_TOOLS,
    "employee": EMPLOYEE_TOOLS,
    "team_leader": EMPLOYEE_TOOLS | TEAM_LEADER_EXTRA,
    "hr_analytics": HR_TOOLS,
    "admin": ADMIN_TOOLS,
}


# ---- tool lists per role ---------------------------------------------------


@pytest.mark.parametrize("role", list(ROLE_TOOLS), ids=lambda r: r or "no-role")
def test_tools_list_matches_role(start, role):
    assert start(role=role).tool_names() == ROLE_TOOLS[role]


def test_tools_have_schemas_and_annotations(start):
    tools = start().list_tools()
    assert all(t["inputSchema"]["type"] == "object" for t in tools)
    assert next(t for t in tools if t["name"] == "get_my_clock")["annotations"][
        "readOnlyHint"
    ]


def test_invalid_role_fails_at_startup(start):
    with pytest.raises((EOFError, McpError, BrokenPipeError)):
        start(role="superuser", shared=False)
    client = start.last_started  # the process that refused to start
    assert client.wait_exit(timeout=10) not in (None, 0)


def test_initialize_reports_server_info(start):
    client = start()
    assert client.server_info["serverInfo"]["name"] == "clockodo"
    assert client.request("ping") == {}
    assert client.list_prompts()  # employee has prompts


# ---- health and read tools ---------------------------------------------------


def test_health(start, fake):
    result = start(role="team_leader").call("health")
    assert not result.get("isError")
    assert data_of(result) == {
        "status": "ok",
        "enabled_features": ["Role: team_leader"],
    }
    assert not fake.requests  # health never calls the API


def test_get_my_clock_idle_and_running(start, fake):
    client = start()
    assert data_of(client.call("get_my_clock"))["running"] is None
    fake.clock = {"id": 9, "customers_id": 1, "services_id": 2}
    assert data_of(client.call("get_my_clock"))["running"]["id"] == 9
    assert fake.calls("GET", "v2/clock")


def test_requests_carry_credentials_and_application_header(start, fake):
    start().call("get_my_clock")
    headers = fake.calls("GET", "v2/clock")[0].headers
    assert headers["x-clockodoapiuser"] == "blackbox@example.com"
    assert headers["x-clockodoapikey"] == API_KEY
    assert "x-clockodo-external-application" in headers


def test_list_master_data(start):
    client = start()
    assert data_of(client.call("list_customers"))["customers"][0]["name"] == "ACME"
    assert data_of(client.call("list_services"))["services"][0]["name"] == "Consulting"
    assert data_of(client.call("list_projects"))["projects"][0]["name"] == "Apollo"


def test_list_users_for_team_leader(start):
    users = data_of(start(role="team_leader").call("list_users"))["users"]
    assert {u["id"] for u in users} == {ME_ID, OTHER_ID}


# ---- clock ---------------------------------------------------------------------


def test_start_clock_sends_expected_body(start, fake):
    client = start()
    result = client.call(
        "start_my_clock", customers_id=1, services_id=2, projects_id=3, text="work"
    )
    assert not result.get("isError")
    body = fake.calls("POST", "v2/clock")[0].body
    assert body == {
        "customers_id": 1,
        "services_id": 2,
        "billable": 1,
        "projects_id": 3,
        "text": "work",
    }


def test_stop_clock_deletes_running_entry(start, fake):
    fake.clock = {"id": 555}
    result = start().call("stop_my_clock")
    assert not result.get("isError")
    assert fake.calls("DELETE", "v2/clock/555")
    assert fake.clock is None


def test_stop_clock_without_running_clock_is_an_error(start, fake):
    result = start().call("stop_my_clock")
    assert result["isError"]
    assert not fake.calls("DELETE")
    expect_cause(result, "No clock is currently running")


# ---- time entries ----------------------------------------------------------------


def test_add_entry_converts_naive_time_to_utc(start, fake):
    result = start().call(
        "add_my_time_entry",
        customers_id=1,
        services_id=2,
        time_since="2030-01-15T09:00:00",  # Zurich winter time = UTC+1
        time_until="2030-01-15T17:30:00",
    )
    assert not result.get("isError")
    body = fake.calls("POST", "v2/entries")[0].body
    assert body["time_since"] == "2030-01-15T08:00:00Z"
    assert body["time_until"] == "2030-01-15T16:30:00Z"
    assert body["users_id"] == ME_ID


def test_naive_time_uses_summer_offset_and_configured_zone(start, fake):
    client = start(CLOCKODO_TIMEZONE="America/New_York")
    client.call(
        "add_my_time_entry",
        customers_id=1,
        services_id=2,
        time_since="2030-07-01T09:00:00",
        time_until="2030-07-01T10:00:00",
    )
    body = fake.calls("POST", "v2/entries")[0].body
    assert body["time_since"] == "2030-07-01T13:00:00Z"  # EDT = UTC-4


def test_time_with_offset_is_converted_to_utc(start, fake):
    start().call(
        "add_my_time_entry",
        customers_id=1,
        services_id=2,
        time_since="2030-01-15T09:00:00+02:00",
        time_until="2030-01-15T10:00:00Z",
    )
    body = fake.calls("POST", "v2/entries")[0].body
    assert (body["time_since"], body["time_until"]) == (
        "2030-01-15T07:00:00Z",
        "2030-01-15T10:00:00Z",
    )


def test_date_only_time_is_refused_without_api_call(start, fake):
    result = start().call(
        "add_my_time_entry",
        customers_id=1,
        services_id=2,
        time_since="2030-01-15",
        time_until="2030-01-16",
    )
    assert result["isError"]
    assert not fake.calls("POST")
    expect_cause(result, "time is required")


def test_get_entries_filters_by_own_user_and_converts_range(start, fake):
    fake.add_entry(1, ME_ID, text="mine")
    fake.add_entry(2, OTHER_ID, text="theirs")
    result = start().call(
        "get_my_time_entries",
        time_since="2030-01-01T00:00:00",
        time_until="2030-01-02T00:00:00",
    )
    assert [e["text"] for e in data_of(result)["entries"]] == ["mine"]
    query = fake.calls("GET", "v2/entries")[0].query
    assert query["time_since"] == ["2029-12-31T23:00:00Z"]
    assert query["filter[users_id]"] == [str(ME_ID)]


def test_get_entries_refuses_range_over_a_year(start, fake):
    result = start().call(
        "get_my_time_entries",
        time_since="2028-01-01T00:00:00",
        time_until="2030-01-01T00:00:00",
    )
    assert result["isError"]
    assert not fake.calls("GET", "v2/entries")
    expect_cause(result, "too long")


def test_edit_own_entry_sends_only_changed_fields(start, fake):
    fake.add_entry(10, ME_ID, text="old", billable=1)
    result = start().call("edit_my_time_entry", entry_id=10, text="new")
    assert not result.get("isError")
    assert fake.calls("PUT", "v2/entries/10")[0].body == {"text": "new"}
    assert fake.entries[10]["text"] == "new"


def test_edit_other_users_entry_is_refused(start, fake):
    fake.add_entry(11, OTHER_ID, text="theirs")
    result = start().call("edit_my_time_entry", entry_id=11, text="hacked")
    assert result["isError"]
    assert not fake.calls("PUT")
    assert fake.entries[11]["text"] == "theirs"
    expect_cause(result, "not your entry")


def test_edit_entry_without_changes_is_an_error(start, fake):
    fake.add_entry(12, ME_ID)
    result = start().call("edit_my_time_entry", entry_id=12)
    assert result["isError"]
    assert not fake.calls("PUT")


def test_delete_own_entry_and_refuse_other(start, fake):
    fake.add_entry(20, ME_ID)
    fake.add_entry(21, OTHER_ID)
    client = start()
    assert not client.call("delete_my_time_entry", entry_id=20).get("isError")
    assert 20 not in fake.entries
    refused = client.call("delete_my_time_entry", entry_id=21)
    assert refused["isError"]
    assert 21 in fake.entries


# ---- absences ----------------------------------------------------------------------


def test_vacation_create_list_delete(start, fake):
    client = start()
    created = client.call(
        "add_my_vacation", date_since="2030-07-01", date_until="2030-07-05"
    )
    assert not created.get("isError")
    body = fake.calls("POST", "v4/absences")[0].body
    assert body == {
        "date_since": "2030-07-01",
        "date_until": "2030-07-05",
        "type": 1,
        "users_id": ME_ID,
    }
    absence_id = next(iter(fake.absences))

    listed = data_of(client.call("get_my_absences", year=2030))
    assert [a["id"] for a in listed["absences"]] == [absence_id]
    query = fake.calls("GET", "v4/absences")[0].query
    assert query["filter[year]"] == ["2030"]
    assert query["filter[users_id]"] == [str(ME_ID)]

    deleted = client.call("delete_my_vacation", absence_id=absence_id)
    assert not deleted.get("isError")
    assert absence_id not in fake.absences


def test_delete_vacation_withdraws_approval_first(start, fake):
    fake.add_absence(30, ME_ID, status=1)
    start().call("delete_my_vacation", absence_id=30)
    methods = [r.method for r in fake.requests if r.path == "v4/absences/30"]
    assert methods == ["GET", "PUT", "DELETE"]
    assert fake.calls("PUT", "v4/absences/30")[0].body == {"status": 3}


def test_half_day_vacation_must_be_a_single_day(start, fake):
    result = start().call(
        "add_my_vacation",
        date_since="2030-07-01",
        date_until="2030-07-02",
        half_day=True,
    )
    assert result["isError"]
    assert not fake.calls("POST")
    expect_cause(result, "single day")


def test_sick_day_child_uses_type_5_with_sick_note(start, fake):
    start().call(
        "add_my_sick_day",
        date_since="2030-03-01",
        date_until="2030-03-01",
        child=True,
        sick_note=True,
    )
    body = fake.calls("POST", "v4/absences")[0].body
    assert body["type"] == 5 and body["sick_note"] is True


def test_cannot_delete_other_users_vacation(start, fake):
    fake.add_absence(31, OTHER_ID, status=0)
    result = start().call("delete_my_vacation", absence_id=31)
    assert result["isError"]
    assert 31 in fake.absences
    expect_cause(result, "not your absence")


# ---- team leader ---------------------------------------------------------------------


def test_team_leader_approves_pending_request(start, fake):
    fake.add_absence(40, OTHER_ID, status=0)
    client = start(role="team_leader")
    pending = data_of(client.call("list_pending_vacation_requests", year=2030))
    assert [a["id"] for a in pending] == [40]
    result = client.call("approve_vacation_request", absence_id=40)
    assert not result.get("isError")
    assert fake.calls("PUT", "v4/absences/40")[0].body == {"status": 1}
    assert fake.absences[40]["status"] == 1


def test_team_leader_cannot_approve_own_absence(start, fake):
    fake.add_absence(41, ME_ID, status=0)
    result = start(role="team_leader").call("approve_vacation_request", absence_id=41)
    assert result["isError"]
    assert fake.absences[41]["status"] == 0
    expect_cause(result, "your own absence")


def test_team_leader_edits_team_member_entry(start, fake):
    fake.add_entry(50, OTHER_ID, text="old")
    result = start(role="team_leader").call(
        "edit_team_member_entry", entry_id=50, text="fixed"
    )
    assert not result.get("isError")
    assert fake.calls("PUT", "v2/entries/50")[0].body == {"text": "fixed"}


def test_employee_cannot_call_team_leader_tools(start, fake):
    fake.add_absence(60, OTHER_ID, status=0)
    client = start(role="employee")
    try:
        result = client.call("approve_vacation_request", absence_id=60)
    except McpError:
        result = {"isError": True}  # a protocol error is a refusal too
    assert result["isError"]
    assert not fake.calls("PUT")
    assert fake.absences[60]["status"] == 0


def test_hr_analytics_has_no_own_time_tracking(start):
    assert "start_my_clock" not in start(role="hr_analytics").tool_names()


# ---- errors carry their cause ----------------------------------------------------------


def test_api_401_message_reaches_the_tool_result(start, fake):
    fake.override("GET", "v2/clock", 401, {"error": {"message": "Invalid API key"}})
    result = start().call("get_my_clock")
    assert result["isError"]
    expect_cause(result, "401", "Invalid API key")


def test_api_422_message_reaches_the_tool_result(start, fake):
    fake.override(
        "POST", "v2/clock", 422, {"error": {"message": "customers_id is unknown"}}
    )
    result = start().call("start_my_clock", customers_id=999, services_id=2)
    assert result["isError"]
    expect_cause(result, "customers_id is unknown")


def test_unreachable_api_is_reported(start, fake):
    client = start(CLOCKODO_BASE_URL=dead_port_url())
    # POST: not retried, so this does not wait for the retry back-off
    result = client.call("start_my_clock", customers_id=1, services_id=2)
    assert result["isError"]
    expect_cause(result, "unreachable")


def test_server_survives_tool_errors(start, fake):
    fake.override("GET", "v2/clock", 500, {"error": {"message": "boom"}})
    client = start()
    assert client.call("get_my_clock")["isError"]
    assert not client.call("health").get("isError")


# ---- resources, prompts, secrets --------------------------------------------------------


def test_resources_listed_and_read(start, fake):
    client = start()
    uris = {str(r["uri"]) for r in client.list_resources()}
    assert {"clockodo://current-entry", "clockodo://customers"} <= uris
    content = client.read_resource("clockodo://customers")["contents"][0]
    payload = json.loads(content["text"])
    assert payload["count"] == 1 and payload["names"] == ["ACME"]


def test_current_entry_resource_when_idle(start):
    content = start().read_resource("clockodo://current-entry")["contents"][0]
    assert json.loads(content["text"]) == {"running": False}


def test_hr_analytics_has_no_own_data_resources(start):
    uris = {str(r["uri"]) for r in start(role="hr_analytics").list_resources()}
    assert "clockodo://current-entry" not in uris


def test_prompts_listed_for_employee(start):
    names = {p["name"] for p in start().list_prompts()}
    assert {"start_tracking", "stop_tracking", "request_vacation"} <= names


def test_credentials_never_appear_in_tool_output(start, fake):
    client = start()
    fake.override("GET", "v4/absences", 401, {"error": {"message": "denied"}})
    outputs = [
        json.dumps(client.call("health")),
        json.dumps(client.call("get_my_clock")),
        json.dumps(client.call("get_my_absences", year=2030)),
        json.dumps(client.list_tools()),
        json.dumps(client.read_resource("clockodo://customers")),
    ]
    for output in outputs:
        assert API_KEY not in output


def test_credentials_never_appear_in_stderr(start):
    client = start()
    client.call("get_my_clock")
    assert API_KEY not in client.stderr_text()
