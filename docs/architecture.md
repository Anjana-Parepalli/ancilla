# Architecture of the first working slice

The initial implementation makes Ancilla's decision process observable with controlled inputs. It does not yet implement the full hackathon MVP. Everything runs locally with one Python server and one SQLite file; no service credentials are needed.

## Choices and their reasons

| Choice | What it gives us | Tradeoff |
|---|---|---|
| FastAPI + Pydantic | HTTP endpoints and validated, explicit data contracts | A Python environment is required |
| HTML, CSS, browser JavaScript | A focused UI served by the same application, with no frontend build step | A larger UI may justify React later |
| SQLite snapshots | Sessions, evidence, decisions, and before/after assessments survive restarts | Simple local storage, not a production event store |
| One orchestrator | A readable place to coordinate the process and enforce research limits | Future remote work will need jobs/timeouts |
| Three evaluator functions | Separate compatibility, quality, and value reasoning | Ratings are fixture inputs, not expert model judgments |
| Conservative rules parser | Reproducible requirements, visible unsupported language | Limited natural language; no LLM connected |
| Fixture catalog behind a protocol | Repeatable development without vendor credentials | No live discovery or independent empirical validation |

```text
Browser: request, comparison, evidence, timeline
   |
FastAPI: JSON validation + browser ownership
   |
Orchestrator
   |-- requirements parser
   |-- CatalogProvider -> FixtureCatalog
   |-- compatibility / quality / value evaluators
   |-- decision policy -> bounded lookup -> reassessment
   |
SQLite: complete session snapshots with retained decision history
```

## Data and decision boundaries

- `domain/models.py` defines the common language used by the API, provider, evaluators, and persistence. Prices use decimal arithmetic. No payment authorization field is accepted in a shopping request.
- `domain/requirements.py` understands a small grammar: keyboard, one OS, wireless/mechanical, USD budget, and typing quality/value preferences. Unknown words, negations, unsupported currency, wired-only requests, and ambiguous limits lead to `ASK`. No numeric currency conversion is attempted. Balanced weights are the explicit default when neither preference dominates.
- `providers/catalog.py` returns three fictional products and evidence. The fixture JSON keeps the inputs reviewable. Its explicit review correction is only added to session evidence by investigation. All fixture records, including the correction, are publicly inspectable through the local source endpoint; this is a demonstration, not a hidden benchmark.
- `domain/evaluation.py` runs the three specialists. A product's preference score is independent of whether hard requirements are sufficiently supported. A failed budget or contradicted required claim excludes a product. Missing/conflicting required evidence keeps it unresolved.
- `domain/policy.py` chooses `ASK`, `INVESTIGATE`, `RECOMMEND`, or `ABSTAIN`. It never returns a payment action. It investigates only candidates that could outrank the best supported option, have unresolved required claims, and have a lookup available.
- `orchestrator.py` coordinates those steps. A lookup costs one unit even if it fails. Attempted candidate/claim pairs are never retried automatically. Each decision includes its assessment snapshot, remaining budget, and policy version.
- `persistence.py` scopes sessions to a browser secret's hash and serializes modifications. Concurrent `/run` retries cannot duplicate the investigation. Network calls must not be added inside this database transaction; the next provider integration should introduce short job reservations first.

## Scores and evidence

The quality score is a declared fictional typing rating. The value score is `max(0, 100 × (budget − price) / budget)`. Suitability is a weighted sum: typing-first = 80% quality / 20% value, balanced = 60% / 40%, value-first = 30% / 70%. Budget eligibility is checked independently, including the difference between “under” and “up to.” Prices are illustrative catalog prices; real tax and shipping are not calculated.

An evidence claim is `supported`, `contradicted`, `conflicting`, or `unknown`. Records are grouped by source identity. Copying a source 100 times does not improve its standing. A correction can supersede an earlier record only for the same candidate, claim, and source group, with an explicit correction reason. The original record remains visible. These correction links are curated fixture inputs; we have not implemented reliable automatic detection of corrections on the web.

Investigation priority is the possible utility improvement over the best supported option, divided by a one-unit cost. For the one available lookup, uncertainty and expected information gain are assumed to be one. This is a documented heuristic with deliberately simple assumptions, not estimated monetary VOI or a calibrated probability. It does not model interactions among several unresolved claims.

Transaction risk is currently represented only by explicit blockers and limitations. There is no quantified risk estimator, purchase manifest, trust gate, or checkout adapter yet.

## Local security boundaries

The server binds to loopback by default. An opaque HttpOnly, SameSite=Strict cookie identifies the local browser; the database stores its hash. Other browsers cannot retrieve or run that session. HTTPS deployments would set Secure cookies automatically, but this local prototype is not deployment-ready authentication.

State-changing routes require JSON and reject cross-origin requests. Hosts are restricted to localhost, 127.0.0.1, and the test host. No permissive CORS is enabled. The UI renders data as text rather than HTML, and content security headers restrict scripts to local files. Fixture text never gets evaluated as code or fed into an authorization flow.

There are no payment endpoints, live provider calls, credential logging, or external assets in the UI. `.env` and database files are excluded from Git. There is no automatic `.env` loading; export enabled configuration explicitly. Before deployment, add real authentication, secure origin configuration, retention/deletion controls, rate limits, and production error handling.

## Next implementation boundary

1. Introduce a model-provider adapter with validated structured output, timeouts, and fixtures. Keep the deterministic parser as a visible fallback; surface unsupported requirements and ask for confirmation of ambiguous parsing.
2. Integrate Channel3 if available, preserving product/offer identities and provenance. A returned listing must not imply checkout support.
3. Implement immutable purchase manifests and deterministic comparison before introducing the PayPal Sandbox adapter. Require exact approval, then supported buyer approval and server verification. Never infer payment authorization from evidence or a model response.
4. Exercise actual PayPal sandbox success/cancellation/failure with a controlled merchant. Until that is verified, the project must not claim that the hackathon MVP is finished.

Framework references consulted: [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/) and [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/).
