"""Tool errors carry their cause to the MCP client (#70)."""

import asyncio

import httpx
import pytest
import respx
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

from clockodo_mcp import client as client_module
from clockodo_mcp.client import DEFAULT_BASE_URL
from clockodo_mcp.config import ServerConfig
from clockodo_mcp.errors import ClockodoMCPServer, describe_error
from clockodo_mcp.exceptions import UserInputError
from clockodo_mcp.server import build_server
from clockodo_mcp.services.user_service import UserService

EMPLOYEE = {"user_read": True, "user_edit": True}


@pytest.fixture(autouse=True)
def _no_retry_sleep(monkeypatch):
    monkeypatch.setattr(client_module.ClockodoClient, "_sleep", lambda self, s: None)


def _call(name, args):
    srv = build_server(ServerConfig(**EMPLOYEE))
    return asyncio.run(srv.call_tool(name, args))


def _tool_error(name, args) -> ToolError:
    with pytest.raises(ToolError) as exc:
        _call(name, args)
    assert not isinstance(exc.value, UnexpectedToolError)
    return exc.value


@respx.mock
def test_dns_failure_names_cause_and_host():
    respx.route(url__startswith=DEFAULT_BASE_URL).mock(
        side_effect=httpx.ConnectError(
            "[Errno -3] Temporary failure in name resolution"
        )
    )

    err = _tool_error("get_my_clock", {})

    text = str(err)
    assert "Clockodo API unreachable" in text
    assert "Temporary failure in name resolution" in text
    assert "my.clockodo.com" in text


@respx.mock
def test_timeout_is_reported_as_timeout():
    respx.route(url__startswith=DEFAULT_BASE_URL).mock(
        side_effect=httpx.ReadTimeout("timed out")
    )

    assert "timed out" in str(_tool_error("get_my_clock", {}))


@respx.mock
def test_http_status_error_carries_status_and_clockodo_message():
    respx.route(url__startswith=DEFAULT_BASE_URL).respond(
        401, json={"error": {"message": "bad credentials"}}
    )

    text = str(_tool_error("get_my_clock", {}))

    assert "401" in text
    assert "bad credentials" in text


@respx.mock
def test_error_text_never_contains_credentials(monkeypatch):
    monkeypatch.setenv("CLOCKODO_API_KEY", "super-secret-key")
    respx.route(url__startswith=DEFAULT_BASE_URL).respond(
        403, json={"error": {"message": "forbidden"}}
    )

    assert "super-secret-key" not in str(_tool_error("get_my_clock", {}))


def test_validation_error_reaches_caller():
    text = str(_tool_error("edit_my_time_entry", {"entry_id": 1}))

    assert "Pass at least one field" in text


def test_unexpected_exception_stays_generic(monkeypatch):
    def boom():
        raise RuntimeError("internal detail")

    monkeypatch.setattr("clockodo_mcp.tools.user_tools.get_my_clock", boom)

    with pytest.raises(UnexpectedToolError) as exc:
        _call("get_my_clock", {})
    assert "internal detail" not in str(exc.value)


def test_describe_error_status_without_json_body():
    request = httpx.Request("GET", "https://my.clockodo.com/api/v2/entries?x=1")
    response = httpx.Response(500, request=request, text="<html>")
    err = httpx.HTTPStatusError("boom", request=request, response=response)

    text = describe_error(err)

    assert text.startswith("Clockodo API returned HTTP 500")
    assert "/api/v2/entries" in text


def test_describe_error_transport_error_without_request():
    assert describe_error(httpx.ConnectError("refused")) == (
        "Clockodo API unreachable: refused"
    )


def test_tool_schema_unchanged_by_wrapping():
    srv = build_server(ServerConfig(**EMPLOYEE))
    tools = {t.name: t for t in asyncio.run(srv.list_tools())}

    schema = tools["get_my_time_entries"].input_schema
    assert set(schema["properties"]) == {"time_since", "time_until"}
    assert "Get time entries" in tools["get_my_time_entries"].description


@respx.mock
def test_status_error_returns_clockodo_message_only():
    respx.route(url__startswith=DEFAULT_BASE_URL).respond(
        401, json={"error": {"message": "bad\ncredentials", "code": 7}}
    )

    text = str(_tool_error("get_my_clock", {}))

    assert text.endswith(": bad credentials")


@respx.mock
def test_credentials_echoed_by_server_are_redacted(monkeypatch):
    monkeypatch.setenv("CLOCKODO_API_KEY", "super-secret-key")
    monkeypatch.setenv("CLOCKODO_API_USER", "someone@example.com")

    def echo(request):
        return httpx.Response(
            403,
            json={
                "error": {
                    "message": f"denied {request.headers['X-ClockodoApiKey']}"
                    f" for {request.headers['X-ClockodoApiUser']}"
                }
            },
        )

    respx.route(url__startswith=DEFAULT_BASE_URL).mock(side_effect=echo)

    text = str(_tool_error("get_my_clock", {}))
    assert "super-secret-key" not in text
    assert "someone@example.com" not in text
    assert "[redacted]" in text


def test_protocol_error_never_quotes_header_value():
    err = httpx.LocalProtocolError("Illegal header value b'topsecret\\n'")

    text = describe_error(err)

    assert "topsecret" not in text
    assert "CLOCKODO_API_USER" in text


def test_env_credentials_are_stripped(monkeypatch):
    monkeypatch.setenv("CLOCKODO_API_KEY", "topsecret\r\n")
    monkeypatch.setenv("CLOCKODO_API_USER", " someone@example.com\n")

    api = client_module.ClockodoClient.from_env()

    assert api.api_key == "topsecret"
    assert api.api_user == "someone@example.com"


@respx.mock
def test_non_json_success_body_stays_generic():
    respx.route(url__startswith=DEFAULT_BASE_URL).respond(200, text="<html>portal")

    with pytest.raises(UnexpectedToolError):
        _call("get_my_clock", {})


def test_os_permission_error_stays_generic(monkeypatch):
    def boom():
        raise PermissionError("/etc/shadow")

    monkeypatch.setattr("clockodo_mcp.tools.user_tools.get_my_clock", boom)

    with pytest.raises(UnexpectedToolError) as exc:
        _call("get_my_clock", {})
    assert "/etc/shadow" not in str(exc.value)


def test_async_tools_are_refused_at_registration():
    srv = ClockodoMCPServer("t")

    async def tool() -> dict:
        return {}

    with pytest.raises(TypeError):
        srv.tool()(tool)


def test_unknown_user_error_does_not_quote_email():
    service = UserService(_FakeClient())

    with pytest.raises(UserInputError) as exc:
        service.get_current_user_id()
    assert "someone@example.com" not in str(exc.value)


class _FakeClient:
    api_user = "someone@example.com"

    def get_me(self):
        request = httpx.Request("GET", "https://x/api/v4/users/me")
        raise httpx.HTTPStatusError(
            "404", request=request, response=httpx.Response(404, request=request)
        )

    def list_users(self):
        return {"users": []}


def test_remote_disconnect_is_reported_as_unreachable():
    text = describe_error(httpx.RemoteProtocolError("Server disconnected"))

    assert text.startswith("Clockodo API unreachable")
    assert "CLOCKODO_API_KEY" not in text


def test_bad_timezone_setting_reaches_caller(monkeypatch):
    monkeypatch.setenv("CLOCKODO_TIMEZONE", "Mars/Base")

    text = str(
        _tool_error(
            "get_my_time_entries",
            {"time_since": "2026-01-01T09:00:00", "time_until": "2026-01-01T10:00:00"},
        )
    )

    assert "CLOCKODO_TIMEZONE" in text
