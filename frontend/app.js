"use strict";

const $ = (id) => document.getElementById(id);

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

  if (decision.candidate_id) {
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

  if (action === "investigate" && decision.investigation_target) {
    panel.append(
      element(
        "p",
        "decision-detail",
        `Investigation target: ${decision.investigation_target}`
      )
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

$("request-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  const request = $("request-text").value.trim();
  const limit = Number($("product-limit").value);

  if (!request || !Number.isInteger(limit) || limit < 1 || limit > 30) {
    showError("Enter a valid request and product count between 1 and 30.");
    return;
  }

  $("error-message").hidden = true;
  $("requirements").hidden = true;
  $("results").hidden = true;
  renderDecision(null);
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

      renderProducts(
        assessed.result.products,
        assessed.result.assessments
      );

      renderDecision(
        assessed.result.decision,
        assessed.result.products
      );
    } catch (error) {
      showError(
        "Products were discovered, but AI analysis " +
        "is temporarily unavailable. Your product listings remain visible."
      );
    } finally {
      $("analysis-status").hidden = true;
    }
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
  }
});