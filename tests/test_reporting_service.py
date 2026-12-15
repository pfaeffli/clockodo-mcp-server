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


@pytest.mark.parametrize("year", [1999, 2038])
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


def test_year_boundaries_accepted():
    client = MagicMock()
    svc = ReportingService(client)
    svc.nonbusiness_days(2000)
    svc.nonbusiness_days(2037)


def test_search_term_max_length():
    service, client = _user_service()
    with pytest.raises(UserInputError):
        service.search_my_entry_texts("x" * 1001)
    service.search_my_entry_texts("x" * 1000)
    client.search_entry_texts.assert_called_once()


def test_own_work_times_and_entitlement_send_callers_id():
    service, client = _user_service(me=42)
    client.list_holidays_quota.return_value = {"data": []}
    client.list_holidays_carry.return_value = {"data": []}
    service.get_my_work_times("2026-01-01", "2026-01-02")
    assert client.list_work_times.call_args.args[2] == 42
    service.get_my_vacation_entitlement(2026)
    assert client.list_holidays_quota.call_args.args[0] == 42
    assert client.list_holidays_carry.call_args.args[0] == 42


def test_user_service_builds_reporting_service_once():
    service, _ = _user_service()
    first = service._reports  # pylint: disable=protected-access
    assert service._reports is first  # pylint: disable=protected-access


# ----- team leader scope -----

TEAMS = {
    "teams": [
        {"id": 1, "name": "A", "leader": 42, "user_ids": [10, 11]},
        {"id": 2, "name": "B", "leader": 99, "user_ids": [20]},
        {"id": 3, "name": "C", "leader": 42, "user_ids": [30]},
    ]
}


def _leader():
    client = MagicMock()
    client.list_teams.return_value = TEAMS
    client.get_entry_groups.return_value = {"groups": [{"x": 1}]}
    return ReportingService(client), client


def test_team_summary_queries_each_led_team():
    svc, client = _leader()
    out = svc.team_time_summary(42, *RANGE, ["users_id"])
    assert out == {
        "teams": [
            {"teams_id": 1, "name": "A", "groups": [{"x": 1}]},
            {"teams_id": 3, "name": "C", "groups": [{"x": 1}]},
        ]
    }
    assert [c.kwargs["team_id"] for c in client.get_entry_groups.call_args_list] == [
        1,
        3,
    ]


def test_team_summary_user_must_be_member_of_led_team():
    svc, client = _leader()
    with pytest.raises(UserInputError, match="not a member of a team you lead"):
        svc.team_time_summary(42, *RANGE, ["day"], user_id=20)
    client.get_entry_groups.assert_not_called()
    svc.team_time_summary(42, *RANGE, ["day"], user_id=30)
    assert client.get_entry_groups.call_args.args[3] == 30


def test_team_summary_without_led_team():
    svc, _ = _leader()
    with pytest.raises(UserInputError, match="do not lead"):
        svc.team_time_summary(7, *RANGE, ["day"])


def test_team_summary_refuses_texts_id_unless_company_wide():
    svc, client = _leader()
    with pytest.raises(UserInputError):
        svc.team_time_summary(42, *RANGE, ["texts_id"])
    client.list_teams.assert_not_called()
    admin = ReportingService(client, company_wide=True)
    admin.team_time_summary(None, *RANGE, ["texts_id"])
    client.get_entry_groups.assert_called_once()


def test_company_wide_summary_skips_team_lookup():
    client = MagicMock()
    svc = ReportingService(client, company_wide=True)
    svc.team_time_summary(None, *RANGE, ["users_id"], user_id=5)
    client.list_teams.assert_not_called()
    assert client.get_entry_groups.call_args.args[3] == 5


# ----- financial fields -----


def test_master_data_strips_financial_fields():
    client = MagicMock()
    client.list_subprojects.return_value = {
        "subprojects": [
            {"id": 1, "name": "s", "budget": 5, "billed_money": 1, "revenue_factor": 2}
        ]
    }
    client.list_lump_sum_services.return_value = {
        "lump_sum_services": [{"id": 1, "name": "l", "price": 9}]
    }
    svc = ReportingService(client)
    assert svc.subprojects()["subprojects"] == [{"id": 1, "name": "s"}]
    assert svc.lump_sum_services()["lump_sum_services"] == [{"id": 1, "name": "l"}]


def test_master_data_keeps_financial_fields_company_wide():
    client = MagicMock()
    client.list_subprojects.return_value = {"subprojects": [{"id": 1, "budget": 5}]}
    client.list_lump_sum_services.return_value = {
        "lump_sum_services": [{"id": 1, "price": 9}]
    }
    svc = ReportingService(client, company_wide=True)
    assert svc.subprojects()["subprojects"][0]["budget"] == 5
    assert svc.lump_sum_services()["lump_sum_services"][0]["price"] == 9
