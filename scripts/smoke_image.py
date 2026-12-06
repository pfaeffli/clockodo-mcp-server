#!/usr/bin/env python3
"""
Smoke-test a built image over MCP stdio: initialize, then tools/list per role.

    python3 scripts/smoke_image.py IMAGE

Runs the container without network and with dummy credentials (tools/list
makes no API call) and checks the number of tools each role exposes, so a
broken runtime image (missing wheel on musl, bad entrypoint, lost role gate)
fails CI before it is pushed. Standard library only.
"""

from __future__ import annotations

import json
import subprocess
import sys

# Tool count per CLOCKODO_MCP_ROLE ("" = no role: built-in default).
EXPECTED = {"": 16, "employee": 16, "team_leader": 24, "hr_analytics": 5, "admin": 28}

MESSAGES = [
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "smoke", "version": "0"},
        },
    },
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
]


def tool_names(image: str, role: str) -> list[str]:
    cmd = ["docker", "run", "--rm", "-i", "--network", "none"]
    cmd += ["-e", "CLOCKODO_API_USER=smoke@example.com", "-e", "CLOCKODO_API_KEY=x"]
    if role:
        cmd += ["-e", f"CLOCKODO_MCP_ROLE={role}"]
    with subprocess.Popen(
        cmd + [image],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as proc:
        assert proc.stdin is not None and proc.stdout is not None
        try:
            for message in MESSAGES:
                proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
            # Keep stdin open until the answer arrives: EOF stops the server.
            for line in proc.stdout:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") == 2:
                    return [t["name"] for t in msg["result"]["tools"]]
        finally:
            proc.stdin.close()
            proc.wait(timeout=60)
        stderr = proc.stderr.read() if proc.stderr else ""
    raise RuntimeError(
        f"no tools/list answer (exit {proc.returncode}): {stderr[-2000:]}"
    )


def main(image: str) -> int:
    failed = False
    for role, expected in EXPECTED.items():
        names = tool_names(image, role)
        ok = len(names) == expected and "health" in names
        failed |= not ok
        print(
            f"{'PASS' if ok else 'FAIL'} role={role or 'default'} tools={len(names)} expected={expected}"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
