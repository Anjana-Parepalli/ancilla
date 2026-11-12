# Ancilla — Product Specification

**Updated:** 2026-11-12  
**Purpose:** Intended product behavior and acceptance criteria, not proof of implementation.  
**Deadline:** 2026-11-13 01:30 IST.

## Vision

Ancilla is a general-purpose, uncertainty-aware shopping agent. It discovers real products through Channel3, distinguishes product claims from verified evidence, and decides when to **RECOMMEND, ASK, INVESTIGATE, or ABSTAIN**. It demonstrates explicitly authorized commerce through PayPal Sandbox.

**Tagline:** Know when to investigate, when to ask, and when it is safe to act.

## Non-negotiable principles

1. **Live Channel3 discovery:** no fixed fictional product catalog or category-specific replacement. Support varied Channel3 categories.
2. **Product identity is mandatory:** an accessory compatible with the requested product is not the product itself; bundles may qualify when the primary product is included.
3. **Evidence-aware decisions:** keep hard constraints, soft preferences, missing evidence, conflicting evidence, and action risk distinct. Do not fabricate confidence scores or claim calibrated probabilities.
4. **Deterministic safety boundaries:** models interpret and assess; deterministic code enforces feasibility, investigation budgets, source acceptance, checkout eligibility, authorization, and capture verification.
5. **Truthful commerce:** Channel3 retailer offers are not automatically payable through Ancilla. Sandbox payments are simulated transactions through a controlled merchant, not retailer purchases.
6. **Human agency:** the user may direct investigation priority and choose cart items, but this must not change evidence truth or silently override purchase safeguards.

## Target user journey

1. Enter a natural-language request, budget, mandatory constraints, and preferences.
2. Discover real Channel3 products, including available offers, variants, price, currency, and retailer links where provided.
3. Assess product identity and hard constraints, distinguishing supported, contradicted, conflicting, unknown, and insufficient evidence.
4. See the overall decision prominently above product cards; see recommendation, feasibility, and provenance explanations.
5. Choose a product for bounded external investigation. Ancilla selects an eligible unresolved claim; Tavily discovers sources, KERNEL retrieves pages, Gemini assesses identity and excerpts, and deterministic validation determines whether evidence can be merged.
6. Inspect readable investigation history and an evidence-fusion view showing accepted/rejected findings and before/after claim status.
7. Add products to a shopping cart, adjust quantities, and remove items. Cart selection is not equivalent to a recommendation or permission to charge.
8. For eligible controlled Sandbox offers, review an immutable manifest, explicitly authorize exact terms, approve via PayPal, and receive a server-verified capture receipt. The UI must distinguish approval from capture.
9. Resume shopping after checkout without changing the meaning of a completed receipt.

## Sponsor responsibilities

| Tool | Intended role | Acceptance evidence |
|---|---|---|
| Channel3 | Live product discovery and offer data | Unseen-category searches returning actual catalog results |
| Gemini | Structured request and evidence interpretation | Grounded assessments with schema validation and failure handling |
| Tavily | External source discovery | Actual relevant URLs and recorded search outcomes |
| KERNEL | Webpage retrieval for investigations | Retrieved source text and auditable outcomes |
| PayPal Sandbox | Controlled checkout | Verified buyer approval, explicit authorization, captured transaction and persisted receipt |
| AG Grid / AG Studio | Interactive evidence fusion and comparison | Real claim/source rows, filtering, provenance and status transitions |
| Elasticsearch | Searchable evidence index | Indexed records with real retrieval queries; no bypass of provenance validation |
| Render | Judge-accessible deployment | Working HTTPS application, configured secrets, persistent data, safe PayPal redirects |

## Shopping-cart and payment boundary

- A **shopping cart** may contain any discovered listing, including unresolved or non-recommended items, with conspicuous eligibility warnings.
- A **payable Sandbox cart** may include only offers authorized by the server's controlled-merchant policy.
- Quantity and multi-item payment require server-validated line items, authoritative Decimal/minor-unit totals, immutable manifest terms, idempotency, and capture verification. The existing single-item checkout must not be weakened to accelerate this work.
- Catalog price and simulated Sandbox charge must be shown separately when they differ. Selecting the cheapest catalog offer is a comparison feature, **not** evidence that the retailer supports Ancilla checkout.
- `controlled_offers.json` currently implements a deny-by-default demo-offer registry. Replace it only when a tested server-side controlled-offer service provides equivalent or stronger guarantees.

## Evaluation and demonstration criteria

- Category-diverse tests distinguish a requested product from accessories, parts, and replicas.
- At least one real investigation is traced through Tavily → KERNEL → Gemini → provenance → merge, including a clear outcome. A positive claim transition is a priority, but must not be staged or invented.
- Failure cases are visible and honest: model unavailable, no useful page, identity mismatch, untrusted provenance, exhausted budget, and payment not verified.
- Unit/API tests run without external credentials through mocks; live smoke tests use real configured providers.
- The demo distinguishes actual completed capabilities from planned ones, and Sandbox transactions from real retail purchases.

## Scope guardrails

Out of scope for this hackathon: arbitrary real-retailer purchases through Ancilla's merchant account; real-money autonomous transactions; fabricated evidence or success; calibrated uncertainty claims; speculative multi-agent frameworks; and broad refactoring that risks the verified payment workflow.

See `ARCHITECTURE.md` for system boundaries and `IMPLEMENTATION_STATUS.md` for the latest verified checkpoint and development roadmap.
