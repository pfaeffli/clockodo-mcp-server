"""Tool wrappers delegate to the services (client patched, no HTTP)."""

from unittest.mock import MagicMock

import pytest

from clockodo_mcp.tools import reporting_tools, user_tools


@pytest.fixture(name="client")
def _client(monkeypatch):
    client = MagicMock()
    client.get_me.return_value = {"data": {"id": 5}}
    client.list_holidays_quota.return_value = {"data": []}
    client.list_holidays_carry.return_value = {"data": []}
    for module in (reporting_tools, user_tools):
        monkeypatch.setattr(module.ClockodoClient, "from_env", lambda: client)
    return client


def test_user_tools(client):
    user_tools.get_my_time_summary(
        "2026-11-01T00:00:00", "2026-11-02T00:00:00", ["day"]
    )
    user_tools.search_my_entry_texts("a")
    user_tools.get_my_target_hours()
    user_tools.get_my_work_times("2026-01-01", "2026-01-02")
    user_tools.get_my_vacation_entitlement(2026)
    user_tools.get_my_overtime_carry(2026)
    assert client.get_entry_groups.call_args.args[3] == 5
    client.search_entry_texts.assert_called_once_with("a", items=20, user_id=5)
    client.list_target_hours.assert_called_once_with(5)
    client.list_overtime_carry.assert_called_once_with(5, 2026)


def test_reporting_tools(client):
    reporting_tools.get_team_time_summary(
        "2026-11-01T00:00:00", "2026-11-02T00:00:00", ["users_id"], company_wide=True
    )
    reporting_tools.list_project_reports(1)
    reporting_tools.get_user_target_hours(2)
    reporting_tools.get_user_work_times(2, "2026-01-01", "2026-01-02")
    reporting_tools.get_user_vacation_entitlement(2, 2026)
    reporting_tools.get_user_overtime_carry(2, 2026)
    reporting_tools.list_nonbusiness_days(2026)
    reporting_tools.list_lump_sum_services()
    reporting_tools.list_subprojects()
    reporting_tools.list_teams()
    client.list_project_reports.assert_called_once_with(1)
    client.list_target_hours.assert_called_once_with(2)
    client.list_teams.assert_called_once_with()


def test_summary_tools_default_group_by_when_omitted(monkeypatch):
    """Omitting group_by uses customers_id (own) / users_id (team)."""
    import asyncio  # pylint: disable=import-outside-toplevel

    from clockodo_mcp.config import (  # pylint: disable=import-outside-toplevel
        ServerConfig,
    )
    from clockodo_mcp.server import (  # pylint: disable=import-outside-toplevel
        build_server,
    )

    calls = []
    monkeypatch.setattr(
        "clockodo_mcp.tools.user_tools.get_my_time_summary",
        lambda since, until, group_by: calls.append(group_by) or {},
    )
    monkeypatch.setattr(
        "clockodo_mcp.tools.reporting_tools.get_team_time_summary",
        lambda since, until, group_by, user_id, company_wide: calls.append(group_by)
        or {},
    )
    srv = build_server(ServerConfig(user_read=True, team_leader=True))
    args = {"time_since": "2026-01-01T00:00:00", "time_until": "2026-01-31T00:00:00"}
    asyncio.run(srv.call_tool("get_my_time_summary", args))
    asyncio.run(srv.call_tool("get_team_time_summary", args))

    assert calls == [["customers_id"], ["users_id"]]


def test_team_summary_tool_resolves_caller(client):
    client.list_teams.return_value = {
        "teams": [{"id": 3, "name": "T", "leader": 5, "user_ids": [8]}]
    }
    client.get_entry_groups.return_value = {"groups": []}
    out = reporting_tools.get_team_time_summary(
        "2026-11-01T00:00:00", "2026-11-02T00:00:00", ["users_id"]
    )
    assert out["teams"][0]["teams_id"] == 3
