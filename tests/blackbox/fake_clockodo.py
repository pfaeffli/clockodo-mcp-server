"""A fake Clockodo HTTP API (stdlib only) that records every request."""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ME_ID = 42
OTHER_ID = 7
API_PREFIX = "/api/"


@dataclass
class Recorded:
    """One request as received by the fake API."""

    method: str
    path: str  # without the /api/ prefix, e.g. "v2/clock"
    query: dict[str, list[str]]
    body: object
    headers: dict[str, str]


@dataclass
class _Override:
    method: str
    pattern: re.Pattern[str]
    status: int
    body: object


@dataclass
class FakeClockodo:  # pylint: disable=too-many-instance-attributes
    """In-process fake API; start() it, point CLOCKODO_BASE_URL at base_url."""

    requests: list[Recorded] = field(default_factory=list)
    entries: dict[int, dict] = field(default_factory=dict)
    absences: dict[int, dict] = field(default_factory=dict)
    clock: dict | None = None
    overrides: list[_Override] = field(default_factory=list)
    _next_id: int = 1000
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _server: ThreadingHTTPServer | None = None

    # ---- lifecycle -------------------------------------------------------
    def start(self) -> None:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:  # silence the access log
                pass

            def _serve(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw) if raw else None
                url = urlsplit(self.path)
                path = (
                    url.path[len(API_PREFIX) :]
                    if url.path.startswith(API_PREFIX)
                    else url.path
                )
                rec = Recorded(
                    self.command,
                    path.strip("/"),
                    parse_qs(url.query),
                    body,
                    {k.lower(): v for k, v in self.headers.items()},
                )
                status, payload = fake.handle(rec)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = _serve

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()

    @property
    def port(self) -> int:
        assert self._server is not None
        return self._server.server_address[1]

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}{API_PREFIX}"

    # ---- helpers for tests ----------------------------------------------
    def reset(self) -> None:
        """Forget recorded requests, stored data and overrides."""
        with self._lock:
            self.requests.clear()
            self.entries.clear()
            self.absences.clear()
            self.overrides.clear()
            self.clock = None

    def override(self, method: str, path_regex: str, status: int, body: object) -> None:
        """Answer matching requests with a fixed status and JSON body."""
        self.overrides.append(_Override(method, re.compile(path_regex), status, body))

    def calls(
        self, method: str | None = None, path: str | None = None
    ) -> list[Recorded]:
        """Recorded requests, optionally filtered by method and path regex."""
        return [
            r
            for r in self.requests
            if (method is None or r.method == method)
            and (path is None or re.fullmatch(path, r.path))
        ]

    def add_entry(self, entry_id: int, users_id: int = ME_ID, **fields) -> None:
        self.entries[entry_id] = {"id": entry_id, "users_id": users_id, **fields}

    def add_absence(
        self, absence_id: int, users_id: int = ME_ID, status: int = 0, **fields
    ) -> None:
        self.absences[absence_id] = {
            "id": absence_id,
            "users_id": users_id,
            "status": status,
            "type": 1,
            "date_since": "2030-07-01",
            "date_until": "2030-07-05",
            **fields,
        }

    # ---- request handling ------------------------------------------------
    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def handle(self, rec: Recorded) -> tuple[int, object]:
        with self._lock:
            self.requests.append(rec)
            for ov in self.overrides:
                if ov.method == rec.method and ov.pattern.fullmatch(rec.path):
                    return ov.status, ov.body
            return self._route(rec)

    def _route(self, rec: Recorded) -> tuple[int, object]:
        # pylint: disable=too-many-return-statements,too-many-branches
        method, path, body = rec.method, rec.path, rec.body
        paged = {"current_page": 1, "count_pages": 1}
        if path == "v4/users/me" and method == "GET":
            return 200, {"data": {"id": ME_ID, "email": "blackbox@example.com"}}
        if path == "v3/users" and method == "GET":
            users = [
                {"id": ME_ID, "name": "Me", "email": "blackbox@example.com"},
                {"id": OTHER_ID, "name": "Other", "email": "other@example.com"},
            ]
            return 200, {"users": users, "paging": paged}
        if path == "v3/customers":
            return 200, {"customers": [{"id": 1, "name": "ACME"}], "paging": paged}
        if path == "v4/services":
            return 200, {"services": [{"id": 2, "name": "Consulting"}], "paging": paged}
        if path == "v4/projects":
            return 200, {"projects": [{"id": 3, "name": "Apollo"}], "paging": paged}
        if path == "userreports":
            return 200, {"userreports": [{"users_id": ME_ID, "year": 2030}]}
        if path == "v2/clock":
            if method == "GET":
                return 200, {"running": self.clock}
            self.clock = {"id": 555, "customers_id": 1, "services_id": 2, **(body or {})}  # type: ignore[dict-item]
            return 200, {"running": self.clock}
        if path.startswith("v2/clock/") and method == "DELETE":
            stopped, self.clock = self.clock, None
            return 200, {"stopped": stopped, "running": None}
        return self._route_crud(rec)

    def _route_crud(self, rec: Recorded) -> tuple[int, object]:
        # pylint: disable=too-many-return-statements
        method, path, body = rec.method, rec.path, rec.body
        assert body is None or isinstance(body, dict)
        paged = {"current_page": 1, "count_pages": 1}
        match = re.fullmatch(r"v2/entries(?:/(\d+))?", path)
        if match:
            return self._crud(
                method,
                match.group(1),
                body,
                self.entries,
                "entry",
                "entries",
                rec,
                paged,
            )
        match = re.fullmatch(r"v4/absences(?:/(\d+))?", path)
        if match:
            return self._crud(
                method, match.group(1), body, self.absences, "data", "data", rec, paged
            )
        return 404, {"error": {"message": f"no route {method} {path}"}}

    def _crud(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self, method, raw_id, body, store, one_key, many_key, rec, paged
    ) -> tuple[int, object]:
        if raw_id is None:
            if method == "GET":
                items = list(store.values())
                wanted = rec.query.get("filter[users_id]")
                if wanted:
                    items = [i for i in items if str(i["users_id"]) == wanted[0]]
                return 200, {many_key: items, "paging": paged}
            item_id = self._new_id()
            store[item_id] = {"id": item_id, "users_id": ME_ID, **(body or {})}
            if "users_id" in (body or {}):
                store[item_id]["users_id"] = body["users_id"]
            return 201, {one_key: store[item_id]}
        item_id = int(raw_id)
        if item_id not in store:
            return 404, {"error": {"message": f"{one_key} {item_id} not found"}}
        if method == "GET":
            return 200, {one_key: store[item_id]}
        if method == "PUT":
            store[item_id].update(body or {})
            return 200, {one_key: store[item_id]}
        del store[item_id]
        return 200, {"success": True}
