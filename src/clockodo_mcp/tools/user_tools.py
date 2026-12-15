"""MCP tools for user-specific interactions."""

from __future__ import annotations

from ..client import ClockodoClient
from ..services.user_service import UserService


def get_my_clock() -> dict:
    """Get the currently running clock for the authenticated user."""
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.get_my_clock()


def start_my_clock(
    customers_id: int,
    services_id: int,
    billable: int = 1,
    projects_id: int | None = None,
    text: str | None = None,
) -> dict:
    """
    Start the clock for the authenticated user.

    Args:
        customers_id: ID of the customer
        services_id: ID of the service
        billable: Whether the entry is billable (1) or not (0)
        projects_id: Optional project ID
        text: Optional description
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.start_my_clock(
        customers_id=customers_id,
        services_id=services_id,
        billable=billable,
        projects_id=projects_id,
        text=text,
    )


def stop_my_clock() -> dict:
    """Stop the currently running clock for the authenticated user."""
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.stop_my_clock()


def add_my_vacation(date_since: str, date_until: str, half_day: bool = False) -> dict:
    """
    Add a vacation for the authenticated user.

    Args:
        date_since: Start date (YYYY-MM-DD)
        date_until: End date (YYYY-MM-DD)
        half_day: Book a half day (single day only)
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.add_my_vacation(date_since, date_until, half_day)


def add_my_sick_day(
    date_since: str,
    date_until: str,
    sick_note: bool = False,
    child: bool = False,
) -> dict:
    """
    Add a sick day for the authenticated user.

    Args:
        date_since: Start date (YYYY-MM-DD)
        date_until: End date (YYYY-MM-DD)
        sick_note: Whether a sick note (doctor's certificate) exists
        child: Book a sick day of a child (type 5) instead of own sickness (type 4)
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.add_my_sick_day(date_since, date_until, sick_note, child)


def edit_my_vacation(
    absence_id: int,
    date_since: str | None = None,
    date_until: str | None = None,
    half_day: bool | None = None,
) -> dict:
    """Change the dates or half-day flag of one of the user's absences."""
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.edit_my_vacation(absence_id, date_since, date_until, half_day)


def get_my_entries(time_since: str, time_until: str) -> dict:
    """
    Get time entries for the authenticated user in a given time range.

    Args:
        time_since: Start time (e.g., 2025-01-01T00:00:00Z)
        time_until: End time (e.g., 2025-01-01T23:59:59Z)
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.get_my_entries(time_since, time_until)


def get_my_absences(year: int, absence_type: int | None = None) -> dict:
    """List the authenticated user's absences for a year, optionally by type."""
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.get_my_absences(year, absence_type)


def add_my_entry(
    customers_id: int,
    services_id: int,
    time_since: str,
    time_until: str,
    billable: int = 1,
    projects_id: int | None = None,
    text: str | None = None,
) -> dict:
    """
    Add a manual time entry for the authenticated user.

    Args:
        customers_id: ID of the customer
        services_id: ID of the service
        time_since: Start time (e.g., 2025-01-01T09:00:00Z)
        time_until: End time (e.g., 2025-01-01T10:00:00Z)
        billable: Whether the entry is billable (1) or not (0)
        projects_id: Optional project ID
        text: Optional description
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.add_my_entry(
        customers_id=customers_id,
        services_id=services_id,
        time_since=time_since,
        time_until=time_until,
        billable=billable,
        projects_id=projects_id,
        text=text,
    )


def edit_my_entry(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    entry_id: int,
    time_since: str | None = None,
    time_until: str | None = None,
    text: str | None = None,
    customers_id: int | None = None,
    services_id: int | None = None,
    projects_id: int | None = None,
    billable: int | None = None,
) -> dict:
    """
    Edit a time entry for the authenticated user (only passed fields change).

    Args:
        entry_id: ID of the entry to edit
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.edit_my_entry(
        entry_id,
        time_since=time_since,
        time_until=time_until,
        text=text,
        customers_id=customers_id,
        services_id=services_id,
        projects_id=projects_id,
        billable=billable,
    )


def delete_my_entry(entry_id: int) -> dict:
    """
    Delete a time entry for the authenticated user.

    Args:
        entry_id: ID of the entry to delete
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.delete_my_entry(entry_id)


def delete_my_vacation(absence_id: int) -> dict:
    """
    Delete a vacation/absence for the authenticated user.

    Approved absences are withdrawn (cancelled) first, as Clockodo refuses to
    delete them otherwise.

    Args:
        absence_id: ID of the absence to delete
    """
    client = ClockodoClient.from_env()
    service = UserService(client)
    return service.delete_my_vacation(absence_id, auto_cancel=True)


def get_my_time_summary(time_since: str, time_until: str, group_by: list[str]) -> dict:
    """Aggregate the authenticated user's entries (see server docstring)."""
    return UserService(ClockodoClient.from_env()).get_my_time_summary(
        time_since, time_until, group_by
    )


def search_my_entry_texts(term: str, limit: int = 20) -> dict:
    """Search the authenticated user's previous entry descriptions."""
    return UserService(ClockodoClient.from_env()).search_my_entry_texts(term, limit)


def get_my_target_hours() -> dict:
    """Get the authenticated user's target hours."""
    return UserService(ClockodoClient.from_env()).get_my_target_hours()


def get_my_work_times(date_since: str, date_until: str) -> dict:
    """Get the authenticated user's daily work times."""
    return UserService(ClockodoClient.from_env()).get_my_work_times(
        date_since, date_until
    )


def get_my_vacation_entitlement(year: int) -> dict:
    """Get the authenticated user's holiday quota and carry-over."""
    return UserService(ClockodoClient.from_env()).get_my_vacation_entitlement(year)


def get_my_overtime_carry(year: int) -> dict:
    """Get the authenticated user's overtime carry-over."""
    return UserService(ClockodoClient.from_env()).get_my_overtime_carry(year)
