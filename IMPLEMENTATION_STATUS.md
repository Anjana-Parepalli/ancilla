# Ancilla — Implementation Status and Development Plan

**Updated:** 2026-11-12  
**Deadline:** 2026-11-13 01:30 IST  
**Purpose:** Current handoff and prioritized remaining work. Replaces historical status appendices and a separate `DEVELOPMENT_PLAN.md`.

> **Evidence standard:** The latest repository was not attached for this document update. Status below is based on the prior inspected ZIP, supplied source snippets, reported tests and live browser/API outcomes. Reinspect current code before editing. Distinguish user-verified outcomes from independently audited code.

## 1. Latest working checkpoint

| Area | Reported state | Qualification |
|---|---|---|
| Live discovery | Working with Channel3 | General-purpose, real catalog; not a fixed fixture catalog |
| Interpretation and assessment | Working with Gemini and deterministic feasibility | Product-identity prompts and non-vacuous hard-constraint safeguard added; cross-category accuracy not fully evaluated |
| Four-action policy | RECOMMEND / ASK / INVESTIGATE / ABSTAIN implemented | Conservative preference dominance and unresolved competitor handling; not calibrated VOI |
| External investigation | Tavily → KERNEL → Gemini → provenance → merge implemented | Genuine positive accepted live evidence-to-decision transition still not reliably demonstrated |
| User-directed investigation | Sequential product choice implemented | UI chooses product; selects unresolved claim automatically; attempted-product button removed after history refresh |
| History and UX | Persistent history, product cards, prominent decision, collapsible history, three numbered sections | Product names and readable failure reasons still need polish |
| Shopping snapshots | Persist across refresh/server restart | Owner-scoped SQLite and frontend restoration reported working |
| PayPal Sandbox | **Live capture verified by user** | Controlled $1.00 Sandbox offer, not a Channel3 retailer purchase |
| Captured receipt | **Persisted across refresh and restart** | Owner/snapshot-scoped SQLite receipt lookup verified by user |
| Tests | User reports `pytest -q` passing | Exact latest count and Ruff status should be recorded on current branch |
| AG Grid / Elasticsearch / Render | Not yet verified as integrated | Planned; do not claim sponsor functionality yet |
| Multi-item cart | Not implemented/verified | Requires UI and payment-contract changes |

### Verified checkout milestone

A Channel3-discovered **Xbox 360 Console with Wireless Controller** (product ID `nQ8M4hv`) was recommended and matched to a controlled Sandbox offer (`ancilla-xbox360-sandbox`). A **$1.00 USD** Sandbox-only order was created, buyer approval verified using PayPal Orders API, and explicit authorization recorded. Ancilla displayed **Sandbox payment captured** with capture ID `2HC783031K669113D`. User subsequently verified receipt persistence across refresh/restart. This is a simulated merchant transaction, **not** a purchase from the Channel3 retailer. The PayPal dashboard has not been independently audited in this handoff.

Earlier failures and fixes: redirect hostname mismatch (`localhost` vs `127.0.0.1`); browser storage loss; read-only approval recovery endpoint; SQLite query column correction (`id`/`payload`); manifest expiry correctly blocked late authorization; subsequent fresh order captured. Do not weaken expiry or bypass capture verification.

## 2. Known risks and limitations

1. **Investigation effectiveness:** Real investigations often produce no accepted evidence. Possible causes include irrelevant Tavily results, thin KERNEL page text, model/variant mismatch, weak excerpt grounding, restrictive source provenance, and provider 503/504/429. Measure each stage before changing validation.
2. **Source provenance:** Exact catalog-offer hostname matching is limited; legitimate manufacturer pages may remain unclassified. Do not auto-trust arbitrary domains or use manufacturer-looking names as verification.
3. **Assessment accuracy:** Prompt changes improved the Xbox console/accessory example but are not a category-general semantic guarantee. Run unseen accessory-vs-product cases.
4. **Checkout scope:** `controlled_offers.json` allows only explicitly configured Sandbox demo offers. Arbitrary Channel3 retailer purchases are unsupported. The $1 charge is not the catalog price.
5. **Recovery:** Captured receipts persist. Automatic recovery of approved-but-uncaptured checkouts after browser storage loss remains incomplete; uncertain capture outcomes require reconciliation.
6. **Deployment:** HTTPS redirects, authentication/CSRF, rate limits, secrets and durable database storage need review before public hosting.
7. **Tests:** Unit tests must mock providers; previously a missing `TAVILY_API_KEY` broke API tests because real constructors ran before mocks. User reports test isolation was corrected.

## 3. Prioritized development roadmap

### P0 — Preserve and ship (must complete)

- [ ] Confirm current Git branch, merged PR and clean `main`; work on a new feature branch. Do not delete unmerged work.
- [ ] Record `ruff check backend`, `pytest -q`, `node --check frontend/app.js` results on the latest source.
- [ ] Verify one stable demo journey with real Channel3 results and a persisted verified Sandbox receipt; avoid unnecessary new captures.
- [ ] Update judge-facing README, `.env.example`, run/deploy instructions, architecture overview and explicit Sandbox limitations.
- [ ] Record demo, complete submission form and verify acceptance **before 2026-11-13 01:30 IST**.

### P1 — Highest-impact polish (timeboxed; stop if submission threatened)

- [ ] **Investigation diagnostics:** for each attempted URL, capture Tavily relevance, KERNEL retrieval status/content, Gemini identity/claim status, provenance result, merge decision and latency. Run a small real evaluation; aim for one honest accepted positive claim transition.
- [ ] **Readable history:** show product title prominently, source and claim, clear acceptance/rejection reason, and before/after status; keep technical IDs secondary.
- [ ] **AG Grid Evidence Fusion Explorer:** populate from actual persisted evidence/attempts, allow sorting/filtering, show provenance and decision transitions. No invented fusion probabilities or demo-only fake evidence.
- [ ] **Cart UX:** add/remove discovered products, adjust quantity, persist cart, warn on unresolved/violated requirements, show source retailer price and Sandbox eligibility separately. Cart selection never overrides recommendation or payment safeguards.
- [ ] **Render:** deploy a judge-accessible HTTPS app with matching PayPal redirects and a durable persistence plan; smoke-test live provider configuration.

### P2 — Conditional extensions (only after P0 and core P1)

- [ ] **Elasticsearch:** index real evidence with source identity, claim, excerpt, timestamp, provenance and rejection reason; demonstrate real queries. It must not replace SQLite payment records or bypass validation.
- [ ] **Multi-line Sandbox checkout:** extend domain manifest, server-side quantity/price/total validation, order payload, capture verification, persistence and tests. Do not simply enable a client-side cart checkout against arbitrary retailer offers.
- [ ] Replace static controlled-offer JSON with a tested, explicit server-side Sandbox simulation service only if the trust boundary remains intact.
- [ ] Improve automatic recovery of approved-but-uncaptured orders and capture reconciliation.
- [ ] Defer bounded concurrency, calibrated VOI and broad refactors unless essential.

## 4. Recommended implementation order

1. Merge the verified checkout baseline, branch for polish, inspect current ZIP.
2. Add readable product names to investigation history and structured stage diagnostics.
3. Demonstrate an actual positive evidence merge or document measured failure causes.
4. Build AG Grid on real evidence records.
5. Build non-payable cart UX and quantity controls, preserving current controlled checkout.
6. Deploy to Render and test persistence/redirects.
7. Add Elasticsearch and multi-line Sandbox checkout only if time remains.
8. Final tests, README, video and submission. **Submission preparation must run in parallel; do not wait for every optional integration.**

## 5. Files and verification commands

Relevant modules: `backend/app/main.py`, `services/investigation.py`, `services/catalog_assessment.py`, `services/shopping.py`, `domain/policy.py`, `domain/checkout.py`, `domain/controlled_offers.py`, `checkout_persistence.py`, `providers/{gemini,tavily,kernel,paypal}.py`, `frontend/{app.js,styles.css,index.html}`. Confirm actual paths and APIs in the newest repository.

```bash
ruff check backend
pytest -q
node --check frontend/app.js
git diff --check
git status --short
```

For the next development session, upload the **latest** repository ZIP excluding `.env`, `.venv`, local SQLite databases, caches and Git internals. The repository, not this handoff, is authoritative for implementation details.

## 6. Document policy

Keep only these core planning documents in the project root: `README.md` (judge-facing), `PRODUCT_SPEC.md` (requirements), `ARCHITECTURE.md` (design/trust boundaries), `IMPLEMENTATION_STATUS.md` (current state and roadmap). Do **not** add `DEVELOPMENT_PLAN.md`; this file owns the roadmap. Retire dated duplicate status files after their useful information is reconciled. Git history preserves old checkpoints.
