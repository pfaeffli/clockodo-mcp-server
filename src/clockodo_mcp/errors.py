"""
Turn anticipated failures into tool errors the MCP client can read (#70).

The MCP SDK reports any exception other than ToolError as the bare text
"Error executing tool <name>", which hides whether the network is down, the
credentials are wrong or the arguments were bad. Tools registered through
ClockodoMCPServer translate those anticipated failures into a ToolError with a
short message. Credentials never appear in it: they travel in request headers,
and only the method, host and path of the request are quoted.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# Exceptions whose message is written for the caller: our own argument and
# permission checks (ValueError, PermissionError) and Clockodo HTTP failures.
ANTICIPATED = (httpx.HTTPError, ValueError, PermissionError)
_DETAILS_MARKER = " - Details: "


def _request_of(exc: httpx.HTTPError) -> httpx.Request | None:
    try:
        return exc.request
    except RuntimeError:  # no request attached
        return None


def describe_error(exc: BaseException) -> str:
    """Short, credential-free description of an anticipated failure."""
    if not isinstance(exc, httpx.HTTPError):
        return str(exc)
    request = _request_of(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        where = f" for {request.method} {request.url.path}" if request else ""
        text = f"Clockodo API returned HTTP {exc.response.status_code}{where}"
        _, marker, detail = str(exc).partition(_DETAILS_MARKER)
        return f"{text}: {detail}" if marker else text
    host = f" ({request.url.host})" if request else ""
    if isinstance(exc, httpx.TimeoutException):
        return f"Clockodo API timed out{host}: {exc}"
    return f"Clockodo API unreachable: {exc}{host}"


def translate_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a sync tool so anticipated failures become a readable ToolError."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except ANTICIPATED as exc:
            raise ToolError(describe_error(exc)) from exc

    return wrapper


class ClockodoMCPServer(MCPServer):
    """MCPServer whose tools report the cause of anticipated failures."""

    def tool(self, *args: Any, **kwargs: Any) -> Callable[..., Any]:  # type: ignore[override]
        register = super().tool(*args, **kwargs)

        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            register(translate_errors(fn))
            return fn

        return decorator
