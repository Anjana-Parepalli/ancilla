# Ancilla — Implementation Status

**Updated:** 2026-11-11 (pre-push checkpoint)  
**Project:** PayPal AI Hackathon 2026  
**Development branch (user-reported):** `feature/kernel-investigation`  
**Purpose:** Implementation handoff, verification evidence, limitations, and immediate next actions.

> **Scope and authority:** `PRODUCT_SPEC.md` defines intended behavior; `ARCHITECTURE.md` defines architectural goals. This file records implementation progress, not new requirements. It reflects inspected individual modules, user-reported passing tests, and live browser-console results. It is **not** an independent audit of the current complete Git checkout. Verify local Git status and test collection before committing.

## 1. Product goal and current verdict

Ancilla is a **general-purpose, risk-aware shopping agent** using live Channel3 product discovery. Its deterministic policy chooses **RECOMMEND / ASK / INVESTIGATE / ABSTAIN** while keeping evidence sufficiency, uncertainty, and purchase authorization distinct. Its intended differentiator is targeted, bounded information acquisition that can change a decision, rather than merely generating product descriptions. This is an MVP decision heuristic, **not** a calibrated expected-value-of-information optimizer.

**Current result:** The live FastAPI investigation route exists and was exercised with real shopping snapshots. It reserves snapshots, invokes an investigation service, records findings or failures, recalculates policy decisions, and saves history in SQLite. Mocked end-to-end API tests demonstrate `INVESTIGATE → RECOMMEND` and snapshot restoration. **A successful positive decision change using real external evidence through the live FastAPI route remains unverified**, because repeated Gemini 503/504 failures interrupted the recent attempts.

**Live negative-path evidence:** A real snapshot preserved failed investigation records, first remained `INVESTIGATE` for a different candidate, then transitioned to `ABSTAIN` after two `ServerError` failures consumed the investigation budget. Snapshot retrieval after browser refresh returned HTTP 200 with persisted history and decision. This is a correct conservative failure path, **not** successful product-claim verification.

## 2. Implemented capabilities

| Area | Current status | Qualification |
|---|---|---|
| FastAPI / Pydantic / SQLite | Implemented and tested | Legacy fixture routes still coexist with live shopping routes. |
| Natural-language requirement interpretation | Implemented; previously live-tested | Gemini structured requirements; model availability affects reliability. |
| Channel3 product discovery | Implemented; previously live-tested | General-purpose live catalog, not a fixed keyboard/headphone fixture. |
| Catalog assessment and deterministic budget checks | Implemented and tested | Exact claim/product coverage and catalog field-reference checks; field existence does not prove semantic entailment. |
| Four-action deterministic policy | Implemented and tested | Live assessed snapshots recompute decisions with investigation context and a two-attempt budget. |
| Tavily discovery | Authenticated live-tested | KERNEL Search API returned `404 search_disabled` for the organization; Tavily is used for source discovery. |
| KERNEL browser retrieval | Live-tested | Playwright/CDP, page extraction, cleanup, URL checks and restricted egress; some network-security edge cases remain. |
| Gemini external evidence assessment | Implemented; standalone live success previously demonstrated | Exact requested claim, model-judged product identity and verbatim excerpt grounding. |
| Bounded multi-source investigation | Implemented; tests reported passing | Up to five search results and three attempted page retrievals; prefers matching, claim-relevant evidence; preserves best inconclusive match. |
| Evidence merging | Implemented and tested | Targeted mandatory claim only; conflicts stay unresolved, unrelated claims preserved, unexpected claim rejected. |
| Source provenance | Implemented and tested, limited | Exact HTTPS hostname match against a Channel3 offer URL classifies `RETAILER`; unknown publishers remain `NONE`. Cubitt-specific allowlist removed. |
| Persistent investigation history | Implemented and tested | Records product, claim, source, finding, before/after decisions, outcome, failure reason/category. |
| SQLite investigation reservations | Implemented and tested | Optimistic versions; assessed → investigating → assessed. Network work occurs outside SQLite transactions. |
| Live investigation FastAPI endpoint | Implemented; mocked API tests and live failure-path tested | Server policy selects target; browser does not supply arbitrary claim/product/finding. |
| Provider failure classification | Implemented and tested | Transient 503/504, rate limit, authentication, validation and unexpected failures. |
| Gemini evidence retry | Implemented and tested | At most two model requests for evidence assessment; retries 503/504 only, two-second delay; SDK attempts set to one. |
| Async boundary | Implemented and tested | Synchronous Gemini evidence call runs in Starlette worker thread; cancellation does not necessarily stop underlying call. |
| Frontend | Existing progressive product cards and decision panel | Browser refresh still resets visible UI; backend snapshot survives. Investigation history presentation not integrated. |
| PayPal Sandbox checkout | Not implemented | No purchase authorization or transaction trust gate yet. |
| Elastic, AG Studio / AG Grid, deployment | Not completed/verified | Treat as future work; don't claim sponsor integration from plans alone. |

## 3. Key files and boundaries

- `backend/app/main.py`: live `/api/shopping/discover`, `/{snapshot_id}/assess`, `/{snapshot_id}/investigate`, `GET /{snapshot_id}`; cookie ownership, reservation and error handling. Duplicate investigation route was found and removed.
- `backend/app/services/shopping.py`: `ShoppingResult`, `InvestigationRecord`, `build_investigation_context()`, `apply_investigation_result()` and shopping service.
- `backend/app/domain/policy.py`: `decide_live()`, `LivePolicyContext`, eligibility, attempted claim budget and deterministic preference comparison.
- `backend/app/services/catalog_assessment.py`: catalog claim merging and `merge_external_evidence()`; conservative conflicts and claim validation.
- `backend/app/services/investigation.py`: source classification, failure classification, bounded multi-source investigation and Gemini handoff.
- `backend/app/providers/tavily.py`: source discovery; `providers/kernel.py`: browser retrieval and safety boundary; `providers/gemini.py`: structured interpretation, catalog and evidence assessment, bounded evidence retry.
- `backend/app/domain/products.py`: products, brands, offers, prices, categories and variants. `Offer.url` supplies catalog-linked retailer-host provenance, **not** independent verification.
- `backend/app/persistence.py`: SQLite snapshot JSON and optimistic reservation/save/release operations.
- `backend/tests/`: deterministic policy, catalog merge, investigation, provider, persistence and API tests. Include these in version control.

## 4. Live verification chronology

1. KERNEL successfully retrieved `https://cubittofficial.com/products/power-headphones`, with product-relevant main content. A separate standalone live Tavily → KERNEL → Gemini run returned `product_match=match`, `status=supported` for ANC, quoting the manufacturer page. This was manufacturer-reported evidence, not independent testing.
2. Mocked API tests exercised a saved shopping snapshot, policy-selected investigation, evidence merge, `INVESTIGATE → RECOMMEND`, and a separate GET that returned the persisted result.
3. Negative API tests verified that an unclassified publisher cannot change a mandatory claim and that a simulated provider failure preserves assessments, records failure, and prevents repeating the same product/claim. One test fixture bug incorrectly set the catalog offer URL equal to the investigated URL; this was corrected by fixing the offer URL independently.
4. A real FastAPI shopping snapshot returned HTTP 200 after an investigation, but the record showed `outcome=failed`, `failure_reason=ServerError`; after a browser refresh, GET returned status `assessed`, one persisted investigation, and policy action `investigate` for another product.
5. Another live snapshot accumulated two failed attempts (`ServerError`), and policy moved to `abstain`. The earlier observed provider error included 504 `DEADLINE_EXCEEDED`; subsequent failures were repeated Gemini 503 `UNAVAILABLE`.
6. Client timeout increased from 20 s to 60 s. Evidence assessment gained one bounded retry on 503/504 and was moved to a worker thread. Tests passed, but a later real attempt still returned `failed`, `failure_category=transient_provider_failure`; another attempt ended in `abstain`. **No accepted external finding changed a live FastAPI shopping decision in these latest runs.**

## 5. Known issues and limitations

### P0 — Address before claiming a complete live investigation or deploying publicly

1. **Gemini availability:** repeated 503 `UNAVAILABLE` (and earlier 504) prevented successful recent live evidence assessment. Retrying once and increasing timeout did not eliminate this. Measure stage, latency, model and input size; test alternative configured evidence model only with controlled evaluation. Do not claim external outage is fixed.
2. **Incomplete live positive verification:** need one real FastAPI investigation with accepted, relevant evidence and persisted reassessment; mocked positive test alone is insufficient.
3. **Failure accounting:** transient provider errors currently consume the same two-investigation budget as completed evidence research. A bounded provider retry exists, but there is no separate durable per-provider-call budget or retry ledger. Never exclude failures from the budget without another hard cap.
4. **Crash/cancellation recovery:** a process crash can strand a snapshot in `investigating`; worker-thread Gemini calls may continue after cancellation. Implement safe lease/expiry/reconciliation before production use.
5. **Error handling:** broad endpoint exception handling can misclassify programming errors as provider failures. HTTP 200 can mean a *failed attempt was saved*, not that evidence assessment succeeded; frontend must inspect outcome.
6. **Source provenance:** exact catalog-offer host identifies a catalog-linked retailer, not an independent source or verified manufacturer. Official manufacturer pages not in offer hosts remain unclassified. Never equate retailer hostname matching with proof of truth.
7. **Evidence/product identity:** Gemini's `MATCH` and excerpt-substring checks are not independent semantic verification. Similar models/variants, misleading page carousels and conflicting sources remain risks. Continue category-diverse false-positive tests.
8. **Network safety:** KERNEL allowlist applies to Kernel-managed egress, with documented caveats for bypass paths; negative egress tests and redirect/DNS-rebinding review remain. Do not expose arbitrary browsing without review.

### P1 — Important but deferrable for this checkpoint

9. **Incomplete claim provenance:** a claim stores one `evidence_origin`, while aggregate conclusions may combine catalog and external evidence; `InvestigationRecord` helps but is not a full per-claim evidence ledger.
10. **Single decisive source:** investigation stops at the first matching source with decisive claim evidence, not multi-source corroboration. Attempted URLs are retained, but per-source rejection reasons are not a complete structured history.
11. **Policy sophistication:** bounded first-eligible mandatory-claim heuristic, not calibrated confidence, measured utility, or full value-of-information optimization. Conservative ties/conflicts can yield `ABSTAIN`.
12. **Frontend persistence:** backend snapshots restore after refresh, but frontend doesn't automatically remember/reload snapshot ID and UI state. Investigation trace, failure category and before/after decisions need user-facing display.
13. **Product-category evaluation:** real investigation examples emphasize headphones; synthetic tests include laptops. Expand coverage across categories and variants.
14. **Checkout and sponsor deliverables:** explicit PayPal Sandbox authorization/trust gate, Elastic and AG Studio/AG Grid remain to be implemented/verified. No real-world checkout is authorized by a recommendation.
15. **Legacy fixture overlap:** old fixture endpoints and shopping paths coexist; avoid confusing them with live Channel3 flows or counting them as live integration evidence.

## 6. Tests and verification status

**User-reported:** Focused and full backend tests passed after each recent change, including source-provenance negative tests, provider failure persistence, error classification, bounded Gemini retries and worker-thread execution. Earlier suite output showed 184 passed / 1 failed before an intentionally changed `claim_unresolved` assertion was updated; later tests passed. **Current exact count was not captured**, and this document does not independently rerun the latest checkout.

Relevant tests (names/locations from the development conversation):

- `test_live_policy.py`, `test_investigation_candidates.py`: policy, eligible claims, attempt budgets.
- `test_live_shopping_persistence.py`: owner/version checks, reservation, investigation save/reload and failures.
- `test_catalog_assessment_merge.py`: claim status transitions, conflict handling, unexpected claim validation.
- `test_investigation_reassessment.py`: deterministic evidence-to-decision transitions.
- `test_investigation.py`: Tavily/KERNEL/Gemini orchestration, source fallback, bounded retrieval, provenance and failure classification.
- `test_external_evidence.py`: Gemini evidence grounding and bounded retry behavior.
- `test_api.py`: live mocked API positive/negative provenance, persistence, failure and duplicate-attempt behavior; legacy fixture API tests.
- `test_kernel_provider.py`, `test_tavily_provider.py`: provider behavior and safety contracts.

Before commit:

```bash
python -m pytest backend/tests -q
ruff check backend
git diff --check
git status --short
```

If frontend code changed, also run `node --check frontend/app.js`. No live provider calls are needed for these checks.

## 7. Git checkpoint and recommended next work

**Branch:** `feature/kernel-investigation` (user-reported; verify with `git branch --show-current`). The previous `feature/uncertainty-aware-agent` branch was reportedly merged and deleted. The current KERNEL branch has **not** been independently confirmed pushed or merged.

**Recommended checkpoint commit:** `feat: integrate uncertainty-aware external investigation`.

Stage source code, documentation and **all legitimate tracked/untracked backend test `.py` files**. Do not stage `.env`, API keys, `.venv`, SQLite databases, `__pycache__`, `.pytest_cache`, `.ruff_cache`, browser recordings or temporary probe output. Review `git diff --cached --stat` and `git diff --cached` before committing. A passing test suite does not imply a file is tracked.

**Next priorities:** (1) make a clean checkpoint commit and push; (2) investigate recurring Gemini 503s with bounded diagnostics and verify a positive live API evidence transition; (3) frontend snapshot restoration and investigation timeline; (4) PayPal Sandbox controlled-offer authorization and checkout; (5) sponsor integrations, deployment, and category-diverse evaluation. Merge readiness should be judged separately from checkpoint readiness.

**Handoff:** For a new session, provide the latest repository ZIP plus `PRODUCT_SPEC.md`, `ARCHITECTURE.md`, and this file. Inspect current code before proposing edits, preserve working tests, and distinguish mocked integration proof from live-provider verification.
