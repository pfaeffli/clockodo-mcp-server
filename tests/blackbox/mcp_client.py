"""Minimal MCP stdio client (JSON-RPC over newline-delimited JSON)."""

from __future__ import annotations

import contextlib
import json
import os
import queue
import shlex
import subprocess
import sys
import tempfile
import threading
from typing import Any, Self

DEFAULT_CMD = [sys.executable, "-c", "from clockodo_mcp.server import main; main()"]
PROTOCOL_VERSION = "2025-06-18"


class McpError(RuntimeError):
    """A JSON-RPC error response."""

    def __init__(self, error: dict) -> None:
        super().__init__(str(error))
        self.error = error


def server_command(env: dict[str, str]) -> list[str]:
    """
    The command that starts the server.

    BLACKBOX_SERVER_CMD (shell-split) overrides the default in-tree command.
    A `{env}` word in it expands to `-e KEY=VALUE` pairs for every variable in
    ``env`` (for `docker run ... {env} IMAGE`); without it, the variables are
    only set in the child's environment.
    """
    raw = os.environ.get("BLACKBOX_SERVER_CMD")
    if not raw:
        return list(DEFAULT_CMD)
    cmd: list[str] = []
    for word in shlex.split(raw):
        if word == "{env}":
            for key, value in env.items():
                cmd += ["-e", f"{key}={value}"]
        else:
            cmd.append(word)
    return cmd


class McpClient:
    """Talk to one server subprocess; use as a context manager."""

    def __init__(self, env: dict[str, str], timeout: float = 30.0) -> None:
        self.timeout = timeout
        child_env = {
            k: v for k, v in os.environ.items() if not k.startswith("CLOCKODO_")
        }
        child_env.update(env)
        # Lives as long as the server process; close() closes it.
        # pylint: disable-next=consider-using-with
        self._stderr = tempfile.TemporaryFile(mode="w+")  # noqa: SIM115
        self._proc = subprocess.Popen(  # pylint: disable=consider-using-with
            server_command(env),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr,
            text=True,
            env=child_env,
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._next_id = 0
        self.server_info: dict = {}
        self.broken = False  # set on EOF or timeout
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def stderr_text(self) -> str:
        self._stderr.seek(0)
        return self._stderr.read()

    def _send(self, message: dict) -> None:
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(message) + "\n")
        self._proc.stdin.flush()

    def request(self, method: str, params: dict | None = None) -> Any:
        """Send a request and return its result (raises McpError on error)."""
        self._next_id += 1
        req_id = self._next_id
        message: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)
        while True:
            try:
                line = self._lines.get(timeout=self.timeout)
            except queue.Empty:
                self.broken = True
                raise TimeoutError(
                    f"no answer to {method} in {self.timeout}s; stderr: {self.stderr_text()[-1500:]}"
                ) from None
            if line is None:
                self.broken = True
                raise EOFError(f"server exited; stderr: {self.stderr_text()[-1500:]}")
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") != req_id or "method" in msg:
                continue  # notification or server-to-client request
            if "error" in msg:
                raise McpError(msg["error"])
            return msg["result"]

    def wait_exit(self, timeout: float) -> int | None:
        """Exit code of the server process, None if it is still running."""
        try:
            return self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    def initialize(self) -> dict:
        result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "blackbox", "version": "0"},
            },
        )
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.server_info = result
        return result

    def list_tools(self) -> list[dict]:
        return self.request("tools/list")["tools"]

    def tool_names(self) -> set[str]:
        return {t["name"] for t in self.list_tools()}

    def call(self, name: str, **arguments: Any) -> dict:
        """tools/call; the raw result (isError, content, structuredContent)."""
        return self.request("tools/call", {"name": name, "arguments": arguments})

    def list_resources(self) -> list[dict]:
        return self.request("resources/list")["resources"]

    def read_resource(self, uri: str) -> dict:
        return self.request("resources/read", {"uri": uri})

    def list_prompts(self) -> list[dict]:
        return self.request("prompts/list")["prompts"]

    def close(self) -> None:
        if self._proc.stdin and not self._proc.stdin.closed:
            with contextlib.suppress(BrokenPipeError):
                self._proc.stdin.close()
        try:
            self._proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._stderr.close()

    def __enter__(self) -> Self:
        self.initialize()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def text_of(result: dict) -> str:
    """All text content of a tool result, joined."""
    return "\n".join(c.get("text", "") for c in result.get("content", []))


def data_of(result: dict) -> Any:
    """The structured payload of a successful tool call."""
    if result.get("structuredContent") is not None:
        data = result["structuredContent"]
        return data["result"] if set(data) == {"result"} else data
    return json.loads(text_of(result))
