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
import os
import subprocess
import sys
import tempfile
import threading
import uuid

# Tool count per CLOCKODO_MCP_ROLE ("" = no role: built-in default).
EXPECTED = {"": 25, "employee": 25, "team_leader": 35, "hr_analytics": 10, "admin": 44}

# Seconds per role; raise it for emulated architectures (QEMU).
TIMEOUT = float(os.environ.get("SMOKE_TIMEOUT", "60"))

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
    """Names from tools/list of IMAGE started with CLOCKODO_MCP_ROLE=role."""
    name = f"clockodo-smoke-{uuid.uuid4().hex[:12]}"
    cmd = ["docker", "run", "--rm", "-i", "--network", "none", "--name", name]
    cmd += ["-e", "CLOCKODO_API_USER=smoke@example.com", "-e", "CLOCKODO_API_KEY=x"]
    if role:
        cmd += ["-e", f"CLOCKODO_MCP_ROLE={role}"]
    errors = tempfile.TemporaryFile(mode="w+")  # pylint: disable=consider-using-with
    with subprocess.Popen(
        cmd + [image],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=errors,
        text=True,
    ) as proc:
        assert proc.stdin is not None and proc.stdout is not None
        # A server that starts but never answers must not hang CI.
        watchdog = threading.Timer(TIMEOUT, proc.kill)
        watchdog.start()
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
                    if "result" not in msg:
                        raise RuntimeError(f"tools/list failed: {msg.get('error')}")
                    return [t["name"] for t in msg["result"]["tools"]]
        finally:
            watchdog.cancel()
            if not proc.stdin.closed:
                proc.stdin.close()
            proc.wait(timeout=60)
            # Killing the client does not stop the container; remove it.
            subprocess.run(
                ["docker", "rm", "-f", name], capture_output=True, check=False
            )
    errors.seek(0)
    stderr = errors.read()
    raise RuntimeError(
        f"no tools/list answer (exit {proc.returncode}): {stderr[-2000:]}"
    )


def main(image: str) -> int:
    """Check every role; print PASS/FAIL per role; 1 if any failed."""
    failed = False
    for role, expected in EXPECTED.items():
        try:
            names = tool_names(image, role)
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
            print(f"FAIL role={role or 'default'}: {exc}")
            failed = True
            continue
        ok = len(names) == expected and "health" in names
        failed |= not ok
        verdict = "PASS" if ok else "FAIL"
        label = role or "default"
        print(f"{verdict} role={label} tools={len(names)} expected={expected}")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
