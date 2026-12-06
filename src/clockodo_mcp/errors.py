"""
Turn anticipated failures into tool errors the MCP client can read (#70).

The MCP SDK reports any exception other than ToolError as the bare text
"Error executing tool <name>", which hides whether the network is down, the
credentials are wrong or the arguments were bad. Tools registered through
ClockodoMCPServer translate the anticipated failures (Clockodo HTTP errors and
this package's own UserInputError / AccessDeniedError / ConfigError) into a ToolError with a
short message. Anything else stays a generic crash.

Credentials are kept out of the message: only the method, host and path of a
request are quoted, protocol errors (which quote raw header values) get a
fixed text, and the configured API user and key are redacted as a last resort.
"""

from __future__ import annotations

import functools
import inspect
import os
import re
from collections.abc import Callable
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .exceptions import AccessDeniedError, ConfigError, UserInputError

ANTICIPATED = (httpx.HTTPError, UserInputError, AccessDeniedError, ConfigError)
MAX_MESSAGE = 300
REDACTED = "[redacted]"
_DETAILS_MARKER = " - Details: "
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_CREDENTIAL_VARS = ("CLOCKODO_API_KEY", "CLOCKODO_API_USER")


def _request_of(exc: httpx.HTTPError) -> httpx.Request | None:
    try:
        return exc.request
    except RuntimeError:  # no request attached
        return None


def _clockodo_message(exc: httpx.HTTPStatusError) -> str:
    """Clockodo's own error message, else the client's truncated detail."""
    try:
        message = exc.response.json()["error"]["message"]
        if isinstance(message, str) and message:
            return message
    except (ValueError, KeyError, TypeError):
        pass
    return str(exc).partition(_DETAILS_MARKER)[2]


def _clean(text: str) -> str:
    for var in _CREDENTIAL_VARS:
        for secret in (os.getenv(var, ""), os.getenv(var, "").strip()):
            if len(secret) >= 4:
                text = text.replace(secret, REDACTED)
    text = _CONTROL.sub(" ", text).strip()
    if len(text) > MAX_MESSAGE:
        text = text[:MAX_MESSAGE] + "...[truncated]"
    return text


def _describe_http(exc: httpx.HTTPError) -> str:
    request = _request_of(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        where = f" for {request.method} {request.url.path}" if request else ""
        text = f"Clockodo API returned HTTP {exc.response.status_code}{where}"
        message = _clockodo_message(exc)
        return f"{text}: {message}" if message else text
    if isinstance(exc, httpx.LocalProtocolError):
        # h11 quotes the offending header value, which may be the API key.
        return (
            "Clockodo API request could not be sent (protocol error); check "
            "CLOCKODO_API_USER and CLOCKODO_API_KEY for stray characters"
        )
    host = f" ({request.url.host})" if request else ""
    if isinstance(exc, httpx.TimeoutException):
        return f"Clockodo API timed out{host}: {exc}"
    return f"Clockodo API unreachable: {exc}{host}"


def describe_error(exc: BaseException) -> str:
    """Short, credential-free description of an anticipated failure."""
    text = _describe_http(exc) if isinstance(exc, httpx.HTTPError) else str(exc)
    return _clean(text)


def translate_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a sync tool so anticipated failures become a readable ToolError."""
    if inspect.iscoroutinefunction(fn):
        raise TypeError(f"{fn.__name__}: only sync tools are supported")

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
