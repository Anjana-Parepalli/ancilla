# Ancilla

**Risk-aware autonomous commerce through decision-focused uncertainty reduction.**

> **Status:** First local fixture-backed research slice implemented. The full hackathon MVP, live AI/product integrations, and PayPal Sandbox checkout are still planned.

## Start here — implementation status

**Implemented:** a FastAPI backend, browser interface, validated typed contracts, a conservative rules-based request parser, three fictional keyboards, claim-level evidence with local source links, compatibility/quality/value evaluators, separate utility and feasibility assessments, a bounded investigation policy, before/after decision history, browser-owned SQLite sessions, and automated checks.

**Current milestone:** review the first research experience and its conceptual walkthrough. Browser visual verification remains pending because local browser access was declined during implementation. Automated API and domain checks pass.

**Planned:** a model adapter for broader language understanding, Channel3 discovery, live investigation, robust quantified risk assessment, immutable purchase manifests, authorization/trust gate, real PayPal Sandbox checkout, deployment, open-source license selection, and the baseline evaluation study. A fixture recommendation does not imply a purchase or successful sponsor integration.

### Verified progress — October 29, 2026

The project is a **local research prototype using fictional test data**, not yet the full AI commerce MVP. The current implementation was checked against this status, and the automated checks were rerun on the date above.

| Capability | What works now | Current limit |
|---|---|---|
| Understand a shopping request | Extracts a USD budget, macOS/Windows requirement, wireless/mechanical requirements, and typing-quality/value preference; flags missing or unsupported requirements | Explicit parsing rules, not an LLM; keyboards only |
| Compare candidates | Loads three fictional keyboards and evaluates compatibility, quality, and value | No live catalog, real ratings, or external product discovery |
| Assess evidence | Tracks source records, groups copied sources, distinguishes unknown/conflicting/supported/contradicted claims, and retains corrections | Curated fixture evidence; no web extraction or calibrated probabilities |
| Investigate selectively | Chooses a decision-relevant unresolved claim, spends a bounded lookup, reassesses, and records before/after states | One scripted macOS compatibility correction; no live search/browser investigation |
| Decide when to stop | Implements `INVESTIGATE`, `ASK`, `RECOMMEND`, and `ABSTAIN`; respects research limits and avoids repeat lookups | Heuristic policy; no demonstrated superiority over baseline methods |
| Preserve sessions | SQLite stores requests, evidence, decisions, and timeline events; browser ownership and concurrent retries are tested | Local anonymous browser identity, not production account authentication |
| Show the reasoning | Browser interface includes the request, comparison cards, evidence links, decision panel, and timeline | Interface code is implemented; visual layout and browser click-through remain unverified |
| Complete a purchase | Checkout is explicitly unavailable | Purchase manifest, authorization, trust gate, PayPal orders/capture, and payment verification are not implemented |

**Reproducible example:** for the default macOS keyboard request under $150, Boreal S68 is initially the best supported option. One fixture lookup resolves Alder M75's compatibility conflict, and the recommendation changes to Alder. A budget under $80 produces `ABSTAIN`; a missing budget produces `ASK`; zero research allowance retains the supported Boreal recommendation.

**Verification:** 54 tests pass, lint passes, and all 21 Python files pass the formatting check. Tests cover domain behavior and API flows, including persistence, ownership, failed/mismatched investigations, and concurrent retries. The test client emits one documented dependency deprecation warning. JavaScript passed an offline syntax check during initial implementation; browser visual verification is still pending.

**Next milestones:** verify the browser experience, add validated model-based request understanding and live discovery, then implement exact purchase authorization and PayPal Sandbox checkout. The benchmark study, deployment, license, and submission artifacts remain outstanding.

### Run locally

From this `Ancilla` directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open [the local demo](http://127.0.0.1:8000). Python 3.11+ is required; this installation was tested with Python 3.14.8. No keys or external services are needed. Products, prices, publishers, excerpts, and ratings in this slice are fictional and clearly disclosed.

- [Conceptual walkthrough: what each step implements and why](docs/walkthrough.md)
- [Architecture and deliberate limitations](docs/architecture.md)
- [Run commands, demo sequence, API, and verification](docs/demo.md)
- [Evaluation status and remaining work](docs/evaluation.md)

Run checks with `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .`, and `.venv/bin/ruff format --check .`.

---

The sections below describe the **target project specification**. Use the status above to distinguish existing functionality from planned work.

Ancilla is a model-agnostic AI shopping agent that finds products, evaluates evidence, investigates decision-relevant uncertainty, and helps a user complete a safe, authorized purchase through **PayPal Sandbox**. It is being built for the [PayPal AI Hackathon 2026](https://paypalaihackathon.devpost.com/), whose submission deadline is **November 12, 2026, at 12:00 PM PST**.

## 1. Product thesis

Conventional shopping agents may retrieve products and recommend or buy one. Ancilla asks a harder question: **is the evidence sufficient to justify this particular purchase, and is another investigation worth its cost?**

Its differentiator is a *decision-aware, budget-constrained evidence-acquisition policy* connected to a transaction trust gate. Ancilla does not minimize uncertainty indiscriminately: it prioritizes uncertainties that could change the optimal purchase or cause financial harm.

The project combines existing ideas; research novelty is **not assumed**. Demonstrate value empirically against simpler baselines.

## 2. Intended user experience

Example: “Find a wireless mechanical keyboard compatible with macOS, under $150, prioritizing typing quality.”

1. Parse user requirements into hard constraints, soft preferences, and missing information.
2. Discover 3–5 candidate products and their seller/offer details.
3. Extract important product claims, with provenance and supporting/contradictory evidence.
4. Estimate product utility **separately** from uncertainty and transaction risk.
5. If a decision-relevant claim is unresolved, select a bounded investigation (search another source, inspect an official specification, consult a specialist evaluator, or ask the user).
6. Reassess candidates, show which evidence changed the decision, and explain remaining uncertainty.
7. Recommend, ask for clarification, abstain, or prepare an authorized sandbox purchase.
8. Before checkout, validate the final product, variant, seller, currency, price, quantity, and approval against an immutable purchase manifest. Execute only a supported PayPal Sandbox checkout flow.

The UI should expose *why* the agent investigated and *why* it did or did not proceed. It must never suggest that confidence values are calibrated if they have not been validated.

## 3. Scope and priorities

### P0 — Working end-to-end MVP (must ship)

- One well-defined product category (initially keyboards or headphones), with 3–5 candidates.
- Natural-language shopping request and structured requirements.
- Product discovery via Channel3 **if accessible**, with a deterministic fixture-backed fallback for development and judge demos.
- Claim-level evidence records with citations/URLs, source identities, timestamps, and conflicts.
- Two or three specialist *evaluators* (e.g., compatibility, quality, value), coordinated by one orchestrator; they can be ordinary functions/model calls, not independently deployed agents.
- An uncertainty/utility/risk assessment and bounded investigation loop.
- A decision policy choosing `INVESTIGATE`, `ASK`, `RECOMMEND`, or `ABSTAIN`; a `PROCEED_TO_CHECKOUT` transition must additionally satisfy the trust gate.
- A clearly visible before/after investigation trace.
- Working PayPal Sandbox checkout for a **controlled demo merchant/catalog item**, with explicit user authorization and server-side verification. Never imply that Channel3 search results can automatically be purchased from arbitrary third-party retailers through PayPal.
- Automated tests, usable setup instructions, and a functional demo.

### P1 — Add if P0 is reliable

- KERNEL browser investigation, with source attribution and cost limits.
- Elastic hybrid search/indexing for evidence retrieval and deduplication.
- Render deployment and background jobs.
- AG Grid evidence/decision inspector.
- Evaluation harness comparing baselines and Ancilla on controlled test cases.

### P2 — Only if time permits

- Dempster–Shafer evidence fusion as an experimentally justified alternative to a simpler probabilistic model.
- More product categories, richer multi-agent orchestration, explicit monetary information purchases, advanced preference elicitation, and additional sponsor integrations.

**Out of scope:** arbitrary merchant checkout, real-money autonomous payments, agent-to-agent negotiation, real escrow, scraping sites against their terms, a generalized multi-agent platform, and a claim of production-grade fraud prevention.

## 4. Suggested architecture (model and framework agnostic)

```text
Web UI (React/Next.js or another suitable framework)
       |
Python API (FastAPI or Django; choose one)
       |
Agent Orchestrator / state machine
       |---- Requirement parser + preference model
       |---- Product provider (Channel3 adapter / fixtures)
       |---- Evidence store (database; optional Elastic index)
       |---- Specialist evaluators (model-provider adapters)
       |---- Investigation provider (search/browser; optional KERNEL)
       |---- Utility + uncertainty estimator
       |---- Decision policy + investigation budget
       |---- Trust gate + purchase-manifest validator
       |---- PayPal Sandbox checkout adapter
       |
Persisted sessions, evidence, decisions, approvals, audit events
```

Prefer a simple Python backend with typed data models, clear interfaces, and one orchestrator. A framework such as LangGraph may help with stateful loops but is **not mandatory**. Model choice must be configurable: never hardcode Claude, Gemini, OpenAI, or any one provider into domain logic. Use a provider adapter with structured JSON output validation, retries, timeouts, and test doubles.

Suggested module layout (adapt as needed):

```text
ancilla/
  README.md
  LICENSE
  .env.example
  .gitignore
  frontend/
  backend/
    app/
      api/
      domain/             # typed schemas, utility, uncertainty, policy
      agents/             # orchestrator and specialist evaluators
      providers/          # LLM, Channel3, browser, PayPal adapters
      services/           # evidence acquisition, checkout, authorization
      persistence/
    tests/
    fixtures/
  docs/
    architecture.md
    evaluation.md
    demo.md
```

Use SQLite for local MVP if sufficient; move to Postgres only if necessary. Elastic is an optional retrieval/index layer, not the source of truth for payments or approvals.

## 5. Core data contracts

Use validated typed objects (e.g., Pydantic), with stable identifiers and persisted histories.

- `ShoppingRequest`: request ID, text, user/session, currency, budget, hard constraints, soft preferences, missing preferences.
- `ProductCandidate`: provider ID, canonical product identity, variants, offer/merchant IDs, prices, currency, product URLs, timestamps.
- `Evidence`: ID, claim ID, candidate ID, normalized assertion, polarity/support, source URL and publisher, retrieved timestamp, extraction method, source independence/group, raw excerpt/structured fields, reliability notes.
- `ClaimAssessment`: claim ID, support/contradiction/unknown state, confidence or interval **with provenance and method**, unresolved issues, dependent evidence IDs.
- `CandidateAssessment`: utility estimate, hard-constraint feasibility, uncertainty components, major failure modes, evidence coverage.
- `InvestigationAction`: target claim, tool, expected value or heuristic priority, estimated cost, actual cost, outcome, new evidence IDs.
- `DecisionRecord`: alternatives, scores, risk, budget remaining, selected action, rationale, model/tool versions, timestamp.
- `PurchaseManifest`: immutable candidate/variant/offer/merchant, quantity, total/currency/shipping, user-approved limits, expiry, idempotency key, status.
- `PaymentRecord`: manifest ID, PayPal sandbox order ID, server-verified amount/status, approval event, capture ID, audit trail.

Do not store secrets, raw credentials, or sensitive payment details in model prompts or application logs.

## 6. Uncertainty and decision design

**Keep three concepts distinct:**

1. **Utility:** how well a candidate meets the user's preferences and constraints.
2. **Epistemic uncertainty:** what important claims remain inadequately supported, contradictory, or unknown.
3. **Action risk:** expected consequence of an incorrect or unauthorized transaction, including price, irreversibility, and ambiguity.

A product can be well-understood but poor; a high-quality product can be uncertain. A single arbitrary “confidence” from an LLM is not a calibrated probability.

### Initial estimator

Start with explicit claim states and evidence coverage, conflicts, provenance, source independence, and constraint criticality. Use a transparent, documented heuristic if calibration data is insufficient. If using probabilities, define the target event (e.g., “hard requirement satisfied”), and validate calibration. Correlated sources/agents must not be treated as independent votes.

### Active investigation

The ideal target is value of information:

`VOI(query) = E[best achievable decision utility after query] - best achievable decision utility now - query cost`

Exact VOI is usually intractable here. MVP approximation: rank unresolved claims by `(decision impact × uncertainty × expected information gain) / estimated investigation cost`; compare against asking the user or abstaining. Track cost in API calls/tokens/latency, with a configurable maximum. Stop when no investigation is worth its cost, a hard budget is reached, or the decision is sufficiently supported. Avoid loops, repeated identical searches, and investigation of irrelevant claims.

### Decision policy

- `INVESTIGATE`: important uncertainty remains and another query is worthwhile.
- `ASK`: missing user preference or authorization is the main blocker.
- `RECOMMEND`: enough evidence for a recommendation; user can review alternatives.
- `ABSTAIN`: hard constraint fails, risk is unacceptable, or evidence remains insufficient.
- `PROCEED_TO_CHECKOUT`: only after trust-gate checks and explicit user authorization; sandbox purchase is still governed by PayPal approval requirements.

Never autonomously capture a payment solely because a model emitted a high confidence score.

### Semantic commitment verification

Use deterministic structured comparison, **not just another LLM**: validate the approved manifest against the actual checkout order, including product, variant, merchant, quantity, currency, final total, shipping/tax and expiration. Any material change invalidates prior approval and requires new confirmation. Treat product-page text, retrieved evidence, and agent output as untrusted input.

## 7. PayPal Sandbox: implementation plan

PayPal Sandbox is **not an IDE or code-hosting environment**. Develop in a local Git repository, and connect to PayPal's sandbox APIs over HTTPS.

1. Register/sign in at https://developer.paypal.com/.
2. In **Apps & Credentials → Sandbox**, create/use a sandbox REST app and retrieve its client ID and secret.
3. Use sandbox personal (buyer) and business (merchant) accounts; do not use real funds.
4. Integrate PayPal Checkout / Orders v2 for a **controlled merchant offer** in Ancilla's demo catalog. The app's server creates an order; the user approves it via PayPal's supported flow; the server checks order details and captures only when valid.
5. Persist PayPal IDs, verify returned order details and final status server-side, and implement idempotency and duplicate-capture prevention.
6. Verify successful and canceled/failed flows; demonstrate both.
7. Never enable live payments for this hackathon MVP by default.

Sandbox API base: `https://api-m.sandbox.paypal.com`.

**Important product limitation:** Channel3 is for product discovery. A retailer listing does not establish that Ancilla can buy that exact third-party item via its own PayPal merchant account. Make the controlled demo catalog and simulated offer-to-checkout mapping conspicuous. Do not claim to have purchased from a third-party merchant when only a sandbox demonstration order was created.

References: [PayPal sandbox guide](https://developer.paypal.com/sandbox-testing/overview/), [PayPal REST getting started](https://developer.paypal.com/api/get-started/), [Standard Checkout](https://developer.paypal.com/studio/checkout/standard/getstarted).

## 8. Sponsor integrations

Integrate only if they strengthen the actual product:

| Sponsor | Role | Priority |
|---|---|---|
| PayPal | Central sandbox checkout and transaction verification | Required |
| Channel3 | Normalized product discovery and offers | P0 if accessible |
| KERNEL | Browser-based evidence acquisition for unresolved claims | P1 |
| Elastic | Hybrid/vector evidence search, provenance retrieval | P1 |
| Render | Deployment, background jobs/workflows if needed | P1 |
| AG Grid | Inspectable product/evidence/uncertainty decision console | P1/P2 |

All third-party providers should have interface boundaries and mocked/fixture fallbacks. Never fake a successful API integration; label mock data and sandbox transactions accurately. Sponsor prize eligibility must be checked against current hackathon rules.

## 9. UI requirements

Build one focused experience:

- **Request composer:** user goal, budget, hard/soft constraints.
- **Comparison view:** candidate products, expected utility, constraint status, uncertainty and evidence links.
- **Investigation timeline:** detected conflict → selected query and reason → evidence found → changed assessment.
- **Decision panel:** investigate/ask/recommend/abstain, with explicit rationale.
- **Checkout review:** exact manifest, final cost, user confirmation, PayPal Sandbox approval, outcome.

Do not fabricate certainty percentages. If numeric scores are illustrative or heuristic, say so. A clear, functional interface is more valuable than a large dashboard.

## 10. API surface (illustrative; adapt to framework)

```text
POST /api/sessions                  Create shopping session
POST /api/sessions/{id}/request     Parse/update requirements
POST /api/sessions/{id}/run         Run bounded discovery/evaluation
GET  /api/sessions/{id}             Current state and candidates
GET  /api/sessions/{id}/events      Evidence and decision timeline
POST /api/sessions/{id}/clarify     Supply missing user preference
POST /api/sessions/{id}/approve     Authorize exact purchase manifest
POST /api/checkout/orders           Create sandbox order from approved manifest
POST /api/checkout/orders/{id}/capture  Verify approval, capture safely
GET  /api/checkout/orders/{id}      Verified checkout status
```

Use authentication/session ownership checks, schema validation, CSRF/CORS controls as applicable, server-side secrets, strict authorization, and idempotent state transitions.

## 11. Evaluation plan

Create a small labeled suite of scenarios with: (a) unambiguous good product, (b) contradictory compatibility claims, (c) duplicated/correlated sources, (d) missing preference, (e) misleading low-quality source, (f) price/variant changes, (g) budget violation, (h) tool-call mismatch, (i) research-budget exhaustion, and (j) PayPal cancellation/failed capture.

Compare under equal budgets:

- **Baseline A:** single-pass product ranking without investigation.
- **Baseline B:** fixed number of follow-up searches.
- **Ancilla:** decision-aware, budgeted investigation and trust gate.

Measure constraint violations, decision accuracy/regret on labeled tasks, unnecessary research cost, investigation effectiveness, abstention rate, selective risk, and payment safety failures. If enough labeled probabilistic predictions exist, report calibration (e.g., reliability diagram/Brier score). Report sample size and limitations; do not claim statistical superiority without evidence.

## 12. Tests and non-negotiable safety checks

- Unit tests for schemas, ranking, source deduplication, uncertainty components, policy transitions, budget limits and manifest comparison.
- Integration tests with mocked model/provider responses and PayPal sandbox where possible.
- Tests for prompt injection in retailer descriptions/reviews; model output cannot authorize payments or modify hard constraints.
- No checkout without explicit authorization; no capture if final amount/merchant/product differs from approved manifest.
- No duplicate capture on retries; secrets excluded from Git and logs.
- Graceful failure on unavailable sponsor API, rate limit, timeout, or malformed LLM output.
- Clear differentiation between real product data, fixtures, and PayPal sandbox transactions.

## 13. Environment configuration

Create `.env.example` with placeholder names only, for example:

```dotenv
APP_ENV=development
DATABASE_URL=sqlite:///./ancilla.db
MODEL_PROVIDER=your_provider
MODEL_NAME=your_model
MODEL_API_KEY=
CHANNEL3_API_KEY=
KERNEL_API_KEY=
ELASTIC_URL=
ELASTIC_API_KEY=
PAYPAL_ENV=sandbox
PAYPAL_CLIENT_ID=
PAYPAL_CLIENT_SECRET=
MAX_INVESTIGATION_STEPS=3
MAX_MODEL_CALLS=12
```

Use only credentials for services actually enabled. Never commit `.env`, API keys, PayPal secrets, user passwords, or payment tokens. Document exact run commands once the stack is selected.

## 14. Implementation sequence for a coding agent

**Build vertical slices. Do not implement the entire architecture at once.**

1. **Bootstrap:** choose a simple UI/backend stack; create repo, linting, tests, `.env.example`, typed schemas, and a local run command. Record architecture choices in `docs/architecture.md`.
2. **First end-to-end slice:** fixture product data → parsed request → three candidates → transparent recommendation UI. Verify locally.
3. **Evidence engine:** claim records, source provenance, conflicts, specialist evaluators, stored decisions and test fixtures.
4. **Uncertainty policy:** bounded investigation loop with before/after trace; implement budget/stopping conditions and baseline tests.
5. **Real discovery/investigation:** Channel3, then KERNEL if accessible; retain fallbacks and rate limits.
6. **Payments:** controlled sandbox merchant offer → purchase manifest → explicit approval → PayPal Orders API → server verification and capture; test success and failures.
7. **Polish/deploy:** optionally Render/Elastic/AG Grid, observability, README run commands, accessibility, and judge-friendly demo mode.
8. **Evaluate:** run baselines, save honest results and limitations in `docs/evaluation.md`.

At each step, run tests and verify the actual user flow. Do not claim completed features without implementation and evidence. Prioritize a functional PayPal + AI demo over additional integrations.

## 15. Definition of done

- A new user can enter a product request and receive candidate comparisons.
- At least one reproducible scenario shows a **specific uncertainty → targeted investigation → new evidence → changed decision/uncertainty**.
- The agent can ask or abstain when constraints are unresolved.
- The user can approve an exact manifest and complete a **real PayPal Sandbox** checkout against a controlled demo merchant offer.
- The UI accurately explains the decision, evidence, and payment status.
- Automated tests pass; the repository contains an open-source `LICENSE`, reproducible setup, and no secrets.
- A judge can run the project locally or access a functioning hosted demo, and watch a public YouTube demo under 3 minutes.

## 16. Hackathon submission checklist

Official site: https://paypalaihackathon.devpost.com/

- [ ] Verify current eligibility and rules.
- [ ] Public GitHub/GitLab/Bitbucket repository with source and open-source license.
- [ ] Functional demo with judge-accessible setup or hosted URL.
- [ ] Under-3-minute YouTube video demonstrating real functionality.
- [ ] Project description, architecture, tools used, and sponsor integrations accurately disclosed.
- [ ] PayPal Sandbox integration shown working.
- [ ] Submit by **November 12, 2026, 12:00 PM PST**.

## 17. Instructions for AI coding assistants

This README is the project specification. **Do not assume any particular LLM provider or coding assistant.** Before coding, inspect the repository and present a short implementation plan. Prefer simple maintainable code, modular provider adapters, typed structured outputs, deterministic tests, and one working vertical slice at a time. Ask only about genuine blockers (e.g., unavailable credentials or choice of product category). Do not invent API capabilities, successful purchases, calibration results, or sponsor prize eligibility. Update this README to distinguish *implemented*, *in progress*, and *planned* features as work proceeds.

---

**Tagline:** *Ancilla knows when to investigate, when to ask, and when it is safe to act.*
