# Ancilla — MVP Architecture

**Status:** Target architecture and engineering boundaries, not a claim about current implementation.  
**Updated:** 2026-11-08  
**Companion:** `PRODUCT_SPEC.md` defines authoritative product requirements.

## 1. Architectural goal

Build the **smallest coherent, working** general-purpose shopping agent using live Channel3 product discovery, an LLM, targeted KERNEL investigation, and authorized PayPal Sandbox checkout. Retain the useful FastAPI/Pydantic/SQLite foundations where feasible; avoid a parallel legacy keyboard architecture, premature frameworks, and speculative abstractions.

```text
Browser UI (shopping, comparisons, evidence timeline, checkout approval)
                            |
                     FastAPI API
                            |
                Shopping / Agent Orchestrator
                  /       |          \
       LLM interpreter  Channel3       Evidence / evaluation
       (Gemini adapter) (live catalog)    |          |
                                       KERNEL     Elastic (when enabled)
                                           \      /
                                  Uncertainty + decision policy
                                             |
                              RECOMMEND / ASK / ABSTAIN
                                             |
                          Explicit user approval + purchase manifest
                                             |
                              Deterministic transaction trust gate
                                             |
                              PayPal Sandbox Orders / verification

Session state, evidence, decisions, approvals, audit events: persistence
Hosting: Render; rich decision views: AG Studio / AG Grid
```

The diagram shows conceptual responsibilities, not a mandate for separate processes or microservices. A single Python backend is sufficient.

## 2. Layer boundaries

### Domain (`backend/app/domain/`)

Provider-independent Pydantic models and pure decision/validation logic. Examples: `ShoppingRequirements`, `Product`, `Offer`, `Variant`, `Evidence`, `ClaimAssessment`, `DecisionRecord`, `PurchaseManifest`. Domain code **must not import** Gemini, Channel3, KERNEL, Elastic or PayPal SDKs.

### Providers (`backend/app/providers/`)

Small adapters that speak to external services and normalize their responses:

- `GeminiClient`: model-specific inference; structured requirement extraction and later grounded reasoning. Its name should remain vendor-specific **inside the adapter**.
- `Channel3Client`: mandatory product search and product details; preserves original IDs and offers.
- `KernelClient`: actual browser investigation with source URLs and failure reporting.
- `ElasticEvidenceStore` (when enabled): evidence indexing/search; not a payment authority or sole source of truth.
- `PayPalSandboxClient`: orders, verification and capture; no client secret in frontend.

Only introduce lightweight `Protocol` interfaces at boundaries that benefit from test doubles or replaceable implementations. E.g. `RequirementInterpreter` and `ProductCatalog`. **Channel3 remains the mandatory configured catalog**; an interface does not imply seeking alternate sponsors.

### Services (`backend/app/services/`)

Coordinate domain logic and providers without embedding vendor-specific details. `ShoppingService` should depend on an `llm`/`interpreter` capability and a `catalog` capability, not attributes called `gemini` or `channel3` in generic business logic. Instantiate concrete adapters in a single application composition root (FastAPI startup/factory), not inside every service method.

### API (`backend/app/main.py` or routes)

Validate requests, enforce session ownership/authentication and API protections, call services, serialize results, and return meaningful HTTP errors. Keep endpoint handlers thin. Never perform long network calls inside an open SQLite write transaction.

### Persistence

SQLite is acceptable for the local MVP. Persist session ownership, requirements, candidate references, evidence, investigation outcomes, decisions and checkout audit events. Consider migration only if actual deployment concurrency requires it. Elastic may index evidence but should not replace authoritative approval/payment records.

### Frontend

Start with a usable category-independent request form, product cards, comparisons, uncertainty indicators and investigation timeline. Incorporate AG Studio meaningfully when the core path works. The frontend must not assume keyboard-specific fields or a fixed catalog. Payment approval UI must show the exact approved offer/total and clearly distinguish sandbox transactions.

## 3. Core data contracts

Keep models concise and aligned with **observed Channel3 responses**, allowing nullable/missing fields and unknown category attributes.

- **ShoppingRequirements:** raw request, search query, budget and currency (optional), hard constraints, ranked soft preferences, clarifications. Do not infer USD merely because a numeric budget exists.
- **Product:** Channel3 ID, title, description, brand(s), category/path, images, key features, structured attributes, variant information, available offers. Preserve source product ID; do not assume it uniquely identifies an entire product family.
- **Offer:** retailer/domain, source URL, availability, condition, currency, price and other provided terms. A product may have multiple offers.
- **Variant:** option names, values, selected choice and linked Channel3 product IDs. Variants can have different product IDs and offer terms.
- **Evidence:** specific claim, product/variant/offer scope, source URL/publisher, observed excerpt or field, acquisition timestamp, acquisition method, supporting/contradictory/unknown relation and provenance group.
- **ClaimAssessment:** supported, contradicted, conflicting, unknown or insufficient evidence; explain basis without inventing calibrated probabilities.
- **CandidateAssessment:** hard-constraint feasibility, preference/utility assessment, relevant unknowns and possible failure consequences. Distinguish ranking from confidence.
- **InvestigationAction / DecisionRecord:** target claim, reason, selected tool, resource usage, evidence gained, before/after assessments and chosen next action.
- **PurchaseManifest / PaymentRecord:** exact product/variant, controlled merchant offer, quantity, currency, total (including tax/shipping where applicable), approval timestamp/expiry, idempotency key, PayPal order/capture IDs and server-verified status.

**Money:** Use `Decimal` or integer minor units for authoritative amounts, especially PayPal. Do not use binary floating-point to authorize a payment. Validate currency and price filter semantics; a non-USD budget must not be silently passed as a USD numeric filter.

**Source trust:** Channel3 descriptions and structured attributes are useful catalogue data, **not automatically independently verified evidence**. Preserve claims and provenance; treat external pages and model output as untrusted inputs.

## 4. End-to-end execution flow

1. API accepts a natural-language shopping request and associates it with a session.
2. LLM interpreter returns validated structured requirements. Invalid or empty outputs cause a controlled retry/failure, not fabricated values.
3. Orchestrator formulates Channel3 searches and retrieves live candidates; validates IDs, offers, currencies and availability. Search can be refined based on relevance and constraints.
4. Candidate assessment checks verifiable hard constraints, soft preferences and important unknowns. Missing ratings or attributes remain missing.
5. Decision policy chooses `ASK`, `INVESTIGATE`, `RECOMMEND` or `ABSTAIN`. The LLM can suggest an investigation, but the policy enforces budgets and safety rules.
6. For `INVESTIGATE`, KERNEL retrieves real evidence; source records and timestamps are saved; the agent reassesses and can continue until a reasoned stop or operational ceiling.
7. UI presents alternatives, evidence links, uncertainty, decision history and any recommendation.
8. For a controlled purchasable demo offer only, server creates an exact immutable manifest. User explicitly approves; server validates merchant/product/variant/amount/expiry, creates PayPal Sandbox order, verifies approval and details, and captures idempotently. Any material change requires fresh approval.

A fixed `LLM → Channel3` sequence is an initial functional slice, **not yet the complete autonomous agent**. Add tool selection and investigation after the core search works.

## 5. Investigation and stopping

Use a practical decision-aware heuristic, not a research-grade value-of-information estimator. Example prioritization factors: constraint criticality, whether resolution could change the preferred candidate, uncertainty/evidence quality, expected usefulness of the investigation, cost and latency. Log the reason and outcome. Do not guarantee that investigating will change the recommendation.

Keep **operational ceilings** (model requests, tool calls, time, spending) configurable as safety backstops. Do not conflate them with the **decision policy's** ordinary stop criterion. A `.env` value is configuration, not a mathematical constant; avoid hidden hardcoded limits such as a schema maximum of three unless deliberately justified.

Gemini's free-tier RPM and other quotas require backoff and explicit rate-limit errors; do not blindly retry in tight loops. Use mocked model/provider outputs for most tests to conserve credits.

## 6. Configuration and credentials

Keep `.env.example` with **placeholder names only**; `.env` is local and Git-ignored. Load environment variables consistently through one simple configuration layer or explicit process environment. Never put keys in source, client JavaScript, prompts, logs or Git history.

Illustrative names (actual support must match implementation):

```dotenv
MODEL_PROVIDER=google
MODEL_NAME=
MODEL_API_KEY=
CHANNEL3_API_KEY=
KERNEL_API_KEY=
ELASTIC_URL=
ELASTIC_API_KEY=
PAYPAL_ENV=sandbox
PAYPAL_CLIENT_ID=
PAYPAL_CLIENT_SECRET=
ANCILLA_DATABASE_PATH=
MAX_INVESTIGATION_STEPS=
MAX_MODEL_CALLS=
```

Render deployment credentials and AG Studio licensing follow their respective official setup procedures; do not assume they must be read as server-side secrets. Do not log entire provider responses if they may contain sensitive values.

## 7. Minimal API surface (illustrative)

- `GET /api/health` — health and enabled capability status without secrets.
- `POST /api/shopping/search` or session-oriented equivalent — interpret request and discover live products.
- `GET /api/sessions/{id}` and `GET /api/sessions/{id}/events` — state and trace, ownership checked.
- `POST /api/sessions/{id}/investigate` or orchestrated run — bounded targeted investigation.
- `POST /api/sessions/{id}/approve` — authorize immutable manifest.
- `POST /api/checkout/orders` and capture/status endpoints — PayPal Sandbox, verified server-side.

Reuse existing endpoints if sensible. Do not preserve fixture endpoints as production routes merely for backwards compatibility with the old demo. Public API routes that consume sponsor credits require authentication/session controls, throttling and abuse protection before deployment.

## 8. Codebase cleanup policy

**Audit before deleting.** Retain useful FastAPI setup, Pydantic validation, SQLite session ownership, provenance concepts, timeline and safety logic. Remove or replace keyboard-specific parser, typed keyboard-only claims, fictional product catalog in runtime, scripted investigation, keyboard-specific evaluators, keyboard UI and obsolete tests. Fixtures may remain in test directories for deterministic tests.

Avoid `requirements_v2.py`, duplicate `ShoppingRequirements` definitions, parallel old/new orchestrators and empty speculative modules. Prefer **one canonical** `domain/requirements.py`, one product model family and one active shopping flow. Refactor dependent imports and tests in the same change. Keep existing source control history as the rollback path.

**Dependency hygiene:** `pyproject.toml` declares direct dependencies; `requirements.lock` records reproducible installed versions, including transitive dependencies. Update both whenever introducing a dependency, verify in the project's virtual environment, and commit the changes with the feature. Do not assume an arbitrary `pip freeze` from a contaminated environment is a clean lock.

## 9. Testing strategy and milestone gates

**A. Deterministic tests:** domain schemas, requirement interpretation contract, missing fields, duplicate/variant handling, currency mismatches, constraints, decision/stopping rules, ownership, approval, idempotency. Use test doubles for LLM, Channel3, KERNEL and PayPal.

**B. Live smoke tests:** low-volume Gemini structured extraction and Channel3 searches in unrelated categories; KERNEL investigation on a real unresolved claim; PayPal Sandbox approval/cancel/capture. Rate-limit aware and never required on every unit-test run.

**C. Browser tests:** user can submit arbitrary supported requests, see real offers, inspect evidence and use the controlled checkout flow. Check CSP, external images, loading/error states and responsive layout.

**D. Small behavioral evaluation:** unseen requests, conflicting claims, irrelevant uncertainty, no suitable products, missing preferences, duplicate listings, unavailable tools and changing prices. Compare against a simple single-pass recommendation if time allows; no publication-grade study required.

**Recommended milestone order:**

1. Clean obsolete runtime assumptions **without breaking** verified Gemini + Channel3 search.
2. Connect Gemini interpretation + Channel3 discovery into one FastAPI/browser path.
3. Add grounded comparison, honest uncertainty and useful recommendation/ask/abstain behavior.
4. Add genuine KERNEL investigation and before/after decision trace.
5. Add controlled PayPal Sandbox purchase authorization and verification.
6. Add meaningful Elastic/AG Studio functionality, Render deployment, polish and demo verification.

Test each milestone before moving on; commit and push focused, verified changes to a feature branch and merge intentionally. Do not count test quantity as evidence of agent intelligence.

## 10. Current state and next-chat instructions

Based on the user's latest reported tests (not a fresh audit of the next ZIP):

- **Verified by user:** live Channel3 searches for headphones and office chairs; category-independent Pydantic validation; FastAPI `/api/products/search`; Gemini structured request interpretation.
- **Proposed but not necessarily implemented:** `ShoppingService` combining Gemini and Channel3; protocol cleanup; migration away from legacy fixture runtime.
- **Legacy state to inspect:** keyboard-specific models, fixture orchestrator, scripted investigation, frontend and tests.
- **Not yet demonstrated:** complete LLM + Channel3 browser flow, live KERNEL investigation, Elastic, AG Studio, PayPal Sandbox, deployment.

In the next conversation, inspect the **newly uploaded ZIP** as the code source of truth. Treat `PRODUCT_SPEC.md` and this document as intended requirements. Do not treat Codex's README or old tests as authoritative product requirements. Identify actual imports/dependencies and propose the **smallest safe cleanup** before giving deletion commands or writing replacement modules.
