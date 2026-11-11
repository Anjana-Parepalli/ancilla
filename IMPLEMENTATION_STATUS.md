# Ancilla — Implementation Status

**As of:** 2026-11-11  
**Project:** PayPal AI Hackathon 2026  
**Purpose:** Handoff record of implemented functionality, verified behavior, temporary measures, known issues, and next priorities.

> **Authority:** `PRODUCT_SPEC.md` defines intended product requirements; `ARCHITECTURE.md` defines target engineering boundaries. This file records implementation status, not new requirements. The latest repository is the source of truth for code. Statements below reflect the files shared and tests reported during the development conversation; they are **not** a fresh end-to-end audit of a newly checked-out repository.

## 1. Executive summary

Ancilla is a general-purpose, risk-aware AI shopping agent. The intended differentiator is deciding when to **RECOMMEND**, **ASK**, **INVESTIGATE**, or **ABSTAIN** based on decision-relevant uncertainty, utility, and action risk. Channel3 is mandatory for live product discovery; Gemini is the initial LLM; KERNEL is intended for genuine browser investigation; PayPal Sandbox is intended for explicitly authorized controlled-offer checkout.

**Current functional slice:** natural-language request → Gemini requirement extraction → live Channel3 discovery → deterministic budget checks → optional Gemini catalog-claim assessment → combined product assessments → progressive browser display. SQLite persists browser-owned live-shopping snapshots and assessment state.

**Not yet implemented in the live workflow:** decision policy, genuine KERNEL investigation, independent evidence collection and before/after investigation trace, controlled PayPal Sandbox checkout, Elastic evidence search, AG Studio integration, and public deployment.

## 2. Implemented components

| Component | Observed/reported status | Notes |
|---|---|---|
| FastAPI application | Implemented | `backend/app/main.py`; both legacy fixture and live shopping routes remain. |
| Gemini interpretation | Implemented and live-tested | `GeminiClient.interpret()` produces structured `ShoppingRequirements`. |
| Channel3 discovery | Implemented and live-tested | Real catalog products/offers; not restricted to keyboards. |
| Canonical requirements model | Implemented | `backend/app/domain/requirements.py`; legacy parser still coexists in that module. |
| Product/offer/variant models | Implemented | `backend/app/domain/products.py`; offer prices use `Decimal`. |
| Budget assessment | Implemented and tested | Offer-level price/currency checks; no silent cross-currency comparison. |
| Budget-constraint deduplication | Implemented and tested | Conservative regex normalization of common duplicate budget phrases. |
| Catalog feature/preference assessment | Implemented and tested | Gemini batch assessment; exact product/claim coverage checks. |
| Catalog field-reference validation | Implemented and tested | Validates allowable field paths and existence, **not semantic entailment**. |
| Combined candidate assessment | Implemented and tested | Merges catalog claims with deterministic checks; tracks catalog evidence origin. |
| Progressive browser workflow | Implemented; user-reported working | Discovery results appear before deeper Gemini analysis; compact expandable cards and feasibility ordering. |
| Browser-owned SQLite snapshots | Implemented and tested | `LiveShoppingRepository` stores requirements, products and assessments. |
| Assessment reservations | Implemented and tested | Atomic `discovered → assessing → assessed`; version checks reject stale saves. |
| Failed-assessment release | Implemented; tests reported passing | Releases `assessing → discovered` for retry when handled exceptions occur. |
| Lavender UI | Implemented; user-reported improved | White/lavender design, vertical brief/results layout, readable typography. |

## 3. Important code locations

- `backend/app/main.py`: FastAPI routes, cookie ownership, middleware, legacy fixture initialization, live shopping endpoints.
- `backend/app/services/shopping.py`: `ShoppingService.discover()`, `assess()`, and compatibility `search()`.
- `backend/app/services/assessment.py`: deterministic candidate/budget assessment.
- `backend/app/services/catalog_assessment.py`: catalog field-path resolution and merge logic.
- `backend/app/domain/requirements.py`: `ShoppingRequirements` and temporary legacy parsing code.
- `backend/app/domain/products.py`: `Product`, `Offer`, `Price`, `Variants`.
- `backend/app/domain/assessment.py`: claim status, feasibility, evidence origin, candidate assessment.
- `backend/app/domain/catalog_assessment.py`: Gemini catalog assessment response contracts.
- `backend/app/providers/gemini.py`: structured interpretation and catalog assessment.
- `backend/app/providers/channel3.py`: live product search.
- `backend/app/persistence.py`: `SessionRepository` (legacy) and `LiveShoppingRepository` (live).
- `frontend/index.html`, `frontend/app.js`, `frontend/styles.css`: browser shopping experience.
- `backend/tests/`: deterministic tests; root-level manual scripts should be reviewed/migrated.

## 4. Current live API flow

1. `POST /api/shopping/discover`: Gemini extracts requirements; Channel3 searches; deterministic assessments are computed; a browser-owned snapshot is saved with status `discovered`.
2. Browser renders the initial products and assessments.
3. `POST /api/shopping/{snapshot_id}/assess`: retrieves snapshot; reserves it atomically (`assessing`); calls Gemini **outside** a SQLite write transaction; merges catalog claims; saves result (`assessed`).
4. `GET /api/shopping/{snapshot_id}`: retrieves persisted snapshot for the same browser owner.
5. On handled assessment failure, release reservation and preserve discovered products for retry.

The older `POST /api/shopping/search` still runs the combined flow; old fixture-session endpoints remain. Do not mistake these for a unified final production architecture.

## 5. Performance and provider reliability

- A previously reported successful lightweight request took **1.45 s Gemini interpretation + 1.83 s Channel3 = 3.28 s total**.
- A later full catalog-assessment run took **8.04 s interpretation + 2.25 s discovery + 12.23 s assessment = 22.52 s**. These are single observations, not latency guarantees.
- Gemini 3.8 Flash produced severe latency (~300 s), 504 deadline errors, and client timeouts during diagnosis.
- Gemini 2.5 Flash returned a 404 stating it was unavailable to new users for that account.
- Gemini 3.5 Flash-Lite succeeded and became the working configured model; later Gemini catalog analysis intermittently returned **503 UNAVAILABLE / high demand**, followed by a successful retry.
- `GeminiClient` was configured with a **20,000 ms HTTP timeout and one attempt**. Keep model selection configurable with `MODEL_NAME`; avoid unbounded retries and unnecessary live calls.
- The progressive UI improves time-to-first-products but does not inherently reduce total model processing time.

## 6. Temporary measures and technical debt

| Area | Current approach / issue | Follow-up | Priority |
|---|---|---|---|
| Legacy keyboard runtime | Fixture catalog, keyboard parser, old orchestrator/models/policy/routes remain. | Audit imports/tests; retire after live replacements are verified. | P1 |
| Gemini selection | `gemini-3.5-flash-lite` currently works; 3.8 Flash had serious latency. | Preserve configuration; monitor reliability. | P0 reliability |
| Gemini retry/error behavior | Short timeout and one attempt; occasional 503 capacity errors. | Explicit temporary-failure handling, bounded backoff, no retry storms. | P0 |
| Budget numeric type | Requirements budget still `float`; offer price `Decimal`. | Move authoritative monetary values to `Decimal`/minor units; validate serialization. | P0 before checkout |
| Duplicate budget constraints | Regex removes common standalone duplicates. | Avoid brittle phrase handling; consider typed constraints when warranted. | P1 |
| Channel3 price filter | `max_price=None` to avoid unsafe currency assumptions. | Verify actual filter currency semantics; preserve cross-currency uncertainty. | P1 |
| Catalog evidence | Gemini interprets Channel3 descriptions/features/attributes. | Do not call catalog support independent verification. | P0 |
| Evidence validation | Field references are checked for existence, not whether text truly entails the claim. | Preserve actual excerpts, provenance, timestamps; validate semantics conservatively. | P0 |
| Evidence model | `EvidenceOrigin` is a coarse enum; source URLs are limited. | Add claim/product/variant/offer-scoped evidence records for KERNEL. | P0 |
| Feasibility | `satisfied` means no unresolved/violated hard constraints under current checks. | Do not equate with recommendation, independent confidence or purchase readiness. | P0 |
| Product identity | Product IDs used for assessment mapping. | Handle duplicates, variants and retailer-offer scope explicitly. | P0 before checkout |
| Product ordering | UI sorts satisfied → unresolved → violated. | Add relevance/preferences/evidence-aware ranking without fake confidence scores. | P1 |
| Assessment reservations | Atomic reservation/versioning; handled failures release. | Add lease expiry/crash recovery; verify release failure handling. | P0 reliability |
| SQLite repositories | Separate legacy and live repositories/tables. | Consolidate only when legacy runtime is retired. | P1 |
| API duplication | Combined `/api/shopping/search` and staged endpoints coexist. | Choose one documented production path; retain compatibility only as needed. | P1 |
| Error exposure | Some older routes include raw exception text. | Sanitize public responses; log internal details server-side. | P0 security |
| Public API protection | Browser cookie ownership and origin checks exist, but not complete abuse protection. | Add rate limiting, auth/session controls and deployment protections before public access. | P0 security |
| Frontend session recovery | Snapshot retrieval endpoint exists, but automatic refresh restoration is not implemented. | Restore active snapshot when useful. | P1 |
| Product images/CSP | External HTTPS image allowance was proposed; image mapping and loading need verification. | Confirm actual Channel3 image fields, image errors and safe host policy. | P1 |
| UI evidence | Collapsible assessment details show explanations, not complete source excerpts. | Add inspectable provenance and investigation timeline. | P0 differentiator |
| Root-level scripts | Manual `test_gemini.py`, `test_channel3.py`, `test_channel3_client.py`, `test_shopping.py` were present. | Convert valuable probes to opt-in integration tests; remove duplicates. | P1 |
| Temporary diagnostic | `diagnose_gemini.py` was created during debugging. | Remove if still present. | P2 |

**Potential correctness checks for the next audit:** The budget evaluator treats an affordable listed offer as budget-supported without fully validating availability; exact price/variant/offer selection must be revalidated before checkout. Catalog field-reference validation is structural only. Confirm that failed assessment release occurs in the actual latest `main.py` and that `assessing` snapshots can recover after process crashes.

## 7. What is NOT yet implemented

- Live decision policy selecting `RECOMMEND`, `ASK`, `INVESTIGATE`, `ABSTAIN`.
- Decision-aware prioritization of uncertainty and explicit stopping logic.
- Real KERNEL browser investigation, independent sources, evidence timestamps and provenance groups.
- Before/after investigation assessments and user-visible investigation timeline.
- Controlled demo-merchant offer mapping and PayPal Sandbox order creation, approval, verification and idempotent capture.
- Meaningful Elastic evidence indexing/retrieval and AG Studio/AG Grid explainability views.
- Render deployment and public endpoint hardening.
- A comprehensive behavioral evaluation of unseen requests, conflicting claims, duplicate listings, provider outages and changing prices.

## 8. Next implementation order

1. **P0 — Decision policy:** Build a small, transparent, deterministic heuristic choosing among `RECOMMEND`, `ASK`, `INVESTIGATE`, `ABSTAIN`; keep utility, epistemic uncertainty and action risk separate. No fabricated calibrated probabilities.
2. **P0 — KERNEL investigation:** Investigate genuinely decision-relevant unknowns; store attributable external evidence and show before/after decisions. Do not script success.
3. **P0 — PayPal Sandbox checkout:** Controlled merchant offer only, immutable exact purchase manifest, explicit approval, price/variant/merchant verification, idempotent capture. No arbitrary Channel3 retailer purchase through Ancilla's merchant account.
4. **P0 — Reliability/security:** Close consequential evidence/identity/authorization gaps, add reservation crash recovery, sanitize errors and protect credit-consuming endpoints before deployment.
5. **P1 — Sponsor polish/deployment:** Meaningful Elastic and AG Studio integration, Render deployment, UX refinements, reproducible judge demo.
6. **P1/P2 — Cleanup and research polish:** Retire obsolete fixture runtime safely, consolidate redundant paths, optional broader evaluation only after functional MVP.

The hackathon MVP takes priority over speculative refactors, new frameworks, sophisticated probability models, or publication-grade research.

## 9. Testing and verification policy

- Most tests should use mocked Gemini, Channel3, KERNEL and PayPal responses and consume **no API credits**.
- Live smoke tests should be explicit, low-volume, and rate-limit aware.
- Test requirements extraction, currency mismatch, multiple offers, missing attributes, invalid evidence references, duplicate product IDs, ownership, reservation/version behavior, failed assessments, decision rules, investigation bounds and payment approval/idempotency.
- Run `python -m pytest -q`, `python -m ruff check backend`, and `node --check frontend/app.js` after relevant changes.
- Browser-test discovery-before-assessment, error preservation, loading states, image behavior and readable comparison cards.
- Passing tests reported in the previous chat do not substitute for a fresh run on the current checkout.

## 10. Git and handoff guidance

At the last confirmed Git-history inspection, `main` already contained the earlier `feature/live-channel3-agent` work; `feature/llm-shopping-workflow` was ahead of `main` with newer changes. The user planned to merge the verified workflow, retire the branch and create `feature/uncertainty-aware-agent`. **Verify the actual current branches and merge state; do not assume these operations have already happened.**

Track source, tests, `PRODUCT_SPEC.md`, `ARCHITECTURE.md`, this status file, dependency manifests and `.env.example`. Do not track `.env`, API keys, `.venv`, SQLite runtime databases, caches or temporary scripts. Review staged changes for secrets.

For a new ChatGPT conversation: attach the latest repository ZIP, `PRODUCT_SPEC.md`, `ARCHITECTURE.md` and this file. Treat the specifications as intended requirements, this file as historical status, and the current source/tests as evidence of implementation. Inspect actual dependencies before modifying or deleting code. Continue manually in small, tested milestones; prioritize the decision policy, real KERNEL investigation and PayPal Sandbox checkout.
