"""Fixtures: a fake Clockodo API and MCP server subprocesses."""

from __future__ import annotations

import os
import socket
from collections.abc import Callable, Iterator

import pytest
from fake_clockodo import FakeClockodo
from mcp_client import McpClient

API_USER = "blackbox@example.com"
API_KEY = "bb-secret-key-0123456789"

# Until #70 (tool errors carry their cause) is on the branch under test, a
# server answers "Error executing tool X" without the cause. Tests check the
# cause last; a missing one is an expected failure unless this is set.
REQUIRE_CAUSE = os.environ.get("BLACKBOX_REQUIRE_CAUSE") == "1"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Every test under tests/blackbox carries the `blackbox` marker."""
    for item in items:
        if "blackbox" in str(item.path.parent):
            item.add_marker(pytest.mark.blackbox)


def expect_cause(result: dict, *needles: str) -> None:
    """Check that a tool error names its cause (see REQUIRE_CAUSE)."""
    text = "\n".join(c.get("text", "") for c in result.get("content", [])).lower()
    missing = [n for n in needles if n.lower() not in text]
    if not missing:
        return
    message = f"tool error lacks its cause {missing}: {text!r}"
    if REQUIRE_CAUSE:
        pytest.fail(message)
    pytest.xfail(f"#70 not implemented: {message}")


def dead_port_url() -> str:
    """A base URL on a loopback port nothing listens on."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}/api/"


@pytest.fixture(name="_api", scope="session")
def api_fixture() -> Iterator[FakeClockodo]:
    api = FakeClockodo()
    api.start()
    yield api
    api.stop()


@pytest.fixture(name="fake")
def fake_fixture(_api: FakeClockodo) -> FakeClockodo:
    """The fake API, emptied before each test."""
    _api.reset()
    return _api


@pytest.fixture(name="_servers", scope="session")
def servers_fixture() -> Iterator[dict[tuple, McpClient]]:
    """Server processes shared by tests (start-up costs seconds each)."""
    servers: dict[tuple, McpClient] = {}
    yield servers
    for client in servers.values():
        client.close()


@pytest.fixture(name="start")
def start_fixture(
    fake: FakeClockodo, _servers: dict[tuple, McpClient]
) -> Iterator[Callable[..., McpClient]]:
    """
    start(role="employee", shared=True, **env) -> initialised McpClient.

    Servers keep no state between calls (credentials are read per call and the
    fake API is reset per test), so equal (role, env) share one process.
    """
    own: list[McpClient] = []

    def _start(
        role: str | None = "employee", shared: bool = True, **extra: str
    ) -> McpClient:
        env = {
            "CLOCKODO_API_USER": API_USER,
            "CLOCKODO_API_KEY": API_KEY,
            "CLOCKODO_BASE_URL": fake.base_url,
            "CLOCKODO_TIMEZONE": "Europe/Zurich",
        }
        if role:
            env["CLOCKODO_MCP_ROLE"] = role
        env.update(extra)
        key = tuple(sorted(env.items()))
        cached = _servers.get(key) if shared else None
        if cached is not None and cached.broken:
            cached.close()  # a failed server must not fail the next tests
            del _servers[key]
            cached = None
        if cached is not None:
            return cached
        client = McpClient(env)
        own.append(client)
        _start.last_started = client  # type: ignore[attr-defined]
        client.initialize()
        if shared:
            _servers[key] = client  # cached only once initialised
        return client

    yield _start
    for client in own:
        if client not in _servers.values():
            client.close()
