"""
Read-only reporting service: summaries, work times, entitlements, master data.

Pattern: Service Layer (Layer 2)
- Validation of caller arguments (UserInputError)
- Methods take an explicit user id; the callers decide whose data it is
  (UserService always passes the caller's own id)
"""

from __future__ import annotations

import re
from datetime import date
from typing import TYPE_CHECKING

from ..date_utils import MAX_RANGE_DAYS, normalize_range
from ..exceptions import UserInputError

if TYPE_CHECKING:
    from ..client import ClockodoClient

# Clockodo's grouping enum (GET /v2/entrygroups)
OWN_GROUPINGS = (
    "billable",
    "customers_id",
    "day",
    "month",
    "is_lumpsum",
    "lumpsum_services_id",
    "projects_id",
    "services_id",
    "subprojects_id",
    "texts_id",
    "week",
    "year",
)
ALL_GROUPINGS = OWN_GROUPINGS + ("users_id",)
MAX_GROUPING_FIELDS = 3
MIN_YEAR, MAX_YEAR = 2000, 2100
MIN_TEXT_LIMIT, MAX_TEXT_LIMIT = 1, 100
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def check_year(year: int) -> int:
    """Reject years outside 2000..2100."""
    if not isinstance(year, int) or not MIN_YEAR <= year <= MAX_YEAR:
        raise UserInputError(f"year must be between {MIN_YEAR} and {MAX_YEAR}")
    return year


def check_group_by(group_by: list[str], allowed: tuple[str, ...]) -> list[str]:
    """Validate the grouping fields: non-empty, known, at most 3, no repeats."""
    if not group_by:
        raise UserInputError("group_by must contain at least one field")
    if len(group_by) > MAX_GROUPING_FIELDS:
        raise UserInputError(f"group_by allows at most {MAX_GROUPING_FIELDS} fields")
    unknown = [g for g in group_by if g not in allowed]
    if unknown:
        raise UserInputError(
            f"Unknown group_by field(s) {unknown}; allowed: {', '.join(allowed)}"
        )
    if len(set(group_by)) != len(group_by):
        raise UserInputError("group_by must not repeat a field")
    return list(group_by)


def check_date_range(date_since: str, date_until: str) -> tuple[str, str]:
    """Validate YYYY-MM-DD dates, their order and a span of at most 366 days."""
    parsed: list[date] = []
    for name, value in (("date_since", date_since), ("date_until", date_until)):
        if not isinstance(value, str) or not _DATE.match(value):
            raise UserInputError(f"{name} must be a date like 2026-01-31")
        try:
            parsed.append(date.fromisoformat(value))
        except ValueError as exc:
            raise UserInputError(f"{name} is not a valid date: {value!r}") from exc
    since, until = parsed[0], parsed[1]
    if until < since:
        raise UserInputError("date_until must not be before date_since")
    if (until - since).days > MAX_RANGE_DAYS:
        raise UserInputError(f"Date range too long (maximum is {MAX_RANGE_DAYS} days)")
    return date_since, date_until


def check_limit(limit: int) -> int:
    """Validate the number of text suggestions (1..100)."""
    if not isinstance(limit, int) or not MIN_TEXT_LIMIT <= limit <= MAX_TEXT_LIMIT:
        raise UserInputError(
            f"limit must be between {MIN_TEXT_LIMIT} and {MAX_TEXT_LIMIT}"
        )
    return limit


class ReportingService:
    """Read-only reports; every method works on the user id it is given."""

    def __init__(self, client: ClockodoClient):
        self.client = client

    def time_summary(
        self,
        time_since: str,
        time_until: str,
        group_by: list[str],
        user_id: int | None = None,
        allow_users_id: bool = False,
    ) -> dict:
        """Aggregate entries per grouping for one user (or everybody)."""
        fields = check_group_by(
            group_by, ALL_GROUPINGS if allow_users_id else OWN_GROUPINGS
        )
        since, until = normalize_range(time_since, time_until)
        return self.client.get_entry_groups(since, until, fields, user_id)

    def search_entry_texts(self, term: str, limit: int, user_id: int) -> dict:
        """Search previous entry descriptions of a user."""
        if not isinstance(term, str) or not term.strip():
            raise UserInputError("term must not be empty")
        return self.client.search_entry_texts(
            term.strip(), items=check_limit(limit), user_id=user_id
        )

    def target_hours(self, user_id: int | None = None) -> dict:
        """Target hours of one user (or all, when the caller may see them)."""
        return self.client.list_target_hours(user_id)

    def work_times(self, user_id: int, date_since: str, date_until: str) -> dict:
        """Daily work times of a user."""
        since, until = check_date_range(date_since, date_until)
        return self.client.list_work_times(since, until, user_id)

    def vacation_entitlement(self, user_id: int, year: int) -> dict:
        """Holiday quota and carry-over of a user for a year."""
        check_year(year)
        quota = self.client.list_holidays_quota(user_id, year)
        carry = self.client.list_holidays_carry(user_id, year)
        return {"year": year, "quota": quota.get("data"), "carry": carry.get("data")}

    def overtime_carry(self, user_id: int, year: int) -> dict:
        """Overtime carry-over of a user for a year."""
        check_year(year)
        return self.client.list_overtime_carry(user_id, year)

    def nonbusiness_days(self, year: int) -> dict:
        """Company non-business days of a year."""
        return self.client.list_nonbusiness_days(check_year(year))

    def teams(self) -> dict:
        """All teams."""
        return self.client.list_teams()

    def lump_sum_services(self) -> dict:
        """All lump sum services."""
        return self.client.list_lump_sum_services()

    def subprojects(self, project_id: int | None = None) -> dict:
        """Subprojects, optionally of one project."""
        return self.client.list_subprojects(project_id)

    def project_reports(self, project_id: int | None = None) -> dict:
        """Project budget reports, optionally of one project."""
        return self.client.list_project_reports(project_id)
