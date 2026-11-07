# Run and demonstrate the first slice

From the `Ancilla` directory, on macOS/Linux with Python 3.11 or newer:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. No credentials are needed. Stop the server with Ctrl+C. The exact dependency set was tested using Python 3.14.8; other supported Python versions have not yet been exercised here. The source runs directly from the project root; no package installation or frontend build is required.

`ANCILLA_DATABASE_PATH` changes the SQLite file location. `MAX_INVESTIGATION_STEPS` sets a server cap between 0 and 3. Values in `.env.example` are documentation; the app does not automatically read `.env` files. For example:

```sh
MAX_INVESTIGATION_STEPS=1 .venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

## Demonstration sequence

1. Submit the prefilled keyboard request. Three candidates appear. Alder has a macOS evidence conflict, Boreal is the supported fallback, and Cinder exceeds the $150 budget.
2. Expand Alder's evidence records and inspect the conflicting source statements.
3. Select **Investigate compatibility**. The trace records one fixture lookup and the correction. The supported choice changes from Boreal to Alder; Alder's utility score remains 76.4.
4. Refresh. The same research session should return in the same browser.
5. Select the $80 scenario: Ancilla abstains. Select the missing-budget scenario: it asks for more information. Edit and resubmit to clarify; each comparison creates a new retained session.
6. Set research allowance to zero and resubmit the default request. Boreal is recommended, and the unresolved alternative is disclosed.

Say explicitly: these are fictional catalog items and curated sources. The first slice demonstrates the decision process; it performs no live research and no PayPal transaction.

## Implemented API

| Route | Purpose |
|---|---|
| `POST /api/sessions` | Parse a request, discover fixtures, assess, and record the initial decision |
| `GET /api/sessions/{id}` | Retrieve a session owned by this browser |
| `POST /api/sessions/{id}/run` | Perform available worthwhile research within the persisted allowance |
| `GET /api/sessions/{id}/events` | Retrieve the recorded decision/investigation timeline |
| `GET /api/fixtures/evidence/{id}` | Inspect a disclosed fixture source record |
| `GET /api/health` | Check app availability and fixture/checkout status |

Session creation takes JSON such as `{"text":"Find a keyboard for macOS under $150","max_investigation_steps":3}`. Keep the response cookie for subsequent calls. Research calls require `Content-Type: application/json` and can send `{}`. Interactive API documentation is available at `/docs`.

## Checks

```sh
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

The initial suite has 54 passing cases, covering parsing, money boundaries, separate utility/feasibility, source grouping, explicit corrections, policy transitions, bounded failures, mismatched tools, inert source instructions, ownership, persistence, concurrent retries, and the absence of checkout. The pinned Starlette/httpx combination emits a deprecation warning in the test client; tests pass. This is a dependency migration notice, not a failed test.

Browser verification was attempted during implementation but access to the local origin was declined. Visual layout, responsive behavior, and browser click-through therefore remain unverified. API flow and delivery of the HTML/JavaScript assets were checked automatically, and the JavaScript passed an offline syntax check. The walkthrough above is the manual verification checklist.
