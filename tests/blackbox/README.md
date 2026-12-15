# Black-box behaviour suite

Drives the Clockodo MCP server **only through the MCP protocol** (JSON-RPC over
stdio) with a **fake Clockodo HTTP API** behind it. It imports nothing from
`clockodo_mcp`, so the same tests can run against

- the source tree (default, part of `make test`, about 15 s),
- a container image (CI, `docker-publish.yml`), or
- any other implementation of the same server (the precondition for judging a
  rewrite, see `docs/decisions/0001-runtime-image.md`).

## Parts

| File | Purpose |
|------|---------|
| `fake_clockodo.py` | `http.server` on 127.0.0.1 (random port). Serves users/me v4, users v3, customers v3, services v4, projects v4, clock v2, entries v2 CRUD, absences v4 CRUD, userreports, with in-memory state. Records method, path, query, JSON body and headers of every request; `override()` forces a status/body (e.g. 401). |
| `mcp_client.py` | Minimal JSON-RPC client: `initialize`, `tools/list`, `tools/call`, `resources/list`, `resources/read`, `prompts/list`, with timeouts. Starts the server subprocess. |
| `conftest.py` | Fixtures `fake` (emptied per test) and `start(role, **env)`. Servers keep no state between calls, so tests with equal role and env share one process (start-up takes seconds). |
| `test_blackbox.py` | The tests; marked `blackbox` automatically. |

## Running

```sh
make test            # includes the suite
make blackbox-test   # only the suite
```

Against another server, set `BLACKBOX_SERVER_CMD` (shell-split). The harness
passes the configuration as `CLOCKODO_*` environment variables
(`CLOCKODO_BASE_URL` points at the fake API, credentials are dummies,
`CLOCKODO_MCP_ROLE` and `CLOCKODO_TIMEZONE` vary per test). A `{env}` word in
the command expands to `-e KEY=VALUE` pairs, for containers:

```sh
BLACKBOX_SERVER_CMD='docker run --rm -i --network host {env} clockodo-mcp:latest' \
  pytest tests/blackbox
```

`--network host` (Linux) lets the container reach the fake API on
`127.0.0.1`. Only pytest is needed on the host. The default command is
`python -c "from clockodo_mcp.server import main; main()"`.

## Error causes (#70)

Tests that check what a tool error says (HTTP 401 message, "unreachable",
"not your entry", ...) assert the side effects first (no API call, nothing
changed) and the message last. Until #70 is on the branch under test, the
server answers a bare `Error executing tool X`, and those tests are reported as
expected failures (`xfail`). Set `BLACKBOX_REQUIRE_CAUSE=1` to make a missing
cause a failure; use it for any implementation that must carry the cause.

## Credentials

Never put real credentials or the production API into this suite: it only
talks to the fake API on loopback.
