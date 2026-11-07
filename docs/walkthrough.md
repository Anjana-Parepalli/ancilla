# From the project idea to working code

Use this alongside the running demo. Each step answers a different question. Keeping them separate is what prevents a good-looking recommendation from becoming an unjustified action.

## 1. Turn a sentence into a shopping brief

**Question:** What must be true, and what would simply be preferable?

For “Find a wireless mechanical keyboard compatible with macOS, under $150, prioritizing typing quality,” macOS, wireless, mechanical, and price below $150 are hard requirements. Typing quality is a soft preference: it helps rank products that satisfy the requirements.

`backend/app/domain/requirements.py` translates the sentence into a `ShoppingRequest`. The UI's “What Ancilla understood” box exposes the result. Unsupported language leads to a clarification request. The parser currently uses explicit rules rather than a model, so its limitations are predictable and testable.

**Why it matters:** If we silently change a user's “must have” into a preference, later reasoning can look sensible while answering the wrong question. This implements the first user-experience step and begins the data contracts in README sections 2 and 5.

## 2. Separate a product from claims about the product

**Question:** What are the options, and where did our beliefs about them come from?

The catalog supplies three fictional keyboards. Each product has an identity, a variant, an offer, and a price. Evidence records separately say things such as “this variant supports macOS,” with a publisher, source group, excerpt, source link, and load timestamp.

See `backend/fixtures/keyboards.json`, `backend/app/providers/catalog.py`, and the `ProductCandidate`/`Evidence` contracts. In the UI, expand “Inspect fixture evidence records.” The local links expose the exact source data; they are not citations to real retailers.

**Why it matters:** A product description is a claim to examine, not a guarantee. Keeping provenance makes contradictions discoverable and avoids treating copied descriptions as independent evidence. This begins the evidence system in README sections 4–6.

## 3. Ask three different evaluators three different questions

**Question:** Is it compatible? How desirable is it? Does it fit the budget?

`backend/app/domain/evaluation.py` contains three ordinary functions. The compatibility evaluator checks required claims. The quality evaluator reads the explicitly fictional typing rating. The value evaluator checks the budget and calculates the remaining budget headroom.

For the default request:

| Candidate | Price | Typing input | Suitability | Initial requirement status |
|---|---:|---:|---:|---|
| Alder M75 | $129 | 92 | 76.4 | Unresolved macOS conflict |
| Boreal S68 | $99 | 78 | 69.2 | Supported |
| Cinder Pro98 | $179 | 96 | 76.8 | Fails the budget |

The typing-first score is `0.8 × typing rating + 0.2 × budget headroom`. Alder's headroom is `(150 − 129) / 150 × 100 = 14`, giving `73.6 + 2.8 = 76.4`.

**Why it matters:** Cinder's strong score cannot override the budget. Alder's strong score cannot erase a compatibility conflict. Utility, uncertainty, and the conditions for action stay distinct, as required in README section 6. These scores are not probabilities.

## 4. Research only a question that can affect the choice

**Question:** Would another piece of evidence be worth acquiring?

Boreal is initially the best supported choice. Alder has a higher suitability score but conflicting macOS evidence. The policy identifies exactly that claim as worth investigating. Cinder is already excluded on price; investigating its compatibility would not help this request.

`backend/app/domain/policy.py` selects the action. `backend/app/orchestrator.py` enforces the allowance, records the attempt, asks the provider for the evidence, and reassesses the products. In the demo, click **Investigate compatibility**.

The lookup reveals the original fictional reviewer's explicit correction: it had tested a prototype, then confirmed the retail variant works. Its earlier negative observation is retained but marked superseded in the assessment. The conflicting claim becomes supported, and Alder becomes the recommendation.

**Why it matters:** We are spending research effort on a decision-relevant uncertainty. This is the smallest observable version of Ancilla's central idea, rather than “do more research about everything.” The current priority is a heuristic; one scripted scenario does not establish that the method is better than other policies.

## 5. Preserve the reasoning, including the earlier answer

**Question:** Can we explain what changed and recover the same session later?

Each decision stores its own assessments. The timeline records the claim investigated, the new evidence IDs, the before/after states, and the cost. `backend/app/persistence.py` saves the session in SQLite. Refreshing the browser restores the last session when its ownership cookie is still present.

**Why it matters:** An explanation should be grounded in the actual history. An agent that only remembers its final answer cannot show why its earlier answer changed. The before/after display implements the visible reasoning requirement in README sections 2 and 9.

## 6. Treat asking, abstaining, and stopping as useful outcomes

Try the missing-budget and $80-budget examples. The first returns `ASK`; the second returns `ABSTAIN`. Set the research allowance to zero for the original request: Ancilla recommends the supported Boreal, while disclosing that the higher-scoring Alder remains unresolved.

Change macOS to Windows and compare again: the irrelevant macOS conflict no longer triggers research. Change “typing quality” to “value”: Boreal becomes preferred, so investigating Alder is unnecessary. These behaviors are covered by automated tests.

**Why it matters:** The system should stop when research cannot help, refuse to invent missing preferences, and stay within the allowed work. This implements the first bounded decision policy from README section 6.

## 7. Keep recommendation and payment authorization separate

The checkout button is unavailable. There is no hidden payment code, no successful PayPal integration, and no manifest approval flow in this slice.

The next payment layer must act like a signed shopping list: exact product, variant, merchant, quantity, total, currency, shipping, expiry, and approval. If checkout differs from that list, prior approval must be invalidated. That deterministic gate comes before connecting payment execution.

**Why it matters:** “I think this product is best” does not mean “you authorized me to spend money.” This is the next major part of README sections 6 and 7, and it remains to be implemented.
