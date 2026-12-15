"""Client methods for the read-only reporting endpoints (path and params)."""

import httpx
import pytest
import respx

from clockodo_mcp.client import DEFAULT_BASE_URL, ClockodoClient

BASE = DEFAULT_BASE_URL


@pytest.fixture(name="client")
def _client():
    return ClockodoClient(api_user="u", api_key="k")


def _mock(path, payload=None):
    return respx.get(f"{BASE}{path}").mock(
        return_value=httpx.Response(200, json=payload or {"data": []})
    )


@respx.mock
def test_get_entry_groups(client):
    route = _mock("v2/entrygroups", {"groups": [{"a": 1}]})
    out = client.get_entry_groups(
        "2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z", ["projects_id", "day"], 7
    )
    assert out["groups"] == [{"a": 1}]
    request = route.calls[0].request
    assert request.method == "GET"
    assert request.url.params.get_list("grouping[]") == ["projects_id", "day"]
    assert request.url.params["time_since"] == "2026-11-01T00:00:00Z"
    assert request.url.params["time_until"] == "2026-12-01T00:00:00Z"
    assert request.url.params["filter[users_id]"] == "7"


@respx.mock
def test_get_entry_groups_without_user(client):
    route = _mock("v2/entrygroups", {"groups": []})
    client.get_entry_groups("a", "b", ["day"])
    assert "filter[users_id]" not in route.calls[0].request.url.params


@respx.mock
def test_search_entry_texts(client):
    route = _mock("v3/entriesTexts")
    client.search_entry_texts("abc", items=5, user_id=3)
    params = route.calls[0].request.url.params
    assert dict(params) == {
        "term": "abc",
        "mode": "reports",
        "items": "5",
        "filter[users_id]": "3",
    }


@respx.mock
def test_search_entry_texts_without_user(client):
    route = _mock("v3/entriesTexts")
    client.search_entry_texts("abc")
    assert "filter[users_id]" not in route.calls[0].request.url.params


@respx.mock
def test_list_nonbusiness_days(client):
    route = _mock("v2/nonbusinessDays")
    client.list_nonbusiness_days(2026)
    assert dict(route.calls[0].request.url.params) == {"year": "2026"}


@respx.mock
def test_list_target_hours(client):
    route = _mock("targethours", {"targethours": []})
    client.list_target_hours(4)
    assert dict(route.calls[0].request.url.params) == {"users_id": "4"}


@respx.mock
def test_list_target_hours_all_users(client):
    route = _mock("targethours", {"targethours": []})
    client.list_target_hours()
    assert not route.calls[0].request.url.params


@respx.mock
def test_list_work_times_pages(client):
    route = respx.get(f"{BASE}v2/workTimes").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "work_time_days": [{"d": 1}],
                    "paging": {"current_page": 1, "count_pages": 2},
                },
            ),
            httpx.Response(
                200,
                json={
                    "work_time_days": [{"d": 2}],
                    "paging": {"current_page": 2, "count_pages": 2},
                },
            ),
        ]
    )
    out = client.list_work_times("2026-01-01", "2026-01-31", 9)
    assert out["work_time_days"] == [{"d": 1}, {"d": 2}]
    params = route.calls[0].request.url.params
    assert dict(params) == {
        "date_since": "2026-01-01",
        "date_until": "2026-01-31",
        "users_id": "9",
    }


@respx.mock
def test_list_holidays_quota(client):
    route = _mock("v2/holidaysQuota")
    client.list_holidays_quota(5, 2026)
    assert dict(route.calls[0].request.url.params) == {
        "users_id": "5",
        "year": "2026",
    }


@respx.mock
def test_list_holidays_quota_without_year(client):
    route = _mock("v2/holidaysQuota")
    client.list_holidays_quota(5)
    assert dict(route.calls[0].request.url.params) == {"users_id": "5"}


@respx.mock
def test_list_holidays_carry(client):
    route = _mock("v3/holidaysCarry")
    client.list_holidays_carry(5, 2026)
    assert dict(route.calls[0].request.url.params) == {
        "users_id": "5",
        "year": "2026",
    }


@respx.mock
def test_list_overtime_carry(client):
    route = _mock("v3/overtimeCarry")
    client.list_overtime_carry(5, 2026)
    assert dict(route.calls[0].request.url.params) == {
        "users_id": "5",
        "year": "2026",
    }


@respx.mock
def test_list_teams_normalizes_data(client):
    _mock("v3/teams", {"data": [{"id": 1}], "paging": {"count_pages": 1}})
    assert client.list_teams()["teams"] == [{"id": 1}]


@respx.mock
def test_list_lump_sum_services(client):
    _mock("v4/lumpSumServices", {"data": [{"id": 2}]})
    assert client.list_lump_sum_services()["lump_sum_services"] == [{"id": 2}]


@respx.mock
def test_list_subprojects_filters_by_project(client):
    route = _mock("v3/subprojects", {"data": [{"id": 3}]})
    out = client.list_subprojects(8)
    assert out["subprojects"] == [{"id": 3}]
    assert dict(route.calls[0].request.url.params) == {"filter[projects_id]": "8"}


@respx.mock
def test_list_subprojects_all(client):
    route = _mock("v3/subprojects")
    client.list_subprojects()
    assert not route.calls[0].request.url.params


@respx.mock
def test_list_project_reports_filters_rows_locally(client):
    route = _mock(
        "v4/projects/reports",
        {"data": [{"projects_id": 1}, {"projects_id": 2}, {"projects_id": 2}]},
    )
    assert len(client.list_project_reports()["reports"]) == 3
    out = client.list_project_reports(2)
    assert out["reports"] == [{"projects_id": 2}, {"projects_id": 2}]
    assert not route.calls[1].request.url.params


@respx.mock
def test_get_entry_groups_team_filter(client):
    route = _mock("v2/entrygroups", {"groups": []})
    client.get_entry_groups("a", "b", ["day"], team_id=4)
    assert route.calls[0].request.url.params["filter[teams_id]"] == "4"
