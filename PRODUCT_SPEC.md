# Ancilla — Product Specification

**Status:** Authoritative intended product requirements for the PayPal AI Hackathon 2026 MVP.  
**Updated:** 2026-11-08  
**Priority:** This document supersedes the legacy fixture-oriented README wherever they conflict. It describes desired behavior, **not** a claim that functionality already exists.

## 1. Product vision

Ancilla is a **risk-aware AI shopping agent** that helps people discover products, assess the reliability of product information, investigate decision-relevant uncertainties, and make informed purchasing decisions. With explicit user authorization, it demonstrates a safe transaction through **PayPal Sandbox**.

**Tagline:** *Know when to investigate, when to ask, and when it is safe to act.*

Ancilla's differentiator is **decision-focused uncertainty reduction**: investigate missing or conflicting information when resolving it could materially change a recommendation or prevent a costly mistake. It is a **working hackathon MVP**, not an academic research project. No novel statistical algorithm, calibrated probabilities, or publication-quality evaluation is required.

## 2. Intended user experience

A user enters an open-ended shopping request such as: “Find comfortable wireless headphones under $200; noise cancellation matters more than battery life.” The same system must handle other product categories supported by Channel3, without developer-written category rules.

1. **Interpret:** Extract product intent, budget/currency, hard requirements, soft preferences, and genuine ambiguities. Preserve the user's wording and avoid inventing requirements.
2. **Discover:** Query **live Channel3** product search, optionally refine queries, and retrieve relevant product details, variants and retailer offers. Do not limit the experience to a fixed number of fictional products or to keyboards. A bounded set of candidates per search is normal; a hardcoded product catalog is not.
3. **Compare:** Evaluate relevant candidates against hard constraints and preferences. Display product identity, price/currency, retailer, availability, images, variants, and links where available. Identify potential duplicate product listings.
4. **Assess evidence:** Distinguish product-catalog claims from independently corroborated claims. Surface missing, disputed, weakly supported and potentially outdated information without inventing certainty.
5. **Investigate selectively:** When a meaningful uncertainty could change the recommendation or purchasing safety, use **KERNEL** to gather external evidence, record sources and update assessments. Investigations must not be scripted to produce a predetermined answer.
6. **Decide and explain:** Choose among `INVESTIGATE`, `ASK`, `RECOMMEND`, and `ABSTAIN`; show why the action was selected, what changed after investigation, and what remains unknown.
7. **Purchase safely:** For a clearly identified, controlled demo merchant offer, show an exact purchase summary, obtain explicit approval, and execute a **PayPal Sandbox** checkout with server-side verification. Never imply a Channel3 third-party listing can automatically be bought through Ancilla's merchant account.

## 3. Core differentiator: uncertainty-aware action

Keep three concepts separate:

- **Utility:** How well a product meets the user's requirements and preferences.
- **Epistemic uncertainty:** What decision-relevant facts are missing, conflicting, weakly sourced, or unverified.
- **Action risk:** The consequences of a wrong recommendation or unauthorized/wrong transaction, including hard-constraint failures, variant mismatches and price changes.

Example: An ambiguous two-hour battery-life difference may be unimportant, while disputed compatibility with a user's device may warrant investigation. The agent should prioritize **decision impact**, not merely the largest amount of missing information.

For the MVP, use a transparent, documented heuristic considering claim importance, unresolved evidence, likelihood that a tool can resolve it, and investigation cost/latency. Avoid presenting an LLM-generated confidence number as a calibrated probability. No Dempster–Shafer implementation, Bayesian inference engine, or statistical novelty claim is required.

A model may interpret language, extract claims, suggest searches, and summarize evidence. **Deterministic code** must enforce hard constraints where verifiable, tool budgets, authorization, and payment safety. When evidence is insufficient, the system may ask or abstain.

## 4. Sponsor tools and intended roles

| Tool | Role | MVP expectation |
|---|---|---|
| **Channel3** | Live product discovery, product/variant/offer information | **Non-negotiable**. Use real API data across supported categories. No alternate product-discovery provider or replacement catalogue. |
| **LLM (initially Gemini)** | Request interpretation, grounded evidence reasoning, tool/investigation planning | Required for an actual AI agent; model implementation should be replaceable. |
| **KERNEL** | Browser-based investigation of claims and independent sources | High-priority differentiator; demonstrate at least one genuine investigation. |
| **PayPal Sandbox** | User-authorized checkout of a controlled demo offer | Required for the hackathon commerce demonstration. |
| **Elastic** | Evidence indexing, retrieval, source/provenance search | Integrate meaningfully if time permits after core agent works. |
| **AG Studio / AG Grid** | Interactive comparison and explainability UI; evidence/decision timeline | Use the sponsor's current hackathon tooling where practical, without delaying the functional agent. |
| **Render** | Public deployment and demo accessibility | Strongly preferred for judge-accessible demo. |

Use available sponsor credits responsibly; request extensions/top-ups through the hackathon's official channels where available. Do not make unnecessary calls merely to display sponsor logos. **Fixtures and mocks are permitted for tests and offline debugging only**, not as a substitute for live Channel3 in the delivered product.

## 5. MVP acceptance criteria

A judge can:

- Enter a previously unseen shopping request in a supported Channel3 category.
- See the LLM's interpreted requirements, with no invented budget or mandatory brand.
- See **live Channel3** candidates and retailer offers, with correct currency and product/variant identity.
- See clear comparison against requirements and honest uncertainty indicators.
- Observe a **real** decision-relevant investigation using KERNEL, with attributable evidence and a before/after assessment; an investigation need not change the recommendation every time.
- Understand why Ancilla recommended, asked, investigated, or abstained.
- Review and explicitly approve an exact controlled demo offer, complete a PayPal Sandbox flow, and see verified success or failure status.
- Access a usable browser interface and a reproducible local or hosted demo.

The MVP should handle errors and unavailable providers gracefully; it must not fabricate products, evidence, investigation results or completed purchases.

## 6. Priorities and scope

**P0 — Ship a working end-to-end agent:** Gemini + live Channel3 + category-independent UI + grounded comparison; uncertainty-aware targeted KERNEL investigation; clear decisions; controlled PayPal Sandbox checkout; basic tests, security, and demo.

**P1 — Strengthen the experience:** Elastic evidence search, AG Studio visualization, Render deployment, multi-query search and deduplication, durable investigation history, more robust failure recovery, concise baseline comparison.

**P2 — Only if time remains:** More sophisticated probabilistic uncertainty, specialized subagents, extensive benchmarks, advanced personalization, background jobs, and additional sponsor-specific enhancements.

P0/P1 ordering is pragmatic, not permission to omit mandatory Channel3 or misrepresent sponsor integrations. Prioritize a working vertical slice and then extend it.

**Out of scope:** Arbitrary third-party checkout through Ancilla's PayPal merchant account; real-money autonomous transactions; a full retailer marketplace; custom product catalog as a replacement for Channel3; publication-quality research; guaranteed fraud detection; and a complicated multi-agent platform.

## 7. Quality, safety and evaluation

- **Grounding:** Preserve Channel3 product IDs, exact variants, offer URLs, merchants, currencies and prices. Keep product descriptions distinct from verified evidence. Avoid unsupported product claims.
- **Freshness:** Prices and availability may change; recheck relevant checkout details and require renewed approval on material changes.
- **Uncertainty:** Record missing/conflicting claims and source provenance. Do not treat copied sources as independent confirmation.
- **User agency:** Never silently change hard constraints or capture a payment without explicit authorization.
- **Security:** API keys server-side only; no secrets in Git, logs, model prompts, or client-side responses. Protect publicly exposed credit-consuming endpoints.
- **Reliability:** Timeouts, rate-limit handling, bounded retries, operational safety ceilings, and honest failure states. Distinguish model RPM limits from agent investigation stopping criteria.
- **Testing:** Deterministic unit tests for contracts/policies; mocked integration tests for failures; small real API smoke tests; browser end-to-end checks; sandbox checkout success/cancel/mismatch cases. A few meaningful unseen shopping scenarios matter more than increasing test count alone.
- **Demo:** Show the user request, live discovery, uncertainty, investigation, explanation and checkout. Disclose sandbox and any controlled-offer mapping.

## 8. Non-negotiable product decisions

1. **Channel3 is mandatory** and is the only intended live product-discovery sponsor; do not suggest alternatives.
2. **General-purpose across Channel3-supported categories**; no keyboard-only application or fixed three-product experience.
3. **Hackathon MVP, not research project**; practical novelty through uncertainty-aware behavior.
4. **Real LLM and real investigation**; no scripted success masquerading as autonomy.
5. **Explicit approval and deterministic PayPal trust gate**; no arbitrary retailer purchases.
6. **Small, understandable, manually maintainable codebase**; preserve useful foundations, delete obsolete demo code after auditing dependencies.
7. **Develop and test incrementally**; commit and push verified milestones.

## 9. Implementation status is separate

Do not infer that a requirement is implemented because it appears here. The source repository and a separately maintained `IMPLEMENTATION_STATUS.md` are the source of truth for what currently runs. The legacy README may contain superseded requirements and should be reconciled after code audit.
