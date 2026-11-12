"use strict";

const $ = (id) => document.getElementById(id);
let activeSnapshotId = null;
let investigationBusy = false;
let activeDecision = null;
let activeInvestigations = [];
const SNAPSHOT_STORAGE_KEY = "ancilla_active_snapshot";
const REQUEST_STORAGE_KEY = "ancilla_request_inputs";

function resizeRequestTextarea() {
  const textarea = $("request-text");

  textarea.style.height = "auto";
  textarea.style.height =
    `${Math.min(textarea.scrollHeight, 288)}px`;
}

function element(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

function formatMoney(amount, currency) {
  if (amount == null || !currency) {
    return "Price unavailable";
  }

  try {
    return new Intl.NumberFormat("en", {
      style: "currency",
      currency: currency,
    }).format(Number(amount));
  } catch {
    return `${amount} ${currency}`;
  }
}

function setBusy(busy) {
  $("request-form").setAttribute("aria-busy", String(busy));

  $("request-form")
    .querySelectorAll("button, textarea, input, select")
    .forEach((node) => {
      node.disabled = busy;
    });

  $("compare-button").textContent = busy
    ? "Searching products…"
    : "Find products ↗";
}

function showError(message) {
  $("error-message").textContent = message;
  $("error-message").hidden = false;
}

function showProgress(message) {
  const container = $("empty-state");

  container.replaceChildren(
    element("p", "muted", message)
  );

  container.hidden = false;
}

function renderRequirements(requirements) {
  const container = $("requirements");
  container.replaceChildren();

  container.append(
    element("h3", "", "What Ancilla understood")
  );

  const details = element("dl");

  const fields = [
    ["Search query", requirements.search_query],
    [
      "Budget",
      requirements.budget == null
        ? "Not specified"
        : formatMoney(
            requirements.budget,
            requirements.currency
          ),
    ],
    [
      "Hard constraints",
      requirements.hard_constraints.join(", ") || "None specified",
    ],
    [
      "Preferences",
      requirements.preferences.join(", ") || "None specified",
    ],
  ];

  for (const [label, value] of fields) {
    details.append(
      element("dt", "", label),
      element("dd", "", value)
    );
  }

  container.append(details);

  if (requirements.clarification_needed.length > 0) {
    container.append(
      element("h4", "", "Clarification needed")
    );

    for (const question of requirements.clarification_needed) {
      container.append(element("p", "", question));
    }
  }

  container.hidden = false;
}

function renderAssessment(assessment) {
  const container = element("section", "product-assessment");

  const labels = {
    satisfied: "No unresolved hard constraints",
    violated: "Hard constraint violated",
    unresolved: "Requirements need verification",
  };

  container.append(
    element(
      "p",
      `assessment-status status-${assessment.feasibility}`,
      labels[assessment.feasibility] || "Assessment unavailable"
    )
  );

  const details = document.createElement("details");
  details.className = "assessment-details";

  const summary = element(
    "summary",
    "",
    "View assessment details"
  );

  details.append(summary);

  if (assessment.hard_constraints.length > 0) {
    details.append(
      element("h5", "", "Hard constraints")
    );

    for (const claim of assessment.hard_constraints) {
      const item = element("div", "assessment-claim");

      item.append(
        element("strong", "", claim.claim),
        element("p", "muted", claim.explanation)
      );

      details.append(item);
    }
  }

  if (assessment.preferences.length > 0) {
    details.append(
      element("h5", "", "Preferences")
    );

    for (const preference of assessment.preferences) {
      const item = element("div", "assessment-claim");

      item.append(
        element("strong", "", preference.claim),
        element("p", "muted", preference.explanation)
      );

      details.append(item);
    }
  }

  if (assessment.important_unknowns.length > 0) {
    details.append(
      element("h5", "", "Unresolved questions")
    );

    const list = document.createElement("ul");

    for (const unknown of assessment.important_unknowns) {
      list.append(element("li", "", unknown));
    }

    details.append(list);
  }

  details.append(
    element(
      "p",
      "assessment-disclaimer",
      "Catalog-based assessment. Product claims have not been independently verified."
    )
  );

  container.append(details);

  return container;
}

function renderProduct(product, assessment = null) {
  const card = element("article", "candidate-card");

  const isRecommended =
    String(activeDecision?.action || "").toLowerCase() === "recommend" &&
    activeDecision.candidate_id === product.id;

  if (isRecommended) {
    card.classList.add("candidate-recommended");

    card.append(
      element(
        "span",
        "recommendation-badge",
        "✓ Ancilla's recommendation"
      )
    );
  }

  console.log("Product images:", product.id, product.images);

  const imageUrl = product.images
    .map((image) => image.url || image.src)
    .find((url) => {
      if (typeof url !== "string") return false;

      try {
        return new URL(url).protocol === "https:";
      } catch {
        return false;
      }
    });

  if (imageUrl) {
    const image = document.createElement("img");
    image.src = imageUrl;
    image.alt = product.title;
    image.loading = "lazy";
    image.className = "catalog-image";
    card.append(image);
  }

  card.append(element("h3", "", product.title));

  if (product.description) {
    card.append(
      element(
        "p",
        "product-description",
        product.description
      )
    );
  }

  if (product.offers.length === 0) {
    card.append(
      element("p", "muted", "No retailer offers available.")
    );
  }

  for (const offer of product.offers) {
    const offerBox = element("div", "catalog-offer");

    offerBox.append(
      element("strong", "", offer.domain),
      element(
        "p",
        "",
        formatMoney(
          offer.price.price,
          offer.price.currency
        )
      )
    );

    if (offer.availability) {
      offerBox.append(
        element("p", "muted", offer.availability)
      );
    }

    try {
      const url = new URL(offer.url);

      if (url.protocol === "https:" || url.protocol === "http:") {
        const link = element("a", "", "View retailer offer ↗");
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        offerBox.append(link);
      }
    } catch {
      // Ignore invalid retailer URLs.
    }

    card.append(offerBox);
  }

  if (assessment) {
    card.append(renderAssessment(assessment));
  }

  const alreadyInvestigated = (
    activeInvestigations || []
  ).some(
    (investigation) =>
      investigation.product_id === product.id
  );

  if (
    assessment?.feasibility === "unresolved" &&
    activeSnapshotId &&
    !alreadyInvestigated
  ) {
    const unresolvedClaims = (
      assessment.hard_constraints || []
    ).filter((item) =>
      ["unknown", "insufficient_evidence", "conflicting"]
        .includes(item.status)
    );

    if (unresolvedClaims.length > 0) {
      const investigationBox = element(
        "div",
        "product-investigation"
      );

      investigationBox.append(
        element(
          "p",
          "muted",
          "Ancilla can investigate the missing evidence for this product."
        )
      );

      const button = element(
        "button",
        "primary-button",
        "Investigate this product ↗"
      );

      button.type = "button";
      button.disabled = investigationBusy;

      button.addEventListener("click", () => {
        // Automatically select the first unresolved mandatory claim.
        // The user chooses the product, not the requirement.
        const claim = unresolvedClaims[0].claim;

        void runInvestigation(product.id, claim, button);
      });

      investigationBox.append(button);
      card.append(investigationBox);
    }
  }

  return card;
}

function renderProducts(products, assessments = []) {
  const grid = $("candidate-grid");
  grid.replaceChildren();

  $("candidate-count").textContent =
    `${products.length} PRODUCTS`;

  const assessmentMap = new Map(
    assessments.map((assessment) => [
      assessment.product_id,
      assessment,
    ])
  );

  if (products.length === 0) {
    grid.append(
      element(
        "p",
        "muted",
        "No products were returned. Try refining your request."
      )
    );
  }

  const feasibilityOrder = {
    satisfied: 0,
    unresolved: 1,
    violated: 2,
  };

  const sortedProducts = [...products].sort((a, b) => {
    if (
      String(activeDecision?.action || "").toLowerCase() === "recommend"
    ) {
      const recommendedId = activeDecision.candidate_id;

      if (a.id === recommendedId) return -1;
      if (b.id === recommendedId) return 1;
    }

    const statusA = assessmentMap.get(a.id)?.feasibility;
    const statusB = assessmentMap.get(b.id)?.feasibility;

    const priorityA = feasibilityOrder[statusA] ?? 1;
    const priorityB = feasibilityOrder[statusB] ?? 1;

    return priorityA - priorityB;
  });

  for (const product of sortedProducts) {
    grid.append(
      renderProduct(product, assessmentMap.get(product.id))
    );
  }

  $("results").hidden = false;
  $("empty-state").hidden = true;
}

function renderDecision(decision, products = []) {
  const panel = $("decision-panel");
  activeDecision = decision;
  panel.replaceChildren();

  if (!decision) {
    panel.hidden = true;
    return;
  }

  const labels = {
    recommend: "Ancilla recommends a product",
    ask: "Ancilla needs clarification",
    investigate: "Further investigation recommended",
    abstain: "Ancilla cannot recommend yet",
  };

  const action = String(decision.action || "").toLowerCase();

  if (!Object.hasOwn(labels, action)) {
    panel.hidden = true;
    return;
  }

  panel.className = `decision-panel decision-${action}`;

  panel.append(
    element("h3", "", labels[action]),
    element("p", "decision-reason", decision.reason)
  );

  if (decision.candidate_id && action !== "investigate") {
    const product = products.find(
      (item) => item.id === decision.candidate_id
    );

    panel.append(
      element(
        "p",
        "decision-product",
        product
          ? `Product: ${product.title}`
          : `Product ID: ${decision.candidate_id}`
      )
    );
  }

  if (action === "ask" && decision.question) {
    panel.append(
      element("p", "decision-detail", decision.question)
    );
  }

  if (action === "recommend") {
    panel.append(
      element(
        "p",
        "decision-disclaimer",
        "Recommendation based on available evidence. " +
        "Independent verification and checkout authorization " +
        "are separate steps."
      )
    );
  }

  panel.hidden = false;
}

function renderInvestigations(investigations = []) {
  activeInvestigations = investigations || [];

  const panel = $("investigation-panel");
  panel.replaceChildren();

  if (!investigations.length) {
    panel.hidden = true;
    return;
  }

  const details = document.createElement("details");
  details.className = "investigation-details";

  const summary = element(
    "summary",
    "",
    `Evidence & verification history (${investigations.length})`
  );

  details.append(summary);

  const timeline = element("div", "investigation-timeline");

  for (const record of investigations) {
    const item = element("article", "investigation-record");

    item.append(
      element(
        "h4",
        "",
        `Product ${record.product_id} — ${record.claim}`
      ),
      element(
        "p",
        "muted",
        `Outcome: ${record.outcome}`
      )
    );

    if (record.source_title || record.source_url) {
      const source = element("p", "investigation-source");

      if (record.source_url) {
        try {
          const url = new URL(record.source_url);

          if (url.protocol === "https:") {
            const link = element(
              "a",
              "",
              record.source_title || url.hostname
            );

            link.href = url.href;
            link.target = "_blank";
            link.rel = "noopener noreferrer";

            source.append(link);
          }
        } catch {
          source.textContent = "Invalid source URL";
        }
      } else {
        source.textContent = record.source_title;
      }

      item.append(source);
    }

    if (record.evidence_excerpt) {
      const quote = element(
        "blockquote",
        "investigation-evidence",
        record.evidence_excerpt
      );

      item.append(quote);
    }

    if (record.evidence_explanation) {
      item.append(
        element(
          "p",
          "muted",
          record.evidence_explanation
        )
      );
    }

    if (record.finding_status) {
      item.append(
        element(
          "p",
          "investigation-finding",
          `Evidence assessment: ${record.finding_status}`
        )
      );
    }

    if (record.failure_reason) {
      item.append(
        element(
          "p",
          "investigation-failure",
          `Investigation failed: ${record.failure_reason}`
        )
      );
    }

    const before = record.decision_before?.action;
    const after = record.decision_after?.action;

    if (before || after) {
      item.append(
        element(
          "p",
          "investigation-transition",
          `Decision: ${before || "unknown"} → ${after || "unknown"}`
        )
      );
    }

    timeline.append(item);
  }

  details.append(timeline);
  panel.append(details);
  panel.hidden = false;
}

async function shoppingRequest(url, options = {}) {
  let response;

  try {
    response = await fetch(url, {
      credentials: "same-origin",
      ...options,
    });
  } catch {
    throw new Error("Cannot reach Ancilla. Check that the server is running.");
  }

  if (!response.ok) {
    if (response.status === 409) {
      throw new Error("Assessment is already running or completed.");
    }

    if (response.status === 404) {
      throw new Error("Shopping session not found.");
    }

    if (response.status === 502 || response.status === 503) {
      throw new Error("The shopping service is temporarily unavailable.");
    }

    throw new Error(`Shopping request failed (HTTP ${response.status}).`);
  }

  try {
    return await response.json();
  } catch {
    throw new Error("Ancilla returned an invalid response.");
  }
}

async function renderCheckoutEligibility(snapshot) {
  const panel = $("checkout-panel");
  panel.replaceChildren();
  panel.hidden = true;

  const snapshotId = snapshot.snapshot_id;

  if (snapshot.status !== "assessed") {
    return;
  }

  if (snapshot.result?.decision?.action !== "recommend") {
    panel.hidden = false;

    panel.append(
      element("h3", "", "PayPal Sandbox checkout"),
      element(
        "p",
        "muted",
        "Checkout is unavailable because Ancilla has not " +
        "recommended a product. Mandatory requirements or " +
        "decision-relevant uncertainties must be resolved first."
      )
    );

    return;
  }

  panel.hidden = false;
  panel.append(
    element("h3", "", "PayPal Sandbox checkout"),
    element("p", "muted", "Checking controlled checkout eligibility…")
  );

  try {
    const response = await shoppingRequest(
      `/api/shopping/${encodeURIComponent(snapshotId)}/checkout-offer`
    );

    // Ignore responses belonging to an older shopping session.
    if (activeSnapshotId !== snapshotId) {
      return;
    }

    panel.replaceChildren(
      element("h3", "", "PayPal Sandbox checkout")
    );

    if (!response.available) {
      panel.append(
        element(
          "p",
          "muted",
          "No controlled PayPal Sandbox offer is available " +
          "for this recommendation. Retailer checkout is not supported."
        )
      );
      return;
    }

    panel.append(
      element("p", "", response.product_title),
      element(
        "p",
        "checkout-price",
        formatMoney(response.unit_price, response.currency)
      ),
      element(
        "p",
        "muted",
        "Sandbox-only offer. No payment has been initiated."
      )
    );

    const button = element(
      "button",
      "primary-button",
      "Review Sandbox purchase ↗"
    );

    button.type = "button";
    button.dataset.offerId = response.offer_id;
    button.disabled = true;

    panel.append(button);
  } catch (error) {
    if (activeSnapshotId !== snapshotId) {
      return;
    }

    panel.replaceChildren(
      element("h3", "", "PayPal Sandbox checkout"),
      element("p", "muted", `Eligibility check failed: ${error.message}`)
    );
  }
}

function renderShoppingSnapshot(snapshot) {
  activeSnapshotId = snapshot.snapshot_id;

  renderRequirements(snapshot.result.requirements);

  renderDecision(
    snapshot.result.decision,
    snapshot.result.products
  );

  renderInvestigations(
    snapshot.result.investigations || []
  );

  renderProducts(
    snapshot.result.products,
    snapshot.result.assessments
  );

  void renderCheckoutEligibility(snapshot);

  if (snapshot.status === "discovered") {
    const button = element(
      "button",
      "primary-button",
      "Retry AI analysis ↗"
    );

    button.type = "button";
    button.addEventListener("click", retryAssessment);

    $("decision-panel").replaceChildren(button);
    $("decision-panel").hidden = false;
  }

  $("analysis-status").hidden = true;
}

async function runInvestigation(productId, claim, clickedButton) {
  if (
    !activeSnapshotId ||
    investigationBusy ||
    !productId ||
    !claim
  ) {
    return;
  }

  const snapshotId = activeSnapshotId;

  investigationBusy = true;
  $("error-message").hidden = true;

  // Disable every product investigation button.
  const buttons = $("candidate-grid").querySelectorAll(
    ".product-investigation button"
  );

  buttons.forEach((button) => {
    button.disabled = true;
  });

  // Show progress on the selected product's button.
  clickedButton.textContent = "Investigating this product…";
  clickedButton.classList.add("investigation-loading");
  clickedButton.setAttribute("aria-busy", "true");

  try {
    const updated = await shoppingRequest(
      `/api/shopping/${encodeURIComponent(snapshotId)}/investigate`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          product_id: productId,
          claim,
        }),
      }
    );

    if (activeSnapshotId !== snapshotId) {
      return;
    }

    renderRequirements(updated.result.requirements);

    renderDecision(
      updated.result.decision,
      updated.result.products
    );

    renderInvestigations(
      updated.result.investigations || []
    );

    renderProducts(
      updated.result.products,
      updated.result.assessments
    );

    void renderCheckoutEligibility(updated);

  } catch (error) {
    if (activeSnapshotId === snapshotId) {
      showError(error.message);
    }
  } finally {
    investigationBusy = false;

    if (activeSnapshotId === snapshotId) {
      // The card may have been replaced after rendering.
      const currentButtons = $("candidate-grid").querySelectorAll(
        ".product-investigation button"
      );

      currentButtons.forEach((button) => {
        button.disabled = false;
      });

      if (clickedButton.isConnected) {
        clickedButton.textContent = "Investigate this product ↗";
        clickedButton.classList.remove("investigation-loading");
        clickedButton.removeAttribute("aria-busy");
      }
    }
  }
}

$("request-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  activeSnapshotId = null;
  localStorage.removeItem(SNAPSHOT_STORAGE_KEY);

  const request = $("request-text").value.trim();
  const limit = Number($("product-limit").value);

  if (!request || !Number.isInteger(limit) || limit < 1 || limit > 30) {
    showError("Enter a valid request and product count between 1 and 30.");
    return;
  }

  localStorage.setItem(
    REQUEST_STORAGE_KEY,
    JSON.stringify({ request, limit })
  );

  $("error-message").hidden = true;
  $("requirements").hidden = true;
  $("results").hidden = true;
  activeInvestigations = [];
  renderDecision(null);
  $("checkout-panel").replaceChildren();
  $("checkout-panel").hidden = true;
  renderInvestigations([]);
  $("candidate-count").textContent = "";

  setBusy(true);
  showProgress("Interpreting your request and discovering products…");

  try {
    // Stage 1: Gemini interpretation + Channel3 discovery.
    const discovered = await shoppingRequest(
      "/api/shopping/discover",
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ request, limit }),
      }
    );

    activeSnapshotId = discovered.snapshot_id;
    localStorage.setItem(SNAPSHOT_STORAGE_KEY, activeSnapshotId);

    renderRequirements(discovered.result.requirements);

    renderProducts(
      discovered.result.products,
      discovered.result.assessments
    );

    $("compare-button").textContent = "Analyzing products…";

    // No catalog analysis is necessary without products or textual claims.
    const requirements = discovered.result.requirements;

    if (
      discovered.result.products.length === 0 ||
      (
        requirements.hard_constraints.length === 0 &&
        requirements.preferences.length === 0
      )
    ) {
      renderDecision(
        discovered.result.decision,
        discovered.result.products
      );

      return;
    }

    // Stage 2: Assess catalog information.
    $("candidate-count").textContent = `${discovered.result.products.length} PRODUCTS`;

    $("analysis-status").textContent = "Analyzing catalog claims and unresolved requirements…";

    $("analysis-status").hidden = false;

    try {
      const assessed = await shoppingRequest(
        `/api/shopping/${encodeURIComponent(
          discovered.snapshot_id
        )}/assess`,
        {
          method: "POST",
        }
      );

      renderDecision(
        assessed.result.decision,
        assessed.result.products
      );

      renderInvestigations(assessed.result.investigations);

      renderProducts(
        assessed.result.products,
        assessed.result.assessments
      );

      void renderCheckoutEligibility(assessed);
    } catch (error) {
      showError(
        "AI analysis is temporarily unavailable. " +
        "Your discovered products have been saved."
      );

      const saved = await shoppingRequest(
        `/api/shopping/${encodeURIComponent(activeSnapshotId)}`
      );

      renderShoppingSnapshot(saved);
    } finally {
      $("analysis-status").hidden = true;
    }
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
  }
});

async function retryAssessment() {
  if (!activeSnapshotId) {
    return;
  }

  $("error-message").hidden = true;
  $("analysis-status").textContent =
    "Retrying AI analysis of your saved products…";
  $("analysis-status").hidden = false;

  try {
    const assessed = await shoppingRequest(
      `/api/shopping/${encodeURIComponent(activeSnapshotId)}/assess`,
      { method: "POST" }
    );

    renderShoppingSnapshot(assessed);
  } catch (error) {
    showError(error.message);
  } finally {
    $("analysis-status").hidden = true;
  }
}

const requestTextarea = $("request-text");

function resizeRequestTextarea() {
  requestTextarea.style.height = "auto";
  requestTextarea.style.height =
    `${requestTextarea.scrollHeight}px`;
}

requestTextarea.addEventListener("input", resizeRequestTextarea);

async function restoreShoppingSnapshot() {
  const snapshotId = localStorage.getItem(
    SNAPSHOT_STORAGE_KEY
  );

  if (!snapshotId) {
    return;
  }

  try {
    $("analysis-status").textContent =
      "Restoring your previous shopping session…";

    $("analysis-status").hidden = false;

    const snapshot = await shoppingRequest(
      `/api/shopping/${encodeURIComponent(snapshotId)}`
    );

    renderShoppingSnapshot(snapshot);

    const savedInputs = localStorage.getItem(
      REQUEST_STORAGE_KEY
    );

    if (savedInputs) {
      try {
        const { request, limit } = JSON.parse(savedInputs);

        if (typeof request === "string") {
          $("request-text").value = request;
        }

        resizeRequestTextarea();

        if (
          Number.isInteger(limit) &&
          limit >= 1 &&
          limit <= 30
        ) {
          $("product-limit").value = String(limit);
        }
      } catch {
        localStorage.removeItem(REQUEST_STORAGE_KEY);
      }
    }
  } catch (error) {
    localStorage.removeItem(SNAPSHOT_STORAGE_KEY);
    activeSnapshotId = null;

    $("analysis-status").hidden = true;

    if (!error.message.includes("not found")) {
      showError(error.message);
    }
  }
}

restoreShoppingSnapshot();

$("request-text").addEventListener(
  "input",
  resizeRequestTextarea
);

resizeRequestTextarea();