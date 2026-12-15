"""ReportingService validation and UserService own-data enforcement."""

from unittest.mock import MagicMock

import pytest

from clockodo_mcp.exceptions import UserInputError
from clockodo_mcp.services.reporting_service import ReportingService
from clockodo_mcp.services.user_service import UserService

RANGE = ("2026-11-01T00:00:00", "2026-11-30T00:00:00")


def _user_service(me=42):
    client = MagicMock()
    client.get_me.return_value = {"data": {"id": me}}
    return UserService(client), client


# ----- validation -----


@pytest.mark.parametrize(
    "group_by",
    [[], ["nope"], ["users_id"], ["day", "day"], ["day", "month", "year", "week"]],
)
def test_own_summary_rejects_bad_group_by(group_by):
    service, client = _user_service()
    with pytest.raises(UserInputError):
        service.get_my_time_summary(*RANGE, group_by)
    client.get_entry_groups.assert_not_called()


def test_team_summary_allows_users_id():
    client = MagicMock()
    ReportingService(client).time_summary(*RANGE, ["users_id"], 3, allow_users_id=True)
    client.get_entry_groups.assert_called_once()
    assert client.get_entry_groups.call_args.args[2:] == (["users_id"], 3)


def test_summary_rejects_long_range():
    with pytest.raises(UserInputError):
        ReportingService(MagicMock()).time_summary(
            "2024-01-01T00:00:00", "2026-01-01T00:00:00", ["day"]
        )


@pytest.mark.parametrize("limit", [0, 101, -1])
def test_search_limit_bounds(limit):
    service, _ = _user_service()
    with pytest.raises(UserInputError):
        service.search_my_entry_texts("x", limit)


def test_search_rejects_empty_term():
    service, _ = _user_service()
    with pytest.raises(UserInputError):
        service.search_my_entry_texts("  ")


@pytest.mark.parametrize(
    "since,until",
    [
        ("2026-1-1", "2026-01-02"),
        ("2026-02-30", "2026-03-01"),
        ("2026-01-02", "2026-01-01"),
        ("2025-01-01", "2026-01-03"),
        ("20260101", "20260102"),
    ],
)
def test_work_times_date_validation(since, until):
    service, client = _user_service()
    with pytest.raises(UserInputError):
        service.get_my_work_times(since, until)
    client.list_work_times.assert_not_called()


def test_work_times_accepts_366_days():
    service, client = _user_service()
    service.get_my_work_times("2025-01-01", "2026-01-02")
    client.list_work_times.assert_called_once_with("2025-01-01", "2026-01-02", 42)


@pytest.mark.parametrize("year", [1999, 2101])
def test_year_bounds(year):
    service, client = _user_service()
    for call in (service.get_my_vacation_entitlement, service.get_my_overtime_carry):
        with pytest.raises(UserInputError):
            call(year)
    with pytest.raises(UserInputError):
        ReportingService(client).nonbusiness_days(year)


# ----- own-id enforcement -----


def test_own_tools_send_callers_id():
    service, client = _user_service(me=42)
    service.get_my_time_summary(*RANGE, ["customers_id"])
    assert client.get_entry_groups.call_args.args[3] == 42
    service.search_my_entry_texts("abc", 5)
    assert client.search_entry_texts.call_args.kwargs == {"items": 5, "user_id": 42}
    service.get_my_target_hours()
    client.list_target_hours.assert_called_once_with(42)
    service.get_my_work_times("2026-01-01", "2026-01-31")
    assert client.list_work_times.call_args.args[2] == 42
    service.get_my_overtime_carry(2026)
    client.list_overtime_carry.assert_called_once_with(42, 2026)


def test_time_summary_sends_utc_and_grouping():
    service, client = _user_service()
    service.get_my_time_summary(*RANGE, ["day"])
    since, until, grouping, uid = client.get_entry_groups.call_args.args
    assert since.endswith("Z") and until.endswith("Z")
    assert (grouping, uid) == (["day"], 42)


# ----- combination -----


def test_vacation_entitlement_combines_quota_and_carry():
    service, client = _user_service(me=7)
    client.list_holidays_quota.return_value = {"data": [{"days": 25}]}
    client.list_holidays_carry.return_value = {"data": [{"days": 3}]}
    out = service.get_my_vacation_entitlement(2026)
    assert out == {"year": 2026, "quota": [{"days": 25}], "carry": [{"days": 3}]}
    client.list_holidays_quota.assert_called_once_with(7, 2026)
    client.list_holidays_carry.assert_called_once_with(7, 2026)


def test_user_variants_use_given_id():
    client = MagicMock()
    svc = ReportingService(client)
    svc.vacation_entitlement(9, 2026)
    svc.overtime_carry(9, 2026)
    svc.target_hours(9)
    svc.work_times(9, "2026-01-01", "2026-01-02")
    client.list_holidays_quota.assert_called_once_with(9, 2026)
    client.list_overtime_carry.assert_called_once_with(9, 2026)
    client.list_target_hours.assert_called_once_with(9)
    client.list_work_times.assert_called_once_with("2026-01-01", "2026-01-02", 9)


def test_master_data_delegation():
    client = MagicMock()
    svc = ReportingService(client)
    svc.nonbusiness_days(2026)
    svc.teams()
    svc.lump_sum_services()
    svc.subprojects(4)
    svc.project_reports(4)
    client.list_nonbusiness_days.assert_called_once_with(2026)
    client.list_teams.assert_called_once_with()
    client.list_lump_sum_services.assert_called_once_with()
    client.list_subprojects.assert_called_once_with(4)
    client.list_project_reports.assert_called_once_with(4)
