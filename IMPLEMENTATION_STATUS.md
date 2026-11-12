# Ancilla — Implementation Status

**Updated:** 2026-11-12 (verified Sandbox capture and receipt persistence checkpoint)  
**Project:** PayPal AI Hackathon 2026  
**Branch:** Confirm current local branch and PR target before merging.  
**Purpose:** Implementation handoff, observed verification, remaining risks, and submission priorities.

> **Evidence boundary:** This update combines the earlier uploaded repository status with subsequent user-reported local code changes, passing tests, browser results, and PayPal Sandbox responses. The attached ZIP predates these later edits. Current local source has not been re-uploaded or independently re-inspected as a whole. The latest checkpoint below **supersedes earlier dated claims** about checkout being incomplete, user-directed investigation being absent, or live capture being unverified; those older sections remain as historical development notes.

## 0. Latest verified checkpoint — November 12, 2026

### Working functionality and reported verification

- **Checkout success:** A controlled PayPal Sandbox order for Channel3-discovered **Xbox 360 Console with Wireless Controller** (`nQ8M4hv`) was created against the explicitly configured `ancilla-xbox360-sandbox` offer. The **$1.00 USD** amount was a simulated Sandbox charge, **not** the Channel3 retailer's price or a retailer purchase. Buyer approval was verified via a read-only Orders API retrieval and `validate_approved_order()`. After explicit authorization, the application displayed **Sandbox payment captured** and PayPal capture ID `2HC783031K669113D`. This is user-reported live capture verification through the backend; no independent PayPal dashboard audit is claimed.
- **Persistent capture receipt:** User confirmed the captured receipt remains visible after refreshing Ancilla and restarting the application. A read-only owner- and snapshot-scoped receipt lookup was added to recover persisted capture status from SQLite. It must not be confused with `sessionStorage` as payment proof.
- **Checkout recovery:** A read-only `/api/checkout/manifests/{manifest_id}/approval` endpoint successfully returned HTTP 200 `approved` and the persisted manifest for a prior order. The initial recovery method had incorrect SQL column names (`manifest_json`/`manifest_id`); corrected to actual `payload`/`id`. A manual recovery screen was exercised. General automatic recovery of *approved but uncaptured* transactions after browser state loss remains incomplete.
- **Checkout redirect:** PayPal originally returned to `localhost:8000` while Ancilla ran at `127.0.0.1:8000`, losing origin-scoped browser state. Return and cancellation URLs were changed to `127.0.0.1` for local development. Deployment requires matching HTTPS origin configuration.
- **Expired manifest correctly rejected:** An earlier approved order failed explicit authorization with HTTP 409 `Purchase manifest has expired`; no capture was attempted. Do not bypass expiration. A subsequent fresh transaction was captured successfully.
- **Controlled offer lookup:** `GET /api/shopping/{snapshot_id}/checkout-offer` returned `available:true` for the exact Xbox 360 product ID/title after adding its explicit Sandbox offer. Eligibility requires a `RECOMMEND` decision, exact ID and title, and `sandbox_only:true`. Arbitrary Channel3 listings remain ineligible.
- **Decision policy:** Added conservative comparison so a supported preferred product can be recommended despite unresolved competitors only when those competitors are demonstrably dominated on comparable, decisive preference evidence. Missing or incomparable preference evidence remains decision-relevant. User reported passing tests.
- **Product identity:** Gemini interpretation and catalog prompts were strengthened to treat the requested primary product category as mandatory and distinguish accessories/replicas from the product itself. Catalog feasibility no longer treats an empty list of assessed mandatory statuses as satisfied. Xbox accessory false positives improved in a subsequent live check, but cross-category generalization remains unproven.
- **Investigation:** Temporary Gemini 503/504 and 429 errors can be handled per source so remaining sources can be attempted. User-directed sequential product investigation was added: API accepts product ID and exact unresolved claim, while the UI chooses the product and automatically selects a claim. The clicked button displays progress and investigated product buttons disappear after history refresh. User reports tests passing; repeated live investigations have **not** reliably resolved external evidence into accepted claims.
- **Frontend:** Auto-expanding request textarea, prominent decision summary, recommended-product highlighting, distinct `01 Your brief`, `02 Discovered products`, `03 Checkout` sections, and larger collapsible Evidence & Verification History. The separate checkout card and receipt persistence were confirmed by the user.
- **Test isolation:** Three API tests failed because real Tavily provider construction required `TAVILY_API_KEY` before mocked investigation calls; test provider constructors were monkeypatched. User subsequently reported `pytest -q` passing. This fixes test isolation, **not** the need for credentials during live provider use. Exact current test count and latest Ruff status should be verified locally.

### Remaining limitations (do not overclaim)

1. **External investigation quality:** No consistently demonstrated live positive Tavily → KERNEL → Gemini → provenance → evidence-merge transition. Product identity mismatches, source-host provenance restrictions, provider failures, and two-attempt limits remain. Mocked positive tests are not live evidence.
2. **Checkout scope:** Sandbox-only controlled offers, not arbitrary Channel3 retailer checkout. `merchant_id` is configuration metadata, not proof of real merchant authorization. Do not call the $1.00 transaction a retail purchase.
3. **Checkout recovery and state:** Successful capture receipt restoration works for an owned shopping snapshot. Automatic resumption of approved-but-uncaptured orders after storage loss is incomplete; uncertain capture results require reconciliation, never blind retries. The checkout approval status endpoint was extended to return manifest terms only after verification.
4. **Operational security:** Local browser ownership and origin restrictions are not a production authentication/CSRF deployment review. Validate HTTPS redirect configuration and secret handling before public hosting.
5. **Model reliability:** Flash-Lite can produce inconsistent assessments; prompt examples alone do not establish semantic correctness. Retain deterministic validation, report limitations, and avoid claiming calibrated uncertainty or guaranteed evidence resolution.
6. **Sponsor integrations:** Channel3, Gemini, Tavily, KERNEL, and PayPal Sandbox are implemented in reported workflows. AG Grid/AG Studio, Elastic, and production deployment remain unverified/not completed.

### Immediate submission plan

1. Run `ruff check backend`, `pytest -q`, and `node --check frontend/app.js`; confirm receipt survives refresh and new shopping requests do not inherit old receipts. No additional payment needed.
2. Commit/push the current working checkout milestone; inspect Git diff for secrets, databases, and accidental artifacts. Merge the existing PR into `main` only after checks and diff review; create a separate short-lived polish branch.
3. Update README and `.env.example` with real provider setup, test instructions, architecture, four decisions, controlled Sandbox limitations, and demonstrated checkout. Do not commit actual API keys.
4. Record a short demo with live Channel3 discovery, feasibility, recommendation, optional investigation history, and persisted **verified Sandbox receipt**. Avoid creating additional Sandbox orders just for recording if a receipt is sufficient.
5. Submit well before **2026-11-13 01:30 IST**; verify submission acceptance, then prioritize exam preparation and sleep. Defer AG Grid, Elastic, concurrent investigation, and large refactors.

---

## Historical checkpoints (preserved for traceability)

## 1. Product goal and current verdict

Ancilla is a **general-purpose, risk-aware shopping agent** using live Channel3 product discovery. Its deterministic policy chooses **RECOMMEND / ASK / INVESTIGATE / ABSTAIN** while keeping evidence sufficiency, uncertainty, and purchase authorization distinct. Its intended differentiator is targeted, bounded information acquisition that can change a decision, rather than merely generating product descriptions. This is an MVP decision heuristic, **not** a calibrated expected-value-of-information optimizer.

**Investigation result:** The live FastAPI investigation route exists and was exercised with real shopping snapshots. It reserves snapshots, invokes an investigation service, records findings or failures, recalculates policy decisions, and saves history in SQLite. Mocked end-to-end API tests demonstrate `INVESTIGATE → RECOMMEND` and snapshot restoration. **A successful positive decision change using accepted real external evidence through the live FastAPI route remains unverified.** Subsequent live runs with Gemini Flash Lite completed evidence assessment but returned `product_identity_unresolved`, leaving the decision at `INVESTIGATE`.

**Live negative-path evidence:** A real snapshot preserved failed investigation records, first remained `INVESTIGATE` for a different candidate, then transitioned to `ABSTAIN` after two `ServerError` failures consumed the investigation budget. Snapshot retrieval after browser refresh returned HTTP 200 with persisted history and decision. This is a correct conservative failure path, **not** successful product-claim verification.

**Checkout result (new):** The PayPal Sandbox backend now includes a controlled-offer registry, immutable purchase manifests, browser-owned snapshot validation, optimistic version binding, order/capture reservations, explicit authorization acknowledgment, PayPal Orders v2 create/get/capture adapters, and strict approval/capture-response validation. User-reported deterministic tests pass, including mocked HTTP authorization-to-capture. **Live Sandbox authentication, manifest issuance, and order creation were verified; a US Sandbox personal buyer completed the hosted approval flow and returned to Ancilla. PayPal API retrieval of that order returned HTTP 404 `RESOURCE_NOT_FOUND`, and no live capture was verified.** Do not claim a completed captured transaction.

**Urgent timeline:** Hackathon submission deadline **2026-11-13 01:30 IST**; end-semester exams start November 13. Aim to submit by **November 12 22:30 IST** and preserve sleep and study time.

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
| Frontend | Existing progressive product cards and decision panel | Browser now restores snapshot and product cards after refresh/server restart, with request text and requested limit reported restored. AI assessment can be retried without repeating discovery. Decision panel, product-specific investigation control, and collapsible history are integrated; UX still needs final verification. |
| PayPal Sandbox checkout | Backend implemented; mocked capture flow tested; live order creation verified | Controlled Sandbox offer only; hosted buyer flow completed, but live order retrieval returned 404 and capture is unverified. Frontend missing. |
| Elastic, AG Studio / AG Grid, deployment | Not completed/verified | Conditional only; do not claim sponsor integration from plans alone. |
| USD budget-aware Channel3 discovery | Implemented; live smoke-tested | Search passes a USD max-price filter; user checked 5, 10 and 15 product results and found at least one offer below budget for each. Not a deterministic local filtering guarantee. |
| Checkout offer lookup | Implemented; live HTTP tested | Owner-scoped `GET /api/shopping/{snapshot_id}/checkout-offer` returned HTTP 200 `available:false` for an `INVESTIGATE` snapshot; positive offer match not yet verified through this endpoint. |

## 3. Key files and boundaries

- `backend/app/main.py`: live `/api/shopping/discover`, `/{snapshot_id}/assess`, `/{snapshot_id}/investigate`, `GET /{snapshot_id}`; cookie ownership, reservation and error handling. Duplicate investigation route was found and removed.
- `backend/app/services/shopping.py`: `ShoppingResult`, `InvestigationRecord`, `build_investigation_context()`, `apply_investigation_result()` and shopping service.
- `backend/app/domain/policy.py`: `decide_live()`, `LivePolicyContext`, eligibility, attempted claim budget and deterministic preference comparison.
- `backend/app/services/catalog_assessment.py`: catalog claim merging and `merge_external_evidence()`; conservative conflicts and claim validation.
- `backend/app/services/investigation.py`: source classification, failure classification, bounded multi-source investigation and Gemini handoff.
- `backend/app/providers/tavily.py`: source discovery; `providers/kernel.py`: browser retrieval and safety boundary; `providers/gemini.py`: structured interpretation, catalog and evidence assessment, bounded evidence retry.
- `backend/app/domain/products.py`: products, brands, offers, prices, categories and variants. `Offer.url` supplies catalog-linked retailer-host provenance, **not** independent verification.
- `backend/app/persistence.py`: SQLite snapshot JSON and optimistic reservation/save/release operations.
- `backend/app/domain/checkout.py`: frozen `PurchaseManifest`, recommendation eligibility and manifest issuance.
- `backend/app/domain/controlled_offers.py`: server-side controlled-offer contracts, JSON loading, deny-by-default resolution.
- `backend/app/checkout_persistence.py`: SQLite manifest issuance, snapshot-version binding, order and capture reservations, explicit authorization timestamp and captured transaction persistence.
- `backend/app/providers/paypal.py`: Sandbox OAuth, Orders v2 create/get/capture, approval URL allowlisting, approved-order and capture validation.
- `backend/app/main.py`: `/api/checkout/manifests`, `/api/checkout/orders`, `/api/checkout/authorize`, `/api/checkout/capture` routes (user-reported); `/api/health` still advertises `checkout_available: false` pending complete checkout experience.
- `backend/tests/test_checkout.py`, `test_checkout_persistence.py`, `test_paypal.py`, and updated `test_api.py`: contract, persistence, API and mocked provider/capture tests.
- `backend/tests/`: deterministic policy, catalog merge, investigation, provider, persistence and API tests. Include these in version control.

## 4. Live verification chronology

1. KERNEL successfully retrieved `https://cubittofficial.com/products/power-headphones`, with product-relevant main content. A separate standalone live Tavily → KERNEL → Gemini run returned `product_match=match`, `status=supported` for ANC, quoting the manufacturer page. This was manufacturer-reported evidence, not independent testing.
2. Mocked API tests exercised a saved shopping snapshot, policy-selected investigation, evidence merge, `INVESTIGATE → RECOMMEND`, and a separate GET that returned the persisted result.
3. Negative API tests verified that an unclassified publisher cannot change a mandatory claim and that a simulated provider failure preserves assessments, records failure, and prevents repeating the same product/claim. One test fixture bug incorrectly set the catalog offer URL equal to the investigated URL; this was corrected by fixing the offer URL independently.
4. A real FastAPI shopping snapshot returned HTTP 200 after an investigation, but the record showed `outcome=failed`, `failure_reason=ServerError`; after a browser refresh, GET returned status `assessed`, one persisted investigation, and policy action `investigate` for another product.
5. Another live snapshot accumulated two failed attempts (`ServerError`), and policy moved to `abstain`. The earlier observed provider error included 504 `DEADLINE_EXCEEDED`; subsequent failures were repeated Gemini 503 `UNAVAILABLE`.
6. Client timeout increased from 20 s to 60 s. Evidence assessment gained one bounded retry on 503/504 and was moved to a worker thread. Tests passed, but a later real attempt still returned `failed`, `failure_category=transient_provider_failure`; another attempt ended in `abstain`. **No accepted external finding changed a live FastAPI shopping decision in these latest runs.**

## 4A. PayPal development and live verification (2026-11-11)

1. Implemented `PayPalSandboxClient` OAuth authentication and verified a live Sandbox access token.
2. Added frozen `PurchaseManifest` with UUID, snapshot/product/offer identity, fixed USD amount, quantity, expiry and exact-total validation. Added recommendation gate and a deny-by-default controlled-offer registry. The demo JSON configuration was local and specific to one Channel3-discovered product; it must not be presented as an actual retailer/merchant offer.
3. Added atomic SQLite manifest issuance against browser-owned, `assessed` snapshots, with version binding. Added one-time order creation and capture reservations, persisted PayPal order/capture IDs, and `authorized_at` requiring explicit manifest-term acknowledgment. Added API routes for manifest, order, authorization and capture. Existing `GET`/frontend flow does not yet present the complete checkout.
4. Mocked provider tests verify OAuth request, exact amount/idempotency headers, approved-order matching, capture amount/status/currency and Sandbox approval URL host. Mocked FastAPI test verifies authorized capture persistence and rejects repeat capture. User repeatedly reported passing Ruff and pytest; exact latest full-suite count is not independently recorded (earlier run showed 234 passing before further tests).
5. Live Channel3 shopping snapshot `8288b011-7de7-4f16-a3c7-0db5a69b068a` yielded `RECOMMEND` for product `7Y8R6cM`, **HP 14-inch FHD IPS Anti-Glare Display Laptop PC**, following a request for laptops under $1,000 with long battery life and good displays. Its individual preference-evidence quality was **not** audited. A controlled **$1.00 USD Sandbox demonstration offer** was configured; this is not the retailer's actual price or evidence of merchant ownership of the laptop.
6. Live manifest creation returned HTTP 201, and PayPal Orders v2 returned HTTP 201 with an approval URL. Initial order `50T45393J1701784U` existed in PayPal with status `CREATED`. Adding `payment_source.paypal.experience_context` caused PayPal to return `PAYER_ACTION_REQUIRED`; the adapter initially rejected it with a 502, then was corrected to accept `CREATED` or `PAYER_ACTION_REQUIRED`, with a passing test. Some earlier manifests remained stuck in `creating_order` after adapter rejection.
7. Initial hosted checkout reported a currency-acceptance error with an India Sandbox merchant. A new US Sandbox business account and REST app were created, and a US Sandbox personal buyer completed the hosted flow in a private window. PayPal redirected to `/?token=7UG04986HH072690L&PayerID=...`. **This indicates hosted buyer flow completion but is not API proof of approval or capture.**
8. SQLite contains `7UG04986HH072690L` for manifest `56f7354a-a4df-4254-b7ed-21c6980e62ce`, status `awaiting_approval`, `authorized_at=NULL`. PayPal Orders v2 GET under the tested credentials returned HTTP 404 `RESOURCE_NOT_FOUND` / `INVALID_RESOURCE_ID` even after explicit `.env` override and restarting FastAPI. Exact merchant-credential identity across order creation and readback was **not conclusively established**. No capture endpoint was called successfully; no live capture ID is verified. Other observed rows include order `90U8357309124010N` awaiting approval, and manifests `27da3b35-0ab6-4185-bf42-94dc1672aa1b` and `2ea5d012-dcd6-4bdf-aef9-deee9c3b42a0` stuck in `creating_order`.
9. Intermittent Gemini 503 persisted in live shopping assessment (one assess request returned 503, a later assessment returned HTTP 200). This does not verify the previously missing live positive KERNEL investigation path.

## 4B. November 12 live frontend and investigation checkpoint

1. The frontend now renders policy decisions, candidate feasibility badges, product-specific investigation controls, and collapsible external evidence history. Users reported the investigation button initially appeared both globally and on cards; the global duplicate was identified for removal. The overall decision should remain visually prominent **above** product cards, while the detailed evidence history belongs **below** them. CSS supports green `satisfied`, yellow `unresolved`, and red `violated` feasibility states, reflecting backend assessments rather than investigation completion alone.
2. `frontend/app.js` saves the active snapshot ID in browser `localStorage`, restores the owner-scoped SQLite snapshot on refresh and server restart, and offers **Retry AI analysis** when the saved snapshot remains `discovered` after a provider failure. The user confirmed restored products and successful retry without new Channel3 discovery. They subsequently requested preservation of the original text and requested product count; reported as implemented in the later handoff but should be verified against the latest file. An auto-growing textarea and larger decision headline were proposed, not independently confirmed applied.
3. Live evidence assessment using `EVIDENCE_MODEL_NAME=gemini-3.5-flash-lite` completed without the earlier 503 in one observed investigation. It rejected a generic HP landing page and a mismatched HP Amazon listing for an exact laptop, recording `product_identity_unresolved` and `insufficient_evidence`; policy stayed `INVESTIGATE`. This validates the negative identity boundary but **not** a positive accepted evidence merge. Gemini 503 remains an intermittent risk, and provider failures still consume the investigation budget.
4. The investigation endpoint currently accepts no user-selected product: `select_investigation_target()` chooses a single global policy target; SQLite `reserve_investigation()` locks the whole snapshot (`assessed → investigating`), so parallel requests conflict. User wants eligible product buttons simultaneously, with user-selected sequential investigations at minimum and elapsed-time feedback. An import and `InvestigationSelectionInput` model were proposed, but no completed backend implementation or passing tests were reported. Do not claim user-directed or parallel investigation exists.
5. `ShoppingService.discover()` previously passed `max_price=None` to Channel3 despite interpreting a budget. It was changed to pass the budget when currency is USD. User tested searches for 5, 10 and 15 laptops under $1,500; every returned product had at least one USD offer below $1,500. This is a promising live smoke test, not proof of stable rankings or a local post-filter. A 15-product search took about 30 seconds; no stage-level latency breakdown was supplied.
6. New owner-scoped checkout-offer lookup was added. A call using a valid snapshot on `127.0.0.1:8000` returned HTTP 200 `available:false`, correctly because the current decision was `INVESTIGATE`. Earlier `localhost:8000` requests failed ownership or UUID validation because its browser storage/cookie differs from `127.0.0.1:8000`. Use one origin consistently, including PayPal return/cancel URLs. The checkout UI container was added; interactive manifest/order/authorization/capture UI has **not** been verified.
7. User reported correcting outdated fixture labeling in `main.py`; exact latest `/api/health` behavior needs verification. An API test expecting `checkout_available:false` failed when health returned `true`, and guidance was to restore `false` until the end-to-end checkout is actually ready. The full suite subsequently passed after `.env` was loaded; latest code should be inspected rather than assuming all recommendations were applied.

## 5. Known issues and limitations

### P0 — Address before claiming a complete live investigation, completed checkout, or deploying publicly

0. **Checkout incomplete:** Live PayPal buyer approval has not been verified via Orders API (404 for the recorded order), and no live capture is verified. Do not present the hosted redirect as a completed transaction. Confirm merchant/app identity and order lifecycle before any further capture attempt. The browser checkout UI and return-state restoration are missing.
0a. **Checkout security and recovery:** Existing same-origin middleware accepts requests with no `Origin`; strengthen CSRF protections before public deployment. Capture reservation occurs before remote approval verification, so premature capture attempts can strand `capturing`. Uncertain order/capture outcomes need reconciliation, not blind retries. Authorization acknowledgment read and write are separate operations; bind the exact acknowledged terms atomically. Current `authorized_at` proves an API action was recorded, not independently that a human reviewed terms. The 10-minute manifest expiry can outlast neither prolonged buyer approval nor stalled flow; define explicit expiry semantics. Avoid auto-capture from redirect parameters.
0b. **Controlled merchant claim:** `merchant_id` is descriptive metadata and not verified against the PayPal business account; $1.00 test offer is a simulated checkout associated with a real discovered product, not an actual HP laptop sale. Do not imply arbitrary Channel3 offers can be purchased through Ancilla.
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
12. **Frontend persistence (improved):** browser now restores active SQLite-backed snapshot after refresh/server restart and retries failed catalog assessment without rediscovery. User also reported preserving the original request text and requested count; verify current source and behavior. Browser origins `localhost` and `127.0.0.1` have separate cookies/storage; a failed new discovery can discard the previous snapshot reference. Investigation history shows source/finding and decision transitions, but needs final presentation polish.
13. **Product-category evaluation:** real investigation examples emphasize headphones; synthetic tests include laptops. Expand coverage across categories and variants.
14. **Sponsor deliverables:** PayPal Sandbox backend and authorization gate are implemented, but the live capture and browser UI are incomplete; Elastic and AG Studio/AG Grid remain unimplemented/unverified. No real-world checkout is authorized by a recommendation.
15. **Legacy fixture overlap:** old fixture endpoints and shopping paths coexist; avoid confusing them with live Channel3 flows or counting them as live integration evidence.

## 6. Tests and verification status

**User-reported:** Focused and full backend tests passed after each recent change, including source-provenance negative tests, provider failure persistence, error classification, bounded Gemini retries and worker-thread execution. Earlier suite output showed 184 passed / 1 failed before an intentionally changed `claim_unresolved` assertion was updated; later tests passed. **Latest user-reported full-suite count was 257 passing** after loading `.env`; three investigation API tests failed without `TAVILY_API_KEY` because provider initialization was not fully mocked. These are test-isolation weaknesses. No full-suite run against the newest frontend/backend checkpoint is independently verified. This document does not independently rerun the latest checkout.

Relevant tests (names/locations from the development conversation):

- `test_live_policy.py`, `test_investigation_candidates.py`: policy, eligible claims, attempt budgets.
- `test_live_shopping_persistence.py`: owner/version checks, reservation, investigation save/reload and failures.
- `test_catalog_assessment_merge.py`: claim status transitions, conflict handling, unexpected claim validation.
- `test_investigation_reassessment.py`: deterministic evidence-to-decision transitions.
- `test_investigation.py`: Tavily/KERNEL/Gemini orchestration, source fallback, bounded retrieval, provenance and failure classification.
- `test_external_evidence.py`: Gemini evidence grounding and bounded retry behavior.
- `test_api.py`: live mocked API positive/negative provenance, persistence, failure and duplicate-attempt behavior; legacy fixture API tests.
- `test_kernel_provider.py`, `test_tavily_provider.py`: provider behavior and safety contracts.
- `test_checkout.py`, `test_checkout_persistence.py`, `test_paypal.py`: manifest contracts, controlled offers, ownership, atomic reservation, authorization, mocked order creation and capture, response validation. Checkout route changes also required updating a legacy `test_api.py` assertion from 404 to 422 for malformed order requests.

Before commit:

```bash
python -m pytest backend/tests -q
ruff check backend
git diff --check
git status --short
```

If frontend code changed, also run `node --check frontend/app.js`. No live provider calls are needed for these checks.

## 7. Git checkpoint, remaining work, and handoff

**Git (user-reported):** `feature/kernel-investigation` was pushed at commit `790ed1f` (remote tracking matched when inspected); `main` was at `3dd728f` then. A new `feature/paypal-checkout` branch was created from the KERNEL branch, and the user reports committing and pushing the PayPal foundation and a later checkout checkpoint. **Neither branch is confirmed merged into `main`.** Check `git status --short`, `git branch -vv`, and recent commits before any merge. Do not accidentally stage untracked root-level experimental `test_*.py` scripts, `.env`, SQLite database, or local demo-only `controlled_offers.json` without reviewing its purpose.

**Deadline:** 2026-11-13 01:30 IST; target completed submission by 2026-11-12 22:30 IST. End-semester exams begin November 13. Protect study time and sleep; do not allow provider debugging to dominate the remaining window.

**Submission-critical next steps (in order):**

1. **Investigation quality and UI:** evidence history, decision transitions and product-specific buttons are present. Improve source relevance/provenance carefully; investigate why no live positive evidence-to-recommendation transition has been seen. Keep decision summary prominent above cards and history collapsed below; verify no duplicate global investigation button. User-selected multi-product investigations and concurrency are deferred unless time permits.
2. **Checkout UI:** clearly label controlled $1.00 USD Sandbox demonstration offer; display full manifest; require deliberate exact-term acknowledgment; provide PayPal approval link and safe return-state handling; never auto-capture from `token`/`PayerID`. Show incomplete/uncertain payment states honestly.
3. **Snapshot restoration (largely done):** verify original request text and requested count persist and that a failed new discovery does not erase the previous snapshot. Keep retry assessment tied to the saved snapshot.
4. **Targeted verification:** run Ruff and pytest; test negative checkout cases and real UI flow. Resolve the PayPal order 404 only with a bounded, evidence-based diagnostic. Do not mark a payment `captured` without successful API verification and persisted capture ID.
5. **Demo and submission:** reserve 2–3 hours to record, edit, upload and submit. Demonstrate `RECOMMEND`, `INVESTIGATE`/`ABSTAIN`, genuine evidence and safe checkout separation. Explicitly state live-vs-mocked limitations. Check hackathon submission rules.
6. **Conditional sponsor tools:** AG Grid comparison view if it can be integrated meaningfully in ~1–2 hours; Elastic evidence indexing/search only if the essential flow and demo are secure and time remains (~2–3 hours). Do not claim sponsor integrations that are merely planned. Deployment only if required or quick and safe.

**Deferred beyond submission:** calibrated uncertainty/VOI, full multi-source evidence ledger, comprehensive crash recovery and production payments, exhaustive category benchmarks, broad refactoring.

**Handoff:** Bring the latest actual repository checkout/ZIP plus `PRODUCT_SPEC.md`, `ARCHITECTURE.md`, and this status file to the next session. The old ZIP predates PayPal development. Inspect current code before suggesting edits; the repository, not this status report, is the source of truth for implemented behavior.
