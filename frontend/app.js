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

function renderProduct(product) {
  const card = element("article", "candidate-card");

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

  return card;
}

function renderProducts(products) {
  const grid = $("candidate-grid");
  grid.replaceChildren();

  $("candidate-count").textContent =
    `${products.length} PRODUCTS`;

  if (products.length === 0) {
    grid.append(
      element(
        "p",
        "muted",
        "No products were returned. Try refining your request."
      )
    );
  }

  for (const product of products) {
    grid.append(renderProduct(product));
  }

  $("results").hidden = false;
  $("empty-state").hidden = true;
}

async function searchProducts(request, limit) {
  const response = await fetch("/api/shopping/search", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    credentials: "same-origin",
    body: JSON.stringify({ request, limit }),
  });

  let data;

  try {
    data = await response.json();
  } catch {
    throw new Error("The server returned an invalid response.");
  }

  if (!response.ok) {
    throw new Error(
      response.status === 503
        ? "The shopping service is unavailable. Please try again."
        : response.status === 502
          ? "Product discovery failed. Please try again."
          : "Shopping search failed. Please try again."
    );
  }

  return data;
}

$("request-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  const request = $("request-text").value.trim();
  const limit = Number($("product-limit").value);

  if (!request) return;

  $("error-message").hidden = true;
  $("requirements").hidden = true;
  $("results").hidden = true;
  $("empty-state").hidden = false;
  $("candidate-count").textContent = "";

  setBusy(true);

  try {
    const result = await searchProducts(request, limit);

    renderRequirements(result.requirements);
    renderProducts(result.products);
  } catch (error) {
    showError(
      error instanceof TypeError
        ? "Cannot reach Ancilla. Check that the server is running."
        : error.message
    );
  } finally {
    setBusy(false);
  }
});