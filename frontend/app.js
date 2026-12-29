"use strict";

const $ = (id) => document.getElementById(id);
const apiBase = (window.BRIEFREADY_API_BASE || "https://briefready-jrqq.onrender.com").replace(/\/$/, "");
const workspaceStore = (() => {
  try {
    // Remove the earlier automatic-save preview key: saving is opt-in in this version.
    window.localStorage.removeItem("briefready.workspace.v1");
    return globalThis.BriefReadyStore?.create(window.localStorage, "briefready.workspace.optin.v1") || null;
  } catch (_) { return null; }
})();
const state = { response: null, reviewed: {}, evidence: {}, reviewedAt: {}, tab: "all", busy: false, localSaveEnabled: false,
  editing: null, sample: false, savedDraft: null, lastRequest: null };
const groups = ["confirmed", "unclear", "missing"];
const groupNames = { confirmed: "Confirmed", unclear: "Unclear", missing: "Missing" };
let toastTimer;
let persistTimer;
function persistWorkspace() {
  if (!state.localSaveEnabled) {
    $("workspace-save-status").textContent = "Not saved";
    $("workspace-save-status").title = "BriefReady does not store client text unless you choose Save on this device.";
    return false;
  }
  const snapshot = {
    localSaveEnabled: true,
    clientText: $("client-text").value, projectType: $("project-type").value,
    replyText: $("reply-text").value, response: state.response,
    reviewed: state.reviewed, evidence: state.evidence, reviewedAt: state.reviewedAt,
    tab: state.tab, sample: state.sample, savedDraft: state.savedDraft, lastRequest: state.lastRequest,
  };
  const saved = !!workspaceStore?.save(snapshot);
  $("workspace-save-status").textContent = saved ? "Saved locally" : "Storage unavailable";
  $("workspace-save-status").title = saved
    ? "Your current brief is stored in this browser on this device."
    : "Browser storage is unavailable. Keep this tab open to avoid losing your work.";
  return saved;
}
function schedulePersist() {
  clearTimeout(persistTimer);
  persistTimer = setTimeout(persistWorkspace, 250);
}
function restoreWorkspace() {
  const saved = workspaceStore?.load();
  if (!saved || typeof saved !== "object" || saved.localSaveEnabled !== true) return false;
  state.localSaveEnabled = true;
  $("local-save-toggle").textContent = "Stop saving";
  $("local-save-toggle").setAttribute("aria-pressed", "true");
  $("client-text").value = typeof saved.clientText === "string" ? saved.clientText : "";
  $("project-type").value = ["web", "mobile", "branding", "software", "business", "other"].includes(saved.projectType) ? saved.projectType : "web";
  $("reply-text").value = typeof saved.replyText === "string" ? saved.replyText : "";
  try { state.response = saved.response ? validateAnalysisResponse(saved.response) : null; }
  catch (_) { state.response = null; }
  state.reviewed = saved.reviewed && typeof saved.reviewed === "object" ? saved.reviewed : {};
  state.evidence = saved.evidence && typeof saved.evidence === "object" ? saved.evidence : {};
  state.reviewedAt = saved.reviewedAt && typeof saved.reviewedAt === "object" ? saved.reviewedAt : {};
  state.tab = ["all", ...groups].includes(saved.tab) ? saved.tab : "all";
  state.sample = saved.sample === true;
  const draft = saved.savedDraft && typeof saved.savedDraft === "object" ? saved.savedDraft : null;
  state.savedDraft = null;
  if (draft && typeof draft.client === "string" &&
      ["web", "mobile", "branding", "software", "business", "other"].includes(draft.project) && typeof draft.reply === "string") {
    try {
      state.savedDraft = { ...draft, response: draft.response ? validateAnalysisResponse(draft.response) : null };
    } catch (_) { state.savedDraft = null; }
  }
  state.lastRequest = saved.lastRequest && typeof saved.lastRequest === "object" ? saved.lastRequest : null;
  $("sample-notice").hidden = !(state.sample || state.savedDraft);
  $("sample-label").textContent = state.sample
    ? "Cached sample · Example data for demonstration."
    : "A previous draft is saved in this browser.";
  $("restore-draft").hidden = !state.savedDraft;
  $("api-notice").hidden = !state.lastRequest;
  if (state.lastRequest) {
    $("api-error").textContent = "A previous analysis did not finish before this page was closed. Retry to complete it.";
  }
  if (state.response) render();
  updateControls();
  $("workspace-save-status").textContent = "Restored";
  return true;
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const iconPaths = {
  confirmed: "M5 12l4 4L19 6",
  unclear: "M12 8v5m0 4h.01M12 3l9 16H3z",
  missing: "M6 12h12",
  edit: "M4 20l4.5-1 11-11-3.5-3.5-11 11L4 20zm10.5-14l3.5 3.5",
  quote: "M5 7h6v6H7l-2 4V7zm9 0h6v6h-4l-2 4V7z",
};

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("ui-icon");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", iconPaths[name]);
  svg.append(path);
  return svg;
}

function toast(message) {
  $("toast").textContent = message;
  $("toast").classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("toast").classList.remove("visible"), 3200);
}

async function request(path, body) {
  if (location.protocol === "file:" && !apiBase) {
    throw new Error("Open the application from its API server to analyse requests.");
  }
  // Analysis is read-only, so one automatic retry is safe after a cold start
  // or transient gateway/network failure. Mutating requests remain single-shot.
  const attempts = body === undefined || path === "/analyse" ? 2 : 1;
  for (let attempt = 0; attempt < attempts; attempt++) {
    if (attempt > 0) await new Promise((resolve) => setTimeout(resolve, 1200));
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), body === undefined ? 4000 : 45000);
    try {
      const options = body === undefined ? { signal: controller.signal } : {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body), signal: controller.signal,
      };
      const response = await fetch(apiBase + path, options);
      if (!response.ok) {
        if (attempt + 1 < attempts && [502, 503, 504].includes(response.status)) continue;
        let detail = response.status === 422 ? "Check the request fields and try again." :
          "The analysis service could not complete the request. Please try again.";
        try {
          const data = await response.json();
          if (typeof data.detail === "string") detail = data.detail;
        } catch (_) { /* The service did not return JSON. */ }
        const error = new Error(detail);
        error.httpStatus = response.status;
        throw error;
      }
      try { return await response.json(); }
      catch (_) { throw new Error("The service returned an unreadable response."); }
    } catch (error) {
      if (error.httpStatus) throw error;
      if (attempt + 1 < attempts) continue;
      if (error.name === "AbortError") throw new Error("The service took too long to respond. Please retry.");
      if (error instanceof TypeError) throw new Error("Could not reach the analysis service. Check the connection and retry.");
      throw error;
    } finally { clearTimeout(timer); }
  }
}

function showApiMode(mode, aiConfigured = false) {
  document.body.dataset.connection = "connected";

  const aiEnabled = mode !== "local" && aiConfigured;
  const label = aiEnabled
    ? `API ? ${mode.toUpperCase()} AI`
    : mode === "local"
      ? "API ? Local rules"
      : `API ? ${mode.toUpperCase()} not configured`;

  $("mode-note").replaceChildren(
    element("span", "status-dot"),
    document.createTextNode(label)
  );

  $("mode-note").title = aiEnabled
    ? `AI extraction is active using ${mode}.`
    : mode === "local"
      ? "Local rules are active. Configure an AI provider for broader request coverage."
      : `The API is reachable, but ${mode} is not configured.`;

  $("connection-retry").hidden = true;
  $("local-server-link").hidden = true;
}

function showDisconnected() {
  document.body.dataset.connection = "offline";
  $("mode-note").replaceChildren(element("span", "status-dot"), document.createTextNode("API offline"));
  $("mode-note").title = "Analysis requires the API. A cached example is available.";
  $("connection-retry").hidden = false;
  const localPage = location.protocol === "file:" || ["localhost", "127.0.0.1", "::1"].includes(location.hostname);
  $("local-server-link").hidden = !localPage || location.origin === "http://127.0.0.1:8000";
}

async function probeApi() {
  try {
    const health = await request("/health");
    const activeEngine = health.active_engine || health.extraction_mode;
    if (health.status !== "ok" || !(activeEngine === "local" || (typeof activeEngine === "string" && activeEngine.length > 0))) throw new Error("Unexpected API status.");
    showApiMode(activeEngine, health.ai_configured === true);
    return true;
  } catch (_) { showDisconnected(); return false; }
}

function isStale() {
  return !!state.response && ($("client-text").value !== state.response.client_text ||
    $("project-type").value !== state.response.project_type);
}

function validateAnalysisResponse(result) {
  const analysis = result?.analysis;
  if (!result || typeof result.client_text !== "string" || !["web", "mobile", "branding", "software", "business", "other"].includes(result.project_type) ||
      !(typeof result.engine === "string" && result.engine.length > 0) || !Array.isArray(result.prior_replies) ||
      typeof result.reply_text !== "string" || !analysis || !analysis.readiness ||
      !["confirmed", "unclear", "missing", "total", "percentage"].every((key) => Number.isFinite(analysis.readiness[key])) ||
      !groups.every((group) => Array.isArray(analysis[group]) && analysis[group].every((field) =>
        typeof field.field === "string" && typeof field.value === "string" && Array.isArray(field.evidence))) ||
      !Array.isArray(analysis.questions) || !Array.isArray(analysis.changed_fields) || !Array.isArray(analysis.history)) {
    throw new Error("The service returned an incomplete brief. Please retry.");
  }
  return result;
}

function updateControls() {
  const stale = isStale();
  const analysis = state.response?.analysis;
  $("char-count").textContent = `${$("client-text").value.length.toLocaleString()} / 12,000`;
  $("stale-notice").hidden = !stale;
  $("analyse-button").disabled = state.busy;
  $("load-example").disabled = state.busy;
  $("copy-brief").disabled = state.busy || !analysis || stale;
  $("export-pdf").disabled = state.busy || !analysis || stale;
  $("copy-questions").disabled = state.busy || !analysis?.questions.length || stale;
  $("reply-button").disabled = state.busy || !analysis || stale || !$("reply-text").value.trim();
  document.querySelectorAll(".edit-button").forEach((button) => { button.disabled = state.busy || stale; });
}

function setBusy(busy) {
  state.busy = busy;
  $("analyse-label").textContent = busy ? "Analysing…" : "Analyse request";
  $("request-form").setAttribute("aria-busy", String(busy));
  $("reply-button").firstChild.textContent = busy ? "Working…" : "Re-analyse with reply ";
  $("retry-analysis").disabled = busy;
  updateControls();
}

function focusEvidence(evidence) {
  if (evidence.source === "client") {
    const source = $("client-text");
    const index = source.value.indexOf(evidence.quote);
    source.focus();
    if (index >= 0) source.setSelectionRange(index, index + evidence.quote.length);
    source.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else {
    $("reply-history").open = true;
    const entry = $("history-content").children[evidence.reply_index ?? 0];
    (entry || $("reply-history")).scrollIntoView({ behavior: "smooth", block: "center" });
    toast("The cited wording is in the reply history.");
  }
}

function fieldCard(item, group) {
  const card = element("article", `field-card ${group}-card`);
  if (state.response.analysis.changed_fields.includes(item.field)) card.classList.add("changed");
  const top = element("div", "field-top");
  const content = element("div");
  const name = element("div", "field-name", item.label);
  if (item.required === false) name.append(element("span", "optional-label", " · Optional"));
  if (item.reviewed) name.append(element("span", "new-label", "· Reviewed"));
  else if (state.response.analysis.changed_fields.includes(item.field)) name.append(element("span", "new-label", "· Updated"));
  content.append(name);
  if (item.value) content.append(element("div", "field-value", item.value));
  if (item.reason) content.append(element("div", "field-reason", item.reason));
  content.append(element("div", "verification-label", `Evidence check · ${item.verification}`));
  top.append(content);
  const edit = element("button", "edit-button");
  edit.append(icon("edit"), document.createTextNode("Edit"));
  edit.type = "button";
  edit.setAttribute("aria-label", `Edit ${item.label}`);
  edit.addEventListener("click", () => openEditor(item));
  top.append(edit);
  card.append(top);
  const seen = new Set();
  item.evidence.forEach((evidence) => {
    const key = `${evidence.source}:${evidence.reply_index}:${evidence.statement || evidence.quote}`;
    if (seen.has(key)) return;
    seen.add(key);
    const quote = element("button", "quote");
    const origin = evidence.source === "client" ? "Original" : `Reply ${(evidence.reply_index ?? 0) + 1}`;
    quote.append(icon("quote"), element("span", "", `${origin}${evidence.active === false ? " · Earlier" : ""} · ${evidence.statement || evidence.quote}`));
    quote.type = "button";
    quote.title = `Show ${evidence.source} source`;
    quote.addEventListener("click", () => focusEvidence(evidence));
    card.append(quote);
  });
  return card;
}

function renderChecklist(container, requirements) {
  if (!requirements.length) return;

  const section = element("section", "checklist-section");
  const heading = element("div", "checklist-heading", "Detected requirements checklist");
  section.append(heading);

  const note = element(
    "p",
    "checklist-note",
    "Items detected in the client message and replies. Review each status against the original wording."
  );
  section.append(note);

  requirements.forEach((item) => {
    const status = ["confirmed", "unclear", "excluded", "deferred", "missing"].includes(item.status)
      ? item.status
      : "unclear";

    const card = element("article", `field-card requirement-card requirement-${status}`);
    const top = element("div", "field-top");
    top.append(element("div", "field-name", item.name || "Requirement"));
    top.append(element("span", `requirement-status status-${status}`, status));
    card.append(top);

    (item.history || []).forEach((entry) => {
      const origin = entry.source === "client"
        ? "Original client message"
        : `Reply ${(entry.reply_index ?? 0) + 1}`;
      const quote = element("p", "requirement-quote", `"${entry.quote || ""}"`);
      const source = element("div", "verification-label", `${origin} - ${entry.status || "detected"}`);
      card.append(quote, source);
    });

    section.append(card);
  });

  container.append(section);
}

function renderReview() {
  const container = $("review-content");
  container.replaceChildren();
  $("review-source").hidden = !state.response;
  if (!state.response) {
    container.append(element("div", "empty-state", "Analyse a request to see its brief."));
    return;
  }
  $("source-preview").textContent = state.response.client_text;
  $("source-full").textContent = state.response.client_text;
  const analysis = state.response.analysis;
  const { confirmed, total, unclear, missing, percentage } = analysis.readiness;
  const meter = element("div", "readiness");
  const top = element("div", "readiness-top");
  const text = element("div");
  text.append(element("div", "readiness-caption", "Requirement completeness"),
    element("div", "readiness-count", `${confirmed} of ${total} required fields confirmed · ${percentage}%`));
  top.append(text, element("span", "readiness-status", confirmed === total ? "Ready for review" : "Needs clarification"));
  const segments = element("div", "progress-segments");
  segments.setAttribute("role", "progressbar");
  segments.setAttribute("aria-label", "Brief readiness");
  segments.setAttribute("aria-valuemin", "0");
  segments.setAttribute("aria-valuemax", String(total));
  segments.setAttribute("aria-valuenow", String(confirmed));
  for (let i = 0; i < total; i++) segments.append(element("i", i < confirmed ? "filled" : ""));
  meter.append(top, segments, element("div", "readiness-breakdown",
    `${confirmed} confirmed · ${unclear} unclear · ${missing} missing`));
  container.append(meter);

  const tabs = element("div", "tabs");
  tabs.setAttribute("aria-label", "Filter requirement states");
  ["all", ...groups].forEach((group) => {
    const tab = element("button", `tab${state.tab === group ? " active" : ""}`, group === "all" ? "All fields" : groupNames[group]);
    tab.type = "button";
    tab.setAttribute("aria-pressed", String(state.tab === group));
    tab.append(element("span", "tab-count", String(group === "all" ? groups.reduce((n, key) => n + analysis[key].length, 0) : analysis[group].length)));
    tab.addEventListener("click", () => { state.tab = group; renderReview(); persistWorkspace(); });
    tabs.append(tab);
  });
  container.append(tabs);
  (state.tab === "all" ? groups : [state.tab]).forEach((group) => {
    if (!analysis[group].length) return;
    const section = element("section", "state-group");
    const heading = element("div", `group-heading ${group}`);
    const stateIcon = element("span", "state-icon");
    stateIcon.append(icon(group));
    heading.append(stateIcon, document.createTextNode(`${groupNames[group]} requirements`),
      element("span", "group-count", String(analysis[group].length)));
    section.append(heading);
    analysis[group].forEach((item) => section.append(fieldCard(item, group)));
    container.append(section);
  });
  if (state.tab !== "all" && !analysis[state.tab].length) container.append(element("div", "empty-state", "No fields in this state."));
  if (state.tab === "all") {
    renderChecklist(container, analysis.requirements || []);
  }
  updateControls();
}

function renderQuestions() {
  const list = $("questions");
  list.replaceChildren();
  const questions = state.response?.analysis.questions || [];
  if (!state.response) list.append(element("p", "muted", "Questions appear after analysis."));
  else if (!questions.length) list.append(element("p", "muted", "No outstanding questions. Review the brief before sharing."));
  if (questions.length) {
    list.append(element("p", "question-guidance",
      "Resolve-first questions affect scope, budget, or timeline. Helpful details can follow."));
  }
  questions.forEach((question, index) => {
    const row = element("div", "question");
    const priority = Number.isFinite(question.priority) ? question.priority : 2;
    const priorityLabel = priority <= 1 ? "Resolve first" : priority === 2 ? "Next" : "Helpful detail";
    row.append(element("span", "question-number", String(index + 1).padStart(2, "0")),
      element("span", "question-text", question.text),
      element("span", `question-priority priority-${priority <= 1 ? "high" : priority === 2 ? "medium" : "low"}`, priorityLabel));
    if (question.generated_by === "ai") row.append(element("span", "question-source", "AI"));
    list.append(row);
  });
  const replies = state.response ? [...state.response.prior_replies, state.response.reply_text].filter(Boolean) : [];
  $("reply-history").hidden = !replies.length;
  $("history-content").replaceChildren(...replies.map((reply) => element("div", "history-entry", reply)));
  const changes = state.response?.analysis.history || [];
  $("change-history").hidden = !changes.length;
  $("change-history").open = changes.length > 0;
  $("change-content").replaceChildren(...changes.map((change) => {
    const source = change.source === "reply" ? `Reply ${(change.reply_index ?? 0) + 1}` : "Review";
    const row = element("div", "change-entry");
    row.append(element("strong", "", `${source} · ${change.field.replaceAll("_", " ")}`),
      element("div", "", `${groupNames[change.previous_status]} → ${groupNames[change.status]}`),
      element("div", "muted", `${change.previous_value || "Not specified"} → ${change.value || "Not specified"}`));
    (change.evidence || []).forEach((entry) => {
      const origin = entry.source === "client"
        ? "Original client message"
        : `Reply ${(entry.reply_index ?? 0) + 1}`;
      row.append(element("div", "requirement-quote", `${origin}: ${entry.statement || entry.quote || ""}`));
    });
    return row;
  }));
  updateControls();
}

function render() { renderReview(); renderQuestions(); }

function openEditor(item) {
  if (isStale() || state.busy) return;
  state.editing = item;
  $("edit-title").textContent = `Edit ${item.label.toLowerCase()}`;
  $("edit-value").value = item.value;
  const replies = [...state.response.prior_replies, state.response.reply_text].filter(Boolean);
  const sources = [{ label: "Original client message", key: "client" },
    ...replies.map((_, index) => ({ label: `Reply ${index + 1}`, key: String(index) }))];
  $("edit-source").replaceChildren(...sources.map((source) => {
    const option = element("option", "", source.label);
    option.value = source.key;
    return option;
  }));
  const evidence = item.evidence.find((entry) => entry.active !== false && entry.supported) ||
    item.evidence.find((entry) => entry.active !== false) || item.evidence[0];
  $("edit-source").value = evidence?.source === "reply" ? String(evidence.reply_index ?? 0) : "client";
  $("edit-quote").value = evidence?.quote || "";
  $("edit-error").hidden = true;
  $("edit-dialog").showModal();
  $("edit-value").focus();
}

function updateReadiness(analysis) {
  const counts = Object.fromEntries(groups.map((group) => [group, analysis[group].filter((item) => item.required !== false).length]));
  const total = counts.confirmed + counts.unclear + counts.missing;
  analysis.readiness = { ...counts, total, percentage: total ? Math.round(1000 * counts.confirmed / total) / 10 : 0 };
}

async function saveEdit(event) {
  event.preventDefault();
  const value = $("edit-value").value.trim();
  if (!value || !state.editing || !state.response) return;
  const item = state.editing;
  const source = $("edit-source").value;
  const quote = $("edit-quote").value.trim();
  const evidence = { source: source === "client" ? "client" : "reply", quote,
    reply_index: source === "client" ? null : Number(source) };
  const requestBody = {
    client_text: state.response.client_text, project_type: state.response.project_type,
    prior_replies: state.response.prior_replies, reply_text: state.response.reply_text,
    reviewed_fields: { [item.field]: value }, reviewed_evidence: quote ? { [item.field]: evidence } : {},
  };
  $("edit-form").setAttribute("aria-busy", "true");
  $("edit-form").querySelector('[type="submit"]').disabled = true;
  $("edit-error").hidden = true;
  let result;
  try {
    result = await request("/review", { request: requestBody, field: item.field });
    if (!groups.includes(result?.status) || result.field?.field !== item.field || !Array.isArray(result.field.evidence)) {
      throw new Error("The service returned an incomplete review. Please retry.");
    }
  }
  catch (error) {
    $("edit-error").textContent = error.message;
    $("edit-error").hidden = false;
    return;
  } finally {
    $("edit-form").setAttribute("aria-busy", "false");
    $("edit-form").querySelector('[type="submit"]').disabled = false;
  }
  const analysis = state.response.analysis;
  let previousStatus = "missing";
  groups.forEach((group) => {
    const index = analysis[group].findIndex((field) => field.field === item.field);
    if (index >= 0) { analysis[group].splice(index, 1); previousStatus = group; }
  });
  state.reviewed[item.field] = value;
  state.evidence[item.field] = evidence;
  state.reviewedAt[item.field] = state.response.prior_replies.length + (state.response.reply_text ? 1 : 0);
  analysis[result.status].push(result.field);
  analysis.questions = analysis.questions.filter((question) => question.field !== item.field);
  if (result.field.question) analysis.questions.push({ field: item.field, text: result.field.question, priority: result.field.priority });
  analysis.questions.sort((a, b) => a.priority - b.priority);
  updateReadiness(analysis);
  analysis.changed_fields = [...new Set([...analysis.changed_fields, item.field])];
  analysis.history.push({ field: item.field, source: "review", previous_status: previousStatus,
    status: result.status, previous_value: item.value, value });
  $("edit-dialog").close();
  render();
  persistWorkspace();
  toast(result.status === "confirmed" ? "Reviewed value confirmed." : "Draft saved as unclear.");
}

async function analyse(body, isReply = false) {
  state.lastRequest = { body, isReply };
  persistWorkspace();
  $("api-notice").hidden = true;
  setBusy(true);
  try {
    const result = validateAnalysisResponse(await request("/analyse", body));
    if (!isReply) {
      state.reviewed = {};
      state.evidence = {};
      state.reviewedAt = {};
      state.tab = "all";
    }
    state.response = result;
    // Reflect backend's inferred template so the selector, brief, and next reply stay in sync.
    $("project-type").value = result.project_type;
    state.sample = false;
    state.lastRequest = null;
    $("sample-notice").hidden = !state.savedDraft;
    if (state.savedDraft) {
      $("sample-label").textContent = "A previous draft is saved in this tab.";
      $("restore-draft").hidden = false;
    }
    if (isReply) $("reply-text").value = "";
    showApiMode(result.engine);
    render();
    persistWorkspace();
    toast(isReply ? "Brief updated from the client reply." : "Request analysed.");
  } catch (error) {
    $("api-error").textContent = error.message || "Could not reach the API. Please retry.";
    $("api-notice").hidden = false;
    if (error instanceof TypeError || /reach the analysis service|too long/.test(error.message)) showDisconnected();
    $("api-notice").scrollIntoView({ behavior: "smooth", block: "nearest" });
    persistWorkspace();
  } finally { setBusy(false); }
}

function loadExample() {
  if (!state.savedDraft && ($("client-text").value || state.response) &&
      (!state.sample || isStale() || $("reply-text").value)) {
    state.savedDraft = { response: state.response, reviewed: state.reviewed, evidence: state.evidence,
      reviewedAt: state.reviewedAt, sample: state.sample, client: $("client-text").value, project: $("project-type").value,
      reply: $("reply-text").value };
  }
  const example = structuredClone(globalThis.BriefReadySample);
  $("client-text").value = example.client_text;
  $("project-type").value = example.project_type;
  $("reply-text").value = "";
  state.response = example;
  state.reviewed = {};
  state.evidence = {};
  state.reviewedAt = {};
  state.sample = true;
  state.tab = "all";
  $("sample-label").textContent = "Cached sample · Example data for demonstration.";
  $("sample-notice").hidden = false;
  $("restore-draft").hidden = !state.savedDraft;
  $("api-notice").hidden = true;
  render();
  persistWorkspace();
}

function restoreDraft() {
  if (!state.savedDraft) return;
  const draft = state.savedDraft;
  state.response = draft.response;
  state.reviewed = draft.reviewed;
  state.evidence = draft.evidence;
  state.reviewedAt = draft.reviewedAt;
  state.savedDraft = null;
  state.sample = draft.sample;
  $("client-text").value = draft.client;
  $("project-type").value = draft.project;
  $("reply-text").value = draft.reply;
  $("sample-notice").hidden = !state.sample;
  if (state.sample) {
    $("sample-label").textContent = "Cached sample · Example data for demonstration.";
    $("restore-draft").hidden = true;
  }
  $("api-notice").hidden = !state.lastRequest;
  render();
  persistWorkspace();
}

async function copyText(text, success) {
  try {
    if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(text);
    else {
      const area = element("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.append(area);
      area.select();
      const copied = document.execCommand("copy");
      area.remove();
      if (!copied) throw new Error("Copy unavailable");
    }
    toast(success);
  } catch (_) { toast("Copy was unavailable in this browser."); }
}

$("request-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (state.busy) return;
  const clientText = $("client-text").value;
  if (!clientText.trim()) {
    $("api-error").textContent = "Please enter a client request before analysing.";
    $("api-notice").hidden = false;
    $("api-notice").scrollIntoView({ behavior: "smooth", block: "nearest" });
    $("client-text").setAttribute("aria-invalid", "true");
    $("client-text").focus();
    return;
  }
  $("client-text").removeAttribute("aria-invalid");
  analyse({ client_text: clientText, project_type: $("project-type").value });
});
function looksLikeGeneratedQuestions(text) {
  return /^\s*Hi!\s+To finalise the project brief, could you clarify the following\?/i.test(text);
}

$("reply-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state.response || state.busy || isStale() || !$("reply-text").value.trim()) return;
  if (looksLikeGeneratedQuestions($("reply-text").value)) {
    toast("That looks like BriefReady’s generated question email. Paste the client’s actual reply here instead.");
    $("reply-text").focus();
    return;
  }
  const previous = [...state.response.prior_replies, state.response.reply_text].filter(Boolean);
  if (previous.length > 20) { toast("This brief has reached the reply history limit."); return; }
  analyse({ client_text: state.response.client_text, project_type: state.response.project_type,
    prior_replies: previous, reply_text: $("reply-text").value, reviewed_fields: state.reviewed,
    reviewed_evidence: state.evidence, reviewed_at: state.reviewedAt }, true);
});

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function exportBriefPdf() {
  if (!state.response || isStale() || state.busy) return;
  const popup = window.open("", "_blank");
  if (!popup) {
    toast("Allow pop-ups to export the brief as a PDF.");
    return;
  }
  const result = state.response;
  const analysis = result.analysis;
  const replies = [...(result.prior_replies || []), result.reply_text].filter(Boolean);
  const fieldSections = groups.map((group) => {
    const fields = analysis[group].map((item) => `
      <article class="field">
        <div class="field-heading"><strong>${escapeHtml(item.label)}</strong><span class="status ${group}">${groupNames[group]}</span></div>
        <p>${escapeHtml(item.value || "Not specified")}</p>
        ${item.reason ? `<p class="reason">${escapeHtml(item.reason)}</p>` : ""}
        ${item.evidence.filter((entry) => { const quote = entry.statement || entry.quote || ""; return item.field === "core_features" || !item.value || quote.toLocaleLowerCase().includes(item.value.toLocaleLowerCase()); }).filter((entry, index, all) => all.findIndex((candidate) => candidate.source === entry.source && candidate.reply_index === entry.reply_index && (candidate.statement || candidate.quote) === (entry.statement || entry.quote)) === index).map((entry) => `<blockquote><span>${entry.source === "client" ? "Original message" : `Reply ${(entry.reply_index ?? 0) + 1}`}${entry.active === false ? " · Earlier evidence" : ""}</span><br>“${escapeHtml(entry.statement || entry.quote)}”</blockquote>`).join("")}
      </article>`).join("");
    return fields ? `<section><h2>${groupNames[group]} requirements</h2>${fields}</section>` : "";
  }).join("");
  const checklist = (analysis.requirements || []).length
    ? `<section><h2>Detected requirements checklist</h2>${analysis.requirements.map((item) => {
        const status = ["confirmed", "unclear", "excluded", "deferred", "missing"].includes(item.status) ? item.status : "unclear";
        const historyHtml = (item.history || []).map((entry) => `<blockquote><span>${entry.source === "client" ? "Original message" : `Reply ${(entry.reply_index ?? 0) + 1}`}</span><br>“${escapeHtml(entry.quote || "")}”</blockquote>`).join("");
        return `<article class="field"><div class="field-heading"><strong>${escapeHtml(item.name || "Requirement")}</strong><span class="status ${status}">${status}</span></div>${historyHtml}</article>`;
      }).join("")}</section>`
    : "";
  const questions = analysis.questions.length
    ? `<section><h2>Questions to clarify</h2><ol>${analysis.questions.map((q) => `<li>${escapeHtml(q.text)}</li>`).join("")}</ol></section>`
    : "";
  const history = analysis.history.length
    ? `<section><h2>Change history</h2><ul>${analysis.history.map((change) => `<li><strong>${escapeHtml(change.field.replaceAll("_", " "))}</strong>: ${escapeHtml(change.previous_value || "Not specified")} → ${escapeHtml(change.value || "Not specified")} (${escapeHtml(change.source)})</li>`).join("")}</ul></section>`
    : "";
  const replySection = replies.length
    ? `<section><h2>Client reply history</h2>${replies.map((reply, index) => `<p><strong>Reply ${index + 1}</strong><br>${escapeHtml(reply).replace(/\n/g, "<br>")}</p>`).join("")}</section>`
    : "";
  popup.document.open();
  popup.document.write(`<!doctype html><html lang="en"><head><meta charset="utf-8"><title>BriefReady Project Brief</title>
    <style>
      *{box-sizing:border-box}body{font:14px/1.55 Arial,sans-serif;color:#1d2935;max-width:850px;margin:38px auto;padding:0 28px}
      header{border-bottom:2px solid #24445e;padding-bottom:18px;margin-bottom:24px}h1{font-size:27px;margin:0 0 5px;color:#17324d}
      h2{font-size:17px;color:#17324d;border-bottom:1px solid #dce3e8;padding-bottom:7px;margin:25px 0 12px}
      .muted,.reason,.meta{color:#657482}.meta{font-size:12px}.readiness{font-weight:bold;margin:16px 0}
      .field{border:1px solid #e0e6eb;border-radius:8px;padding:12px 14px;margin:9px 0;break-inside:avoid}
      .field-heading{display:flex;justify-content:space-between;gap:12px}.status{font-size:11px;padding:3px 8px;border-radius:20px;background:#edf1f4}
      .status.confirmed{background:#e7f4ec}.status.unclear{background:#fff4dc}.status.missing{background:#fcebea}
      blockquote{margin:9px 0 0;padding:8px 11px;border-left:3px solid #9aabb8;background:#f6f8f9;font-size:12px}
      blockquote span{font-weight:bold;color:#526273}p{white-space:normal}li{margin:6px 0}
      .source{white-space:pre-wrap;background:#f6f8f9;padding:12px;border-radius:8px}
      footer{margin-top:32px;padding-top:12px;border-top:1px solid #dce3e8;color:#657482;font-size:11px}
      @media print{body{margin:0 auto;padding:0 10mm;font-size:12px;line-height:1.38}h2{margin:15px 0 8px;font-size:15px}.field{padding:9px 11px;margin:6px 0}blockquote{margin:6px 0 0;padding:6px 9px;font-size:11px}footer{margin-top:16px;padding-top:8px;break-inside:avoid}section{break-inside:auto}a{color:inherit}}
    </style></head><body>
    <header><h1>BriefReady</h1><div class="meta">Project brief · ${escapeHtml(result.project_type.toUpperCase())} · Generated ${new Date().toLocaleDateString()}</div>
    <div class="readiness">Requirement completeness · ${analysis.readiness.confirmed} of ${analysis.readiness.total} required fields confirmed (${analysis.readiness.percentage}%)</div><div class="meta">This indicator measures confirmed required fields only; it is not client approval or a guarantee that the project is ready to deliver.</div></header>
    <section><h2>Original client request</h2><div class="source">${escapeHtml(result.client_text)}</div></section>
    <section><h2>Scope summary</h2><p><strong>Confirmed:</strong> ${analysis.confirmed.map((item) => escapeHtml(item.label)).join(", ") || "None yet"}</p><p><strong>Needs clarification:</strong> ${analysis.unclear.map((item) => escapeHtml(item.label)).join(", ") || "None"}</p><p><strong>Not provided:</strong> ${analysis.missing.map((item) => escapeHtml(item.label)).join(", ") || "None"}</p></section>
    ${fieldSections}${checklist}${questions}${replySection}${history}
    <footer>Generated by BriefReady. Confirm all requirements with the client before committing to scope, budget, or delivery dates.</footer>
    <script>window.addEventListener("load",()=>setTimeout(()=>window.print(),250));<\/script>
    </body></html>`);
  popup.document.close();
  toast("PDF export opened. Choose Save as PDF in the print dialog.");
}

$("export-pdf").addEventListener("click", exportBriefPdf);
$("copy-brief").addEventListener("click", () => {
  if (!state.response || isStale()) return;
  const a = state.response.analysis;
  const lines = [`BriefReady · ${state.response.project_type} project`, `${a.readiness.confirmed}/${a.readiness.total} required fields confirmed`,
    "", "Original client message", state.response.client_text];
  if (state.sample) lines.unshift("Cached sample");
  const replyHistory = [...(state.response.prior_replies || []), state.response.reply_text].filter(Boolean);
  if (replyHistory.length) {
    lines.push("", "Client reply history");
    replyHistory.forEach((reply, index) => lines.push(`Reply ${index + 1}`, reply));
  }
  groups.forEach((group) => {
    if (!a[group].length) return;
    lines.push("", groupNames[group]);
    a[group].forEach((item) => {
      lines.push(`- ${item.label}: ${item.value || "Not specified"}${item.reason ? ` (${item.reason})` : ""}${item.reviewed ? " [reviewed]" : ""}`);
      item.evidence.forEach((entry) => lines.push(`  ${entry.source === "client" ? "Original" : `Reply ${(entry.reply_index ?? 0) + 1}`}${entry.active === false ? " (earlier)" : ""}: “${entry.statement || entry.quote}”`));
    });
  });
  if ((a.requirements || []).length) {
    lines.push("", "Detected requirements checklist");
    a.requirements.forEach((item) => {
      lines.push(`- ${item.name}: ${item.status}`);
      (item.history || []).forEach((entry) => lines.push(`  ${entry.source === "client" ? "Original" : `Reply ${(entry.reply_index ?? 0) + 1}`}: “${entry.quote || ""}”`));
    });
  }
  copyText(lines.join("\n"), "Brief copied.");
});
$("copy-questions").addEventListener("click", () => {
  if (!state.response || isStale()) return;
  const lines = state.response.analysis.questions.map((question, index) => {
    const priority = Number.isFinite(question.priority) ? question.priority : 2;
    const label = priority <= 1 ? "RESOLVE FIRST" : priority === 2 ? "NEXT" : "HELPFUL DETAIL";
    return `${index + 1}. [${label}] ${question.text}`;
  });
  const message = `Hi! To finalise the project brief, could you clarify the following?\n\n${lines.join("\n")}\n\nThank you!`;
  copyText(state.sample ? `Cached sample\n\n${message}` : message, "Questions copied for messaging.");
});
$("edit-form").addEventListener("submit", saveEdit);
$("load-example").addEventListener("click", loadExample);
$("connection-retry").addEventListener("click", async () => {
  $("connection-retry").disabled = true;
  if (await probeApi()) toast("API connected. The next analysis will use the backend.");
  else {
    toast("API is still unavailable. Please try again.");
  }
  $("connection-retry").disabled = false;
});
$("retry-analysis").addEventListener("click", () => {
  if (state.lastRequest && !state.busy) {
    $(state.lastRequest.isReply ? "reply-form" : "request-form").requestSubmit();
  }
});
$("view-sample").addEventListener("click", loadExample);
$("restore-draft").addEventListener("click", restoreDraft);
$("help-open").addEventListener("click", () => $("help-dialog").showModal());
document.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", () => $(button.dataset.close).close()));
$("client-text").addEventListener("invalid", () => {
  $("client-validation").hidden = false;
  $("client-text").setAttribute("aria-invalid", "true");
});
$("client-text").addEventListener("input", () => {
  if ($("client-text").value.trim()) {
    $("client-validation").hidden = true;
    $("client-text").removeAttribute("aria-invalid");
  }
  updateControls(); schedulePersist();
});
$("project-type").addEventListener("change", () => { updateControls(); schedulePersist(); });
$("reply-text").addEventListener("input", () => { updateControls(); schedulePersist(); });
$("local-save-toggle").addEventListener("click", () => {
  if (!state.localSaveEnabled) {
    state.localSaveEnabled = true;
    $("local-save-toggle").textContent = "Stop saving";
    $("local-save-toggle").setAttribute("aria-pressed", "true");
    persistWorkspace();
    toast("Local saving enabled for this browser only.");
    return;
  }
  if (!window.confirm("Stop saving and clear the locally saved brief? Your current tab will stay open, but this data will not be restored after you leave.")) return;
  workspaceStore?.clear();
  state.localSaveEnabled = false;
  $("local-save-toggle").textContent = "Save on this device";
  $("local-save-toggle").setAttribute("aria-pressed", "false");
  $("workspace-save-status").textContent = "Not saved";
  $("workspace-save-status").title = "No client text is stored by BriefReady.";
  toast("Local saving stopped and saved data cleared. Your current tab is unchanged.");
});
window.addEventListener("beforeunload", () => {
  clearTimeout(persistTimer);
  persistWorkspace();
});

const workflowLinks = [...document.querySelectorAll(".workflow-links a")];
let lastWorkspaceSection = "#capture";
function markWorkflowSection(hash) {
  workflowLinks.forEach((link) => {
    if (link.getAttribute("href") === hash) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
}
workflowLinks.forEach((link) => link.addEventListener("click", () => {
  const hash = link.getAttribute("href");
  if (hash !== "#clarify") lastWorkspaceSection = hash;
  markWorkflowSection(hash);
}));
if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) markWorkflowSection("#clarify");
    else markWorkflowSection(lastWorkspaceSection);
  }, { threshold: 0.3 });
  observer.observe($("clarify"));
}


/* Public demo client and project workspace. */
const PROJECT_STATUSES = ["discovery", "awaiting_client", "ready", "in_progress", "completed", "archived"];
let workspaceClients = [];
let workspaceProjects = [];
let workspaceRefreshVersion = 0;

function workspaceMessage(message, isError = false) {
  const node = $("workspace-connect-status");
  if (!node) return;
  node.textContent = message;
  node.classList.toggle("field-error", isError);
}

async function workspaceApi(path, options = {}) {
  const method = String(options.method || "GET").toUpperCase();
  // Only retry reads: retrying POST/PATCH could create duplicate records or
  // apply the same update twice when a proxy drops the response.
  const retryable = method === "GET" || method === "HEAD";
  const maxAttempts = retryable ? 3 : 1;

  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(apiBase + path, {
        ...options,
        credentials: "same-origin",
        signal: controller.signal,
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(options.headers || {}),
        },
      });

      let data = null;
      try { data = await response.json(); } catch (_) {}

      if (!response.ok) {
        if (retryable && [502, 503, 504].includes(response.status) && attempt + 1 < maxAttempts) {
          await new Promise((resolve) => setTimeout(resolve, 500 * (attempt + 1)));
          continue;
        }
        const detail = typeof data?.detail === "string" ? data.detail :
          response.status === 502 || response.status === 503 || response.status === 504
            ? `The demo workspace is temporarily unavailable (HTTP ${response.status}). Wait a moment and select Refresh workspace.`
            : `Workspace request failed (HTTP ${response.status}). Please try again.`;
        const error = new Error(detail);
        error.httpStatus = response.status;
        throw error;
      }
      return data;
    } catch (error) {
      if (error.httpStatus) throw error;
      // GET/HEAD requests are safe to retry; never replay workspace writes.
      if (retryable && attempt + 1 < maxAttempts &&
          (error.name === "AbortError" || error instanceof TypeError)) {
        await new Promise((resolve) => setTimeout(resolve, 500 * (attempt + 1)));
        continue;
      }
      if (error.name === "AbortError") {
        throw new Error("The demo workspace timed out. Check the backend deployment and select Refresh workspace.");
      }
      if (error instanceof TypeError) {
        throw new Error("Could not reach the demo workspace. Check the backend connection and select Refresh workspace.");
      }
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error("The demo workspace is temporarily unavailable. Please select Refresh workspace.");
}

function setWorkspaceSignedIn(enabled) {
  $("workspace-manager").hidden = !enabled;
}

async function refreshWorkspace(preferredClientId = "") {
  // Ignore an older refresh that finishes after a newer one. In particular,
  // the initial page-load read must not overwrite the client list after a
  // client has just been created and the post-create refresh has completed.
  const refreshVersion = ++workspaceRefreshVersion;
  const [clients, projects] = await Promise.all([
    workspaceApi("/api/demo/clients"),
    workspaceApi("/api/demo/projects"),
  ]);
  if (refreshVersion !== workspaceRefreshVersion) return;
  workspaceClients = clients;
  workspaceProjects = projects;
  renderWorkspace(preferredClientId);
}

function renderWorkspace(preferredClientId = "") {
  const select = $("project-client-select");
  const previousClientId = select.value;
  select.replaceChildren();

  if (workspaceClients.length) {
    workspaceClients.forEach((client) => {
      const option = document.createElement("option");
      option.value = client.id;
      option.textContent = client.name + (client.company ? " ? " + client.company : "");
      select.append(option);
    });
    const selectedClientId = workspaceClients.some((client) => client.id === preferredClientId)
      ? preferredClientId
      : workspaceClients.some((client) => client.id === previousClientId)
        ? previousClientId : workspaceClients[0].id;
    select.value = selectedClientId;
  } else {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "Add a client first";
    select.append(option);
  }

  const savedSelect = $("saved-project-select");
  // Preserve the selected project when a refresh rebuilds the options. Without
  // this, status updates clear the selection and history actions silently stop.
  const previousProjectId = savedSelect.value;
  savedSelect.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = workspaceProjects.length ? "Select a saved project" : "No saved projects";
  savedSelect.append(placeholder);

  workspaceProjects.forEach((project) => {
    const option = document.createElement("option");
    option.value = project.id;
    option.textContent = project.title;
    savedSelect.append(option);
  });
  if (workspaceProjects.some((project) => project.id === previousProjectId)) {
    savedSelect.value = previousProjectId;
  }

  const list = $("workspace-project-list");
  list.replaceChildren();

  if (!workspaceProjects.length) {
    list.append(element("p", "muted", "No saved projects yet. Add a client and create your first project."));
  } else {
    workspaceProjects.slice().sort((a, b) =>
      String(b.updated_at || "").localeCompare(String(a.updated_at || ""))
    ).forEach((project) => {
      const card = element("article", "workspace-project-card");
      const copy = element("div", "workspace-project-copy");
      const client = workspaceClients.find((item) => item.id === project.client_id);

      copy.append(
        element("strong", "", project.title),
        element("span", "", (client?.name || "Client") + " ? " + project.project_type),
        element("small", "", "Updated " + new Date(project.updated_at).toLocaleString())
      );

      const status = document.createElement("select");
      status.className = "project-status-select";
      status.setAttribute("aria-label", "Status for " + project.title);
      status.dataset.projectStatus = project.id;

      PROJECT_STATUSES.forEach((value) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = value.replaceAll("_", " ");
        option.selected = project.status === value;
        status.append(option);
      });

      card.append(copy, status);
      list.append(card);
    });
  }
  list.dataset.loaded = "true";
}

function confirmedBriefValue(field) {
  return state.response?.analysis?.confirmed?.find((item) => item.field === field)?.value || "";
}

function renderProjectHistory(project) {
  const entries = Array.isArray(project.activity) ? project.activity : [];
  $("project-history-title").textContent = "History ? " + project.title;
  $("project-history-list").replaceChildren();

  if (!entries.length) {
    $("project-history-list").append(
      element("li", "", "No activity has been recorded for this project yet.")
    );
  } else {
    entries.slice().reverse().forEach((entry) => {
      const item = element("li", "project-history-entry");
      const heading = element("div");
      heading.append(
        element("strong", "", entry.event === "project_created" ? "Project created" :
          entry.event === "project_updated" ? "Project updated" :
          entry.event === "project_status_changed" ? "Project status changed" : "Activity"),
        element("time", "", new Date(entry.created_at).toLocaleString())
      );
      item.append(heading);

      const changes = entry.detail?.changes || entry.changes || {};
      Object.entries(changes).forEach(([field, values]) => {
        const line = element("p");
        line.append(
          element("strong", "", field.replaceAll("_", " ") + ": "),
          document.createTextNode(
            String(values.before ?? "?") + " ? " + String(values.after ?? "?")
          )
        );
        item.append(line);
      });
      $("project-history-list").append(item);
    });
  }
  $("project-history-panel").hidden = false;
}

$("workspace-connect")?.remove();
setWorkspaceSignedIn(true);
$("workspace-import").disabled = true;
$("workspace-import").hidden = true;
document.querySelector('label[for="workspace-import"]')?.setAttribute("hidden", "");

async function initializeCloudWorkspace() {
  setWorkspaceSignedIn(true);
  workspaceMessage("Connecting to the public demo workspace…");
  try {
    await workspaceApi("/api/demo/status");
    await refreshWorkspace();
    workspaceMessage("Public demo workspace connected. Use fictional data only; demo records are visible to visitors.");
  } catch (error) {
    setWorkspaceSignedIn(false);
    workspaceMessage(error.message || "Could not connect to the public demo workspace.", true);
  }
}
initializeCloudWorkspace();

$("client-create-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const name = $("new-client-name").value.trim();
  const email = $("new-client-email").value.trim();
  const company = $("new-client-company").value.trim();

  if (!name || name.length > 160 || email.length > 254 || company.length > 160) {
    return workspaceMessage("Check the client name, email, and company lengths.", true);
  }
  if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return workspaceMessage("Enter a valid email address or leave it blank.", true);
  }
  if (workspaceClients.some((client) =>
    client.name.toLowerCase() === name.toLowerCase() &&
    (client.email || "").toLowerCase() === email.toLowerCase()
  )) {
    return workspaceMessage("This client already exists. Select the existing client instead.", true);
  }

  try {
    const createdClient = await workspaceApi("/api/demo/clients", {
      method: "POST",
      body: JSON.stringify({ name, email, company }),
    });
    form.reset();
    // Reflect the successful create response immediately, then reconcile with
    // the persisted list while explicitly preserving this client's selection.
    if (createdClient?.id) {
      if (!workspaceClients.some((client) => client.id === createdClient.id)) {
        workspaceClients = [createdClient, ...workspaceClients];
      }
      renderWorkspace(createdClient.id);
    }
    await refreshWorkspace(createdClient?.id || "");
    if (!createdClient?.id || !workspaceClients.some((client) => client.id === createdClient.id)) {
      throw new Error("The client was created, but the refreshed workspace did not return it. Select Refresh workspace and try again.");
    }
    $("project-client-select").value = createdClient.id;
    workspaceMessage("Client saved to your public demo workspace.");
  } catch (error) {
    workspaceMessage(error.message || "Could not save client.", true);
  }
});

$("use-current-brief")?.addEventListener("click", () => {
  if (!state.response || state.response.client_text !== $("client-text").value) {
    workspaceMessage("Analyse the current client request first, then use this shortcut.", true);
    return;
  }
  $("new-project-title").value = "New " + state.response.project_type + " project";
  $("new-project-type").value = state.response.project_type;
  $("new-project-request").value = state.response.client_text;
  $("new-project-deadline").value = confirmedBriefValue("launch_date");
  $("new-project-budget").value = confirmedBriefValue("budget");
  workspaceMessage("Current request copied. The evidence-checked brief will be saved with the project.");
});

$("project-create-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const clientId = $("project-client-select").value;
  const title = $("new-project-title").value.trim();
  const originalRequest = $("new-project-request").value.trim();

  if (!workspaceClients.some((client) => client.id === clientId)) {
    return workspaceMessage("Add and select a client first.", true);
  }
  if (!title || title.length > 200 || !originalRequest || originalRequest.length > 12000) {
    return workspaceMessage("Enter a project title and original request within the allowed limits.", true);
  }

  const payload = {
    client_id: clientId,
    title,
    project_type: $("new-project-type").value,
    deadline: $("new-project-deadline").value.trim(),
    budget: $("new-project-budget").value.trim(),
    original_request: originalRequest,
    latest_reply: state.response?.client_text === $("client-text").value
      ? (state.response.reply_text || "") : $("reply-text").value,
    analysis: state.response?.client_text === $("client-text").value
      ? state.response.analysis : null,
    status: "discovery",
  };

  try {
    const project = await workspaceApi("/api/demo/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    form.reset();
    await refreshWorkspace();
    $("saved-project-select").value = project.id;
    workspaceMessage("Project saved to the public demo workspace with its original request and creation history.");
  } catch (error) {
    workspaceMessage(error.message || "Could not save project.", true);
  }
});

$("sync-current-brief")?.addEventListener("click", async () => {
  const projectId = $("saved-project-select").value;
  const project = workspaceProjects.find((item) => item.id === projectId);
  if (!project) return workspaceMessage("Select a saved project first.", true);

  if (!state.response || state.response.client_text !== $("client-text").value) {
    return workspaceMessage("Analyse the current request or client reply before updating a saved project.", true);
  }

  const payload = {
    latest_reply: state.response.reply_text || "",
    analysis: state.response.analysis,
    deadline: confirmedBriefValue("launch_date") || project.deadline || "",
    budget: confirmedBriefValue("budget") || project.budget || "",
  };

  try {
    await workspaceApi("/api/demo/projects/" + encodeURIComponent(project.id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    await refreshWorkspace();
    $("saved-project-select").value = project.id;
    workspaceMessage("Demo project updated. Previous and new values are recorded in its history.");
  } catch (error) {
    workspaceMessage(error.message || "Could not update project.", true);
  }
});

$("view-project-history")?.addEventListener("click", async () => {
  const projectId = $("saved-project-select").value;
  if (!projectId) return workspaceMessage("Select a saved project to view its history.", true);

  try {
    const project = await workspaceApi("/api/demo/projects/" + encodeURIComponent(projectId));
    renderProjectHistory(project);
    workspaceMessage("Project history loaded from the public demo workspace.");
  } catch (error) {
    workspaceMessage(error.message || "Could not load project history.", true);
  }
});

$("workspace-refresh")?.addEventListener("click", async () => {
  try {
    await refreshWorkspace();
    workspaceMessage("Public demo client and project list refreshed.");
  } catch (error) {
    workspaceMessage(error.message || "Could not refresh workspace.", true);
  }
});

$("workspace-project-list")?.addEventListener("change", async (event) => {
  const project = workspaceProjects.find((item) => item.id === event.target.dataset.projectStatus);
  if (!project || !PROJECT_STATUSES.includes(event.target.value)) return;

  const before = project.status;
  const after = event.target.value;
  if (before === after) return;

  event.target.disabled = true;
  try {
    await workspaceApi("/api/demo/projects/" + encodeURIComponent(project.id), {
      method: "PATCH",
      body: JSON.stringify({ status: after }),
    });
    await refreshWorkspace();
    workspaceMessage("Project status and its change history were saved to the public demo workspace.");
  } catch (error) {
    event.target.value = before;
    workspaceMessage(error.message || "Could not update project status.", true);
  } finally {
    event.target.disabled = false;
  }
});

$("workspace-export")?.addEventListener("click", async () => {
  try {
    workspaceMessage("Preparing public demo workspace backup?");
    const projects = await Promise.all(workspaceProjects.map((project) =>
      workspaceApi("/api/demo/projects/" + encodeURIComponent(project.id))
    ));
    const payload = {
      format: "briefready-public-demo-workspace",
      version: 1,
      exported_at: new Date().toISOString(),
      clients: workspaceClients,
      projects,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "briefready-public-demo-workspace-backup.json";
    link.click();
    URL.revokeObjectURL(url);
    workspaceMessage("Public demo workspace backup exported. Keep the JSON file somewhere safe.");
  } catch (error) {
    workspaceMessage(error.message || "Could not export demo backup.", true);
  }
});

$("workspace-import")?.addEventListener("change", () => {
  workspaceMessage("Demo backup import is not available yet. Your existing backup file has not been changed.", true);
});

async function start() {
  updateControls();
  if (!restoreWorkspace()) {
    loadExample();
    $("sample-label").textContent = "Demo sample · Your own brief is not saved unless you select Save on this device.";
  }
  await probeApi();
}
start();
