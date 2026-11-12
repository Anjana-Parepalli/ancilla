# Ancilla — Architecture and Trust Boundaries

**Updated:** 2026-11-12  
**Purpose:** Conceptual design, known implementation boundaries, and safe extension points. Current code must be inspected before making edits.

## System flow

```text
Browser: request → products → decision → investigation → cart → checkout
                              |
                           FastAPI
                              |
            Shopping orchestration and SQLite snapshots
                /                 |                 \
        Gemini interpretation  Channel3 search   Decision policy
        and catalog assessment  + real offers    RECOMMEND / ASK /
                                                 INVESTIGATE / ABSTAIN
                              |
                  User-selected product investigation
                              |
                    Tavily URL discovery
                              |
                    KERNEL page retrieval
                              |
                  Gemini grounded assessment
                              |
                 Identity / provenance validation
                              |
                    Conservative evidence merge
                              |
                     Reassess and persist

Controlled Sandbox checkout (separate trust boundary):
  Recommended catalog product → explicit controlled-offer eligibility
  → immutable purchase manifest → PayPal order → buyer approval
  → exact-term authorization → validated capture → SQLite receipt

Planned extensions:
  AG Grid evidence explorer ← persisted evidence and investigation records
  Elasticsearch index ← validated, attributed evidence records
  Shopping cart → controlled multi-line Sandbox manifests (not arbitrary retail)
  Render → HTTPS hosting, secret configuration, durable persistence
```

## Current module responsibilities

- `backend/app/domain/`: Pydantic contracts and deterministic policies. No provider SDK dependencies in pure domain logic.
- `backend/app/providers/gemini.py`: interpretation, catalog assessment, external evidence reasoning.
- `backend/app/providers/channel3.py` (confirm exact filename in current repository): live catalog integration; preserve source IDs, offer prices, currencies, variants, and URLs.
- `backend/app/providers/tavily.py`: external URL search.
- `backend/app/providers/kernel.py`: browser retrieval, text extraction, network safety checks.
- `backend/app/services/investigation.py`: bounded source attempts, provider failure handling, source classification.
- `backend/app/services/catalog_assessment.py`: feasibility and conservative evidence merging.
- `backend/app/domain/policy.py`: deterministic action selection and decision-relevant investigation eligibility.
- `backend/app/services/shopping.py`: shopping result, investigation context and history.
- `backend/app/persistence.py`: shopping snapshot persistence, browser ownership, optimistic reservation.
- `backend/app/domain/checkout.py` and `domain/controlled_offers.py`: immutable purchase and controlled-offer contracts.
- `backend/app/checkout_persistence.py`: checkout state, order/capture reservations, authorization and receipt persistence.
- `backend/app/providers/paypal.py`: PayPal Sandbox Orders v2 and validation.
- `backend/app/main.py`: API routes and orchestration; keep provider initialization testable.
- `frontend/`: request, products, decisions, investigation history, checkout and persisted receipt UI.

## Evidence trust boundary

1. Catalog fields are **catalog claims**, not independent corroboration.
2. Search results are candidates for retrieval, not evidence.
3. KERNEL text is untrusted source material. Preserve URL, publisher, retrieval status and excerpt.
4. Gemini must match the specific product/variant and assess the exact claim. Its judgment is not itself proof of source identity.
5. Provenance and excerpt checks gate acceptance. A retailer-host match does not prove independence or factual truth.
6. Unknown, insufficient, and conflicting evidence must not silently become supported.
7. Persist why an investigation did or did not change a claim. The overall product badge may remain unresolved even if one claim improves.
8. Elasticsearch is a secondary search index, not an authoritative evidence or payment database. Cached evidence must be revalidated for product identity, provenance and freshness before use.

## Checkout trust boundary

- Only server-controlled Sandbox offers may produce payable manifests. The current `controlled_offers.json` is an explicit deny-by-default registry, not a retailer inventory or proof of merchant affiliation.
- A recommendation is not purchase authorization; adding to cart is not purchase authorization; returning from PayPal is not verified capture.
- Use server-authoritative Decimal/minor-unit amounts, exact currency and line items, expiry, snapshot/owner binding and idempotent operations.
- Preserve explicit user authorization, server-side PayPal order verification and capture-response validation.
- Never retry uncertain captures blindly. Read-only recovery and reconciliation must not reserve or mutate capture state.
- Persist receipts in SQLite and display them only from owner-scoped server records; browser storage is navigation convenience, not payment proof.

## Deployment requirements

- Keep `.env` and provider secrets out of Git and frontend code; `.env.example` contains placeholders only.
- Use one configured public HTTPS origin for PayPal return/cancel URLs; localhost and 127.0.0.1 have different browser storage origins.
- SQLite on ephemeral hosting requires an explicit persistence strategy or database migration before relying on durable receipts.
- Protect publicly exposed, credit-consuming APIs with suitable authentication/ownership checks, CSRF safeguards and rate limits.
- Use dependency injection/test doubles so `pytest -q` runs without live provider keys.
- Check Render deployment constraints, Elasticsearch service configuration and AG Grid licensing before claiming production integrations.

## Verification philosophy

Deterministic tests verify contracts and safety invariants. Live smoke tests verify real provider behavior. Browser tests verify user experience. A passing test suite does not prove live evidence-resolution quality or arbitrary retailer checkout capability.

See `PRODUCT_SPEC.md` for intended behavior and `IMPLEMENTATION_STATUS.md` for observed progress and prioritized next work.
