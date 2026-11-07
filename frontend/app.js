"use strict";

const $ = (id) => document.getElementById(id);
const money = (value) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(Number(value));
const claimName = { macos: "macOS", windows: "Windows", wireless: "Wireless", mechanical: "Mechanical", typing_quality: "Typing quality" };
const examples = {
  conflict: "Find a wireless mechanical keyboard compatible with macOS, under $150, prioritizing typing quality.",
  budget: "Find a wireless mechanical keyboard for macOS, under $80, prioritizing typing quality.",
  missing: "Find a wireless mechanical keyboard for macOS, prioritizing typing quality.",
};
let currentSession = null;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function sourceLink(record) {
  const link = element("a", "", `${record.source_label} ↗`);
  link.href = `/api/fixtures/evidence/${encodeURIComponent(record.id)}`;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function setBusy(busy, message = "Comparing…") {
  $("request-form").setAttribute("aria-busy", String(busy));
  document.querySelectorAll("#request-form button, #request-form textarea, #request-form select, .examples button, #investigate-button")
    .forEach((node) => { node.disabled = busy; });
  $("compare-button").textContent = busy ? message : "Compare keyboards ↗";
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  let response;
  try { response = await fetch(path, { ...options, credentials: "same-origin" }); }
  catch { throw new Error("Cannot reach the local app. Check that the server is running, then try again."); }
  const data = await response.json();
  if (!response.ok) {
    const message = typeof data.detail === "string" ? data.detail : "Check your request and try again.";
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return data;
}

function showError(error) {
  $("error-message").textContent = error.message;
  $("error-message").hidden = false;
}

function rememberSession(id) {
  try { localStorage.setItem("ancilla-session", id); } catch { /* Storage is optional. */ }
}

function renderRequirements(request) {
  const box = $("requirements");
  box.replaceChildren(element("h3", "", "What Ancilla understood"));
  const details = element("dl");
  const fields = [
    ["Budget", request.budget ? `${request.budget_inclusive ? "≤" : "<"} ${money(request.budget)}` : "Missing"],
    ["System", claimName[request.operating_system] || "Missing"],
    ["Wireless", request.wireless === true ? "Required" : "Not specified"],
    ["Mechanical", request.mechanical ? "Required" : "Not specified"],
    ["Priority", { typing_quality: "Typing quality", value: "Value", balanced: "Balanced" }[request.preference]],
  ];
  fields.forEach(([key, value]) => details.append(element("dt", "", key), element("dd", "", value)));
  box.append(details);
  request.missing_information.forEach((message) => box.append(element("p", "", message)));
  box.hidden = false;
}

function renderCard(product, assessment, decision, session) {
  const selected = decision.selected_candidate_id === product.id;
  const fallback = decision.action === "INVESTIGATE" && decision.best_supported_candidate_id === product.id;
  const card = element("article", `candidate-card${selected ? " selected" : ""}`);
  const art = element("div", `product-art ${product.color}`);
  art.setAttribute("aria-hidden", "true");
  const keyboard = element("div", "keyboard");
  for (let i = 0; i < 37; i++) keyboard.append(element("span"));
  art.append(keyboard, element("span", "art-label", "DEMO ILLUSTRATION"));
  const content = element("div", "card-content");
  const top = element("div", "product-top");
  top.append(element("h3", "product-name", product.name), element("span", "price", money(product.price)));
  content.append(top, element("p", "variant", product.variant));
  const labels = { eligible: "Requirements supported", unresolved: "Evidence needs a closer look", ineligible: "Doesn’t meet requirements" };
  content.append(element("span", `badge ${assessment.feasibility}`, selected ? "Recommended" : fallback ? "Supported fallback" : labels[assessment.feasibility]));
  const scoreRow = element("div", "score-row");
  const score = element("span", "score-value", String(assessment.utility));
  score.append(element("small", "", " / 100"));
  scoreRow.append(element("span", "score-label", "SUITABILITY"), score);
  const meter = element("meter");
  meter.min = 0; meter.max = 100; meter.value = assessment.utility;
  meter.setAttribute("aria-label", `${product.name} heuristic suitability`);
  const weight = { typing_quality: 80, balanced: 60, value: 30 }[session.request.preference];
  content.append(scoreRow, meter, element("p", "formula", `${weight}% × typing (${assessment.quality_score}) + ${100 - weight}% × budget headroom (${assessment.value_score}).`));
  const claims = element("ul", "claim-list");
  assessment.claims.forEach((claim) => {
    const row = element("li", `claim-${claim.state}`);
    const labels = { supported: "Supported ✓", contradicted: "Contradicted ×", conflicting: "Conflicting !", unknown: "Unknown ?" };
    row.append(element("span", "", claimName[claim.claim]), element("span", "", labels[claim.state]));
    claims.append(row);
  });
  content.append(claims);
  assessment.reasons.forEach((reason) => content.append(element("p", "reason", reason)));
  const records = session.evidence.filter((record) => record.candidate_id === product.id);
  const details = element("details", "evidence-details");
  details.append(element("summary", "", `Inspect ${records.length} fixture evidence records`));
  records.forEach((record) => {
    const source = element("div", "source-record");
    source.append(sourceLink(record), element("p", "", record.excerpt));
    source.append(element("p", "source-meta", `${record.publisher} · group: ${record.source_group} · loaded ${new Date(record.retrieved_at).toLocaleString()}`));
    if (record.correction_reason) source.append(element("p", "", record.correction_reason));
    details.append(source);
  });
  content.append(details);
  card.append(art, content);
  return card;
}

function renderDecision(session, decision) {
  const panel = $("decision-panel");
  panel.className = `decision-panel ${decision.action.toLowerCase()}`;
  panel.replaceChildren();
  const label = element("div", "decision-label");
  label.append(element("span", "", `ANCILLA’S DECISION / ${decision.action}`), element("span", "", "FIXTURE EVIDENCE"));
  const product = (id) => session.candidates.find((candidate) => candidate.id === id)?.name;
  const titles = {
    INVESTIGATE: "One question could change the choice.",
    RECOMMEND: `${product(decision.selected_candidate_id)} is the supported choice.`,
    ASK: "A little more detail, first.",
    ABSTAIN: "There isn’t a supported fit yet.",
  };
  panel.append(label, element("h3", "", titles[decision.action]), element("p", "", decision.rationale));
  if (decision.action === "INVESTIGATE") {
    if (decision.best_supported_candidate_id) panel.append(element("p", "fallback-note", `Before investigation, ${product(decision.best_supported_candidate_id)} is the best supported option.`));
    const button = element("button", "primary-button", "Investigate compatibility ↗");
    button.type = "button"; button.id = "investigate-button";
    button.addEventListener("click", runInvestigation);
    panel.append(button);
  }
  if (decision.action === "ASK" || decision.action === "ABSTAIN") {
    const button = element("button", "primary-button", "Revise the brief ↗");
    button.type = "button";
    button.addEventListener("click", () => { $("request-text").focus(); });
    panel.append(button);
  }
}

function renderTimeline(session) {
  $("timeline").replaceChildren();
  session.events.forEach((event) => {
    const row = element("li", event.kind);
    row.append(element("h4", "", event.title), element("p", "", event.explanation));
    if (event.before_state) row.append(element("p", "transition", `${event.before_state} → ${event.after_state} · ${event.actual_cost} fixture lookup`));
    event.evidence_ids.forEach((id) => {
      const record = session.evidence.find((evidence) => evidence.id === id);
      if (record) row.append(sourceLink(record));
    });
    $("timeline").append(row);
  });
  $("research-count").textContent = `${session.steps_used} / ${session.max_investigation_steps} LOOKUPS USED`;
  const summary = $("change-summary");
  summary.replaceChildren();
  summary.className = "change-summary";
  summary.hidden = session.steps_used === 0;
  if (session.steps_used) {
    const first = session.decisions[0];
    const last = session.decisions.at(-1);
    for (const [label, id] of [["BEFORE · SUPPORTED OPTION", first.best_supported_candidate_id], ["AFTER · SUPPORTED OPTION", last.best_supported_candidate_id]]) {
      const block = element("div");
      block.append(element("small", "", label), element("span", "", session.candidates.find((p) => p.id === id)?.name || "None"));
      summary.append(block);
    }
  }
}

function render(session) {
  currentSession = session;
  rememberSession(session.id);
  $("empty-state").hidden = true;
  $("results").hidden = false;
  $("candidate-count").textContent = `${session.candidates.length} DEMO PRODUCTS`;
  const decision = session.decisions.at(-1);
  renderRequirements(session.request);
  $("candidate-grid").replaceChildren();
  session.candidates.forEach((candidate) => {
    const assessment = decision.assessments.find((item) => item.candidate_id === candidate.id);
    $("candidate-grid").append(renderCard(candidate, assessment, decision, session));
  });
  renderDecision(session, decision);
  renderTimeline(session);
}

async function runInvestigation() {
  setBusy(true, "Checking evidence…");
  $("error-message").hidden = true;
  try { render(await api(`/api/sessions/${currentSession.id}/run`, {})); }
  catch (error) { showError(error); }
  finally { setBusy(false); }
}

$("request-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("error-message").hidden = true;
  setBusy(true);
  try {
    render(await api("/api/sessions", {
      text: $("request-text").value,
      max_investigation_steps: Number($("research-budget").value),
    }));
  } catch (error) { showError(error); }
  finally { setBusy(false); }
});

document.querySelectorAll("[data-example]").forEach((button) => {
  button.addEventListener("click", () => {
    $("request-text").value = examples[button.dataset.example];
    $("research-budget").value = "3";
    $("request-form").requestSubmit();
  });
});

async function restore() {
  let id;
  try { id = localStorage.getItem("ancilla-session"); } catch { return; }
  if (!id) return;
  setBusy(true, "Restoring research…");
  try {
    const session = await api(`/api/sessions/${encodeURIComponent(id)}`);
    $("request-text").value = session.request.text;
    $("research-budget").value = String(session.max_investigation_steps);
    render(session);
  } catch (error) {
    if (error.status !== 404) showError(error);
    else { try { localStorage.removeItem("ancilla-session"); } catch { /* Storage is optional. */ } }
  } finally { setBusy(false); }
}
restore();
