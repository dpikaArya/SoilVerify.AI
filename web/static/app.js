/* SoilVerify.AI - web interface logic (no build step). */
"use strict";

const state = {
  parameters: [],
  backend: "local",
  mode: "live",
  verifying: false,
  controller: null,
  timer: null,
  lastRequest: null,
  results: null,
  imported: null,
  timeoutSeconds: 30,
  verifySeq: 0,
};

const el = (id) => document.getElementById(id);

/* ------------------------------------------------------------------ */
/* Initialisation                                                      */
/* ------------------------------------------------------------------ */
async function init() {
  await Promise.all([
    loadMeta(),
    loadHealth(),
    loadHistory().catch(() => {}),
  ]);
}

async function loadMeta() {
  try {
    const res = await fetch("/api/parameters");
    if (!res.ok) throw new Error(`Parameters request failed (${res.status})`);
    const data = await res.json();
    state.parameters = data.parameters || [];
    renderForm();
  } catch (err) {
    showBanner(`Could not load parameter definitions: ${err.message}`);
  }
}

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) return;
    const data = await res.json();
    state.backend = data.backend || "local";
    state.mode = data.mode || "live";
    const badge = el("backend-badge");
    badge.textContent = `${data.backend} (${data.mode})`;
    badge.classList.toggle("badge-live", data.mode === "live");
    badge.classList.toggle("badge-mock", data.mode === "mock");
    if (typeof data.timeout_seconds === "number" && data.timeout_seconds > 0) {
      state.timeoutSeconds = data.timeout_seconds;
    }
  } catch (_err) {
    el("backend-badge").textContent = "backend unreachable";
  }
}

/* ------------------------------------------------------------------ */
/* Sample metadata                                                     */
/* ------------------------------------------------------------------ */
const META_FIELDS = [
  ["meta-description", "description"],
  ["meta-collection-date", "collection_date"],
  ["meta-testing-date", "testing_date"],
  ["meta-laboratory", "laboratory"],
  ["meta-operator", "operator"],
  ["meta-location", "location"],
  ["meta-remarks", "remarks"],
];

const META_INPUTS = Object.fromEntries(
  META_FIELDS.map(([id, key]) => [key, id])
);

function collectMetadata() {
  let any = false;
  const meta = {};
  META_FIELDS.forEach(([id, key]) => {
    const value = el(id).value.trim();
    if (value) {
      meta[key] = value;
      any = true;
    }
  });
  return any ? meta : null;
}

function setMetadataInputs(metadata) {
  if (!metadata) return;
  Object.entries(META_INPUTS).forEach(([key, id]) => {
    if (metadata[key] !== undefined && metadata[key] !== null) {
      el(id).value = String(metadata[key]);
    }
  });
}

function clearMetadataInputs() {
  Object.values(META_INPUTS).forEach((id) => { el(id).value = ""; });
}

/* ------------------------------------------------------------------ */
/* Form rendering                                                      */
/* ------------------------------------------------------------------ */
function formatBand(name, rule) {
  if (!rule) return name;
  return `${name} [${rule}]`;
}

function renderForm() {
  const grid = el("params-grid");
  grid.setAttribute("aria-busy", "false");
  grid.textContent = "";

  state.parameters.forEach((def) => {
    const card = document.createElement("div");
    card.className = "param-card";
    card.dataset.parameter = def.parameter;

    const bandText = (def.bands || []).length
      ? def.bands.map((b) => formatBand(b.name, b.rule)).join("  \u00b7  ")
      : def.unit || "no configured reference bands";

    card.innerHTML = `
      <div class="param-name">
        <span>${escapeHtml(def.parameter)}</span>
        <span class="param-label">${escapeHtml(def.label || "")}</span>
      </div>
      <div class="param-bands">${escapeHtml(bandText)}</div>
      <div class="param-inputs">
        <input type="number" step="any" inputmode="decimal"
               id="val-${def.parameter}" placeholder="${def.example ?? ""}" />
        <input type="text" class="unit-field" id="unit-${def.parameter}"
               maxlength="24" placeholder="${escapeHtml(def.default_unit || "unit?")}" />
      </div>
      <div class="field-error" id="err-${def.parameter}"></div>
    `;
    grid.appendChild(card);
  });
}

/* ------------------------------------------------------------------ */
/* Reading collection + validation                                     */
/* ------------------------------------------------------------------ */
function collectReadings() {
  const readings = [];
  let valid = true;

  state.parameters.forEach((def) => {
    const valInput = el(`val-${def.parameter}`);
    const unitInput = el(`unit-${def.parameter}`);
    const card = valInput.closest(".param-card");
    const errBox = el(`err-${def.parameter}`);
    const raw = (valInput.value || "").trim().replace(/,/g, "");
    const unit = (unitInput.value || "").trim();
    card.classList.remove("invalid");
    errBox.textContent = "";

    if (raw === "") {
      readings.push({ parameter: def.parameter, value: null, unit });
      return;
    }
    const numeric = Number(raw);
    if (!Number.isFinite(numeric)) {
      valid = false;
      card.classList.add("invalid");
      errBox.textContent = "Enter a numeric value.";
      return;
    }
    readings.push({ parameter: def.parameter, value: numeric, unit });
  });

  return { readings, valid };
}

/* ------------------------------------------------------------------ */
/* Verify (bounded, cancellable, stale-safe)                           */
/* ------------------------------------------------------------------ */
function invalidatePending() {
  // Invalidate any in-flight verification so it can never touch the UI,
  // and clear the shared loading state it would otherwise own.
  state.verifySeq += 1;
  if (state.controller) {
    console.log("[VERIFY] invalidatePending: aborting in-flight controller");
    state.controller.abort();
    state.controller = null;
  }
  stopElapsed();
  setLoading(false);
}

async function verify() {
  const token = ++state.verifySeq;
  console.log("[VERIFY] starting request (token=%d)", token);

  const sampleId = el("sample-id").value.trim() || "S01";
  const { readings, valid } = collectReadings();

  if (!valid) {
    showBanner("Fix the highlighted numeric input errors before verifying.");
    return;
  }
  hideBanner();

  const payload = {
    sample_id: sampleId,
    readings,
    metadata: collectMetadata(),
  };
  if (!payload.readings.some((r) => r.value !== null)) {
    showBanner("Enter at least one soil reading to verify.");
    return;
  }

  state.lastRequest = payload;
  if (state.controller) {
    console.log("[VERIFY] replaced prior in-flight controller");
    state.controller.abort();
    state.controller = null;
  }
  state.controller = new AbortController();
  console.log("[VERIFY] AbortController created (token=%d)", token);

  // Frontend safety watchdog: the server has its own deadline
  // (timeout_seconds from /api/health); we only fire if the response never
  // arrives at all, so the UI can never sit on the spinner forever.
  const frontendTimeoutMs = (Math.max(state.timeoutSeconds || 1, 1) + 20) * 1000;
  let watchdogActive = false;
  const watchdog = setTimeout(() => {
    if (state.controller) {
      watchdogActive = true;
      console.log("[VERIFY] frontend watchdog fired after %dms; aborting",
                  frontendTimeoutMs);
      state.controller.abort();
    }
  }, frontendTimeoutMs);

  setLoading(true, "Verifying readings\u2026");
  startElapsed();
  try {
    console.log("[VERIFY] POST /api/verify sent (token=%d)", token);
    const res = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: state.controller.signal,
    });
    const data = await readJson(res);
    if (token !== state.verifySeq) {
      console.log("[VERIFY] stale response ignored (token %d != %d)",
                  token, state.verifySeq);
      return;
    }
    console.log("[VERIFY] response %d processed (token=%d)", res.status, token);
    hideBanner();
    if (data && data.status && data.status !== "OK") {
      renderResults(data);
    } else if (!res.ok) {
      throw new Error(formatApiError(data) || `Verification failed (${res.status})`);
    } else {
      renderResults(data);
      loadHistory();
    }
  } catch (err) {
    if (token !== state.verifySeq) {
      console.log("[VERIFY] stale error ignored (token %d != %d)",
                  token, state.verifySeq);
      return;
    }
    console.log("[VERIFY] fetch rejected: name=%s message=%s",
                err.name, err.message || "");
    if (err.name === "AbortError") {
      if (watchdogActive) {
        showBanner(
          `The server did not respond within ${frontendTimeoutMs / 1000}s. ` +
          "Check that the server is running, then retry.");
      } else {
        showBanner("Verification cancelled. No result was produced.");
      }
    } else {
      hideResults();
      showBanner(err.message);
    }
  } finally {
    clearTimeout(watchdog);
    if (token === state.verifySeq) {
      console.log("[VERIFY] finally reached; clearing loading (token=%d)", token);
      stopElapsed();
      setLoading(false);
      state.controller = null;
    } else {
      console.log("[VERIFY] finally skipped for stale token %d", token);
    }
  }
}

function cancelVerification() {
  console.log("[VERIFY] cancel requested");
  if (state.controller) {
    console.log("[VERIFY] AbortController.abort() called");
    state.controller.abort();
  } else {
    console.log("[VERIFY] no active controller to cancel");
  }
}

async function readJson(res) {
  try {
    return await res.json();
  } catch (_err) {
    return null;
  }
}

function formatApiError(data) {
  if (!data) return "";
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((d) => (d.loc ? `${d.loc.slice(1).join(".")}: ${d.msg}` : d.msg))
      .join("; ");
  }
  if (data.error && typeof data.error === "object") {
    return data.error.message || JSON.stringify(data.error);
  }
  return JSON.stringify(data);
}

/* ------------------------------------------------------------------ */
/* Elapsed-time observability                                          */
/* ------------------------------------------------------------------ */
function startElapsed() {
  stopElapsed();
  const start = Date.now();
  el("elapsed").hidden = false;
  el("loader-elapsed").hidden = false;
  updateElapsed(start);
  state.timer = setInterval(() => updateElapsed(start), 100);
}

function updateElapsed(start) {
  const seconds = ((Date.now() - start) / 1000).toFixed(1);
  el("elapsed").textContent = `${seconds}s elapsed`;
  el("loader-elapsed").textContent = `${seconds}s elapsed`;
}

function stopElapsed() {
  if (state.timer) clearInterval(state.timer);
  state.timer = null;
  el("elapsed").hidden = true;
  el("loader-elapsed").hidden = true;
}

/* ------------------------------------------------------------------ */
/* Results rendering                                                   */
/* ------------------------------------------------------------------ */
function renderResults(data) {
  if (!data) return;
  state.results = data;
  const v = data.verification || null;
  const overall = v ? v.overall_status || {} : {};

  el("results").hidden = false;
  hideBanner();

  el("res-sample").textContent = v ? v.sample_id || "\u2013"
    : (state.lastRequest ? state.lastRequest.sample_id : "\u2013");
  el("res-timestamp").textContent = formatTimestamp(data.generated_at);
  el("res-source").textContent = `${data.backend || "?"} / ${data.mode || "?"}`;
  el("res-request").textContent = data.request_id || "\u2013";

  const prov = data.provenance || {};
  const provText = [
    prov.app_version ? `app ${prov.app_version}` : "",
    prov.policy_version ? `policy ${prov.policy_version}` : "",
    prov.config_name || "",
  ].filter(Boolean).join(" \u00b7 ") || "\u2013";
  el("res-provenance").textContent = provText;

  const banner = el("result-status");
  banner.className = "status-banner " + (
    data.status === "OK" ? statusClass(overall.verdict) : "status-" + statusKey(data.status)
  );
  el("status-verdict").textContent =
    data.status === "OK" ? (overall.verdict || "Not Verified") : String(data.status);

  if (data.status === "OK" && v) {
    el("status-code").textContent =
      `${overall.code || ""}${overall.final_decision ? " \u2014 " + overall.final_decision : ""}`;
    el("status-summary").textContent = overall.summary || "";

    renderMetadata(v.metadata);
    renderActions(overall);
    renderFlags(overall);
    renderParamTable(Array.isArray(v.parameters) ? v.parameters : []);
    renderScores(v.scores);
    renderLimitations(v.limitations);
    el("export-json-btn").hidden = false;
    el("export-csv-btn").hidden = false;
    el("print-btn").hidden = false;
  } else {
    const err = data.error || {};
    el("status-code").textContent = err.message || "";
    el("status-summary").textContent =
      err.detail || "No verification result was produced for this attempt.";
    el("res-metadata").hidden = true;
    el("res-actions").hidden = true;
    el("res-flags").hidden = true;
    const body = el("results-body");
    body.textContent = "";
    body.innerHTML = `<tr><td colspan="5" class="action-text">Operational
      outcome \u2014 ${escapeHtml(String(data.status))}. This is never a
      verified / not-verified verdict.</td></tr>`;
    renderScores(null);
    renderLimitations([]);
    el("export-json-btn").hidden = true;
    el("export-csv-btn").hidden = true;
    el("print-btn").hidden = true;
  }

  el("results").scrollIntoView({ behavior: "smooth", block: "start" });
}

function statusKey(status) {
  return String(status || "ERROR").toLowerCase();
}

function statusClass(verdict) {
  if (verdict === "Verified") return "status-verified";
  if (verdict === "Needs Review") return "status-review";
  return "status-fail";
}

function renderMetadata(metadata) {
  const block = el("res-metadata");
  const list = el("res-metadata-list");
  list.textContent = "";
  const entries = Object.entries(metadata || {});
  block.hidden = entries.length === 0;
  entries.forEach(([key, value]) => {
    if (value === null || value === undefined || value === "") return;
    const row = document.createElement("div");
    row.innerHTML = `<dt>${escapeHtml(key.replace(/_/g, " "))}</dt><dd>${escapeHtml(String(value))}</dd>`;
    list.appendChild(row);
  });
}

function renderActions(status) {
  const actions = (status.recommended_actions || []).filter(Boolean);
  el("res-actions").hidden = actions.length === 0;
  el("res-actions-list").textContent = "";
  actions.forEach((a) => {
    const li = document.createElement("li");
    li.textContent = a;
    el("res-actions-list").appendChild(li);
  });
}

function renderFlags(status) {
  const flags = (status.major_flags || []).filter(Boolean);
  el("res-flags").hidden = flags.length === 0;
  el("res-flags-list").textContent = "";
  flags.forEach((f) => {
    const li = document.createElement("li");
    li.textContent = f;
    el("res-flags-list").appendChild(li);
  });
}

function verdictPill(verdict) {
  const cls = {
    "Pass": "v-pass",
    "Needs Review": "v-review",
    "Fail": "v-fail",
    "Missing": "v-missing",
  }[verdict] || "v-review";
  return `<span class="verdict-pill ${cls}">${escapeHtml(verdict)}</span>`;
}

function renderParamTable(parameters) {
  const tbody = el("results-body");
  tbody.textContent = "";
  parameters.forEach((p) => {
    const reading = fmtValue(p.input_value);
    const valueUsed = p.value_used !== null && p.value_used !== undefined
      ? fmtValue(p.value_used)
      : "\u2013";
    const deviations = (p.deviation || []).length
      ? `<ul class="deviations">${(p.deviation || []).map(
          (d) => `<li>${escapeHtml(d.label)}: ${fmtValue(d.value)} ${escapeHtml(d.unit || "")}</li>`
        ).join("")}</ul>`
      : "";
    const issues = (p.issues || []).length
      ? `<ul class="issues">${(p.issues || []).map(
          (i) => `<li>${escapeHtml(i)}</li>`
        ).join("")}</ul>`
      : "";

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td data-label="Parameter"><strong>${escapeHtml(p.parameter)}</strong>${p.label && p.label !== p.parameter ? ` <span class="param-label">${escapeHtml(p.label)}</span>` : ""}</td>
      <td data-label="Reading">${reading} <small class="ref-range">${escapeHtml(p.unit || "")}</small></td>
      <td data-label="Category / Reference">
        <strong>${escapeHtml(p.category || "Not assessed")}</strong>
        <small class="ref-range">${escapeHtml(p.reference_range || "")}</small>
        ${deviations}
      </td>
      <td data-label="Verdict">${verdictPill(p.verdict)}<br/>
        <small class="ref-range">${escapeHtml(p.final_decision || "")}</small>
      </td>
      <td data-label="Assessment">
        <strong>${escapeHtml(p.acceptable || "")}</strong><br/>
        <span class="action-text">${escapeHtml(p.explanation || "")}</span>
        ${issues}
        ${p.recommended_action ? `<div class="action-text"><strong>Action:</strong> ${escapeHtml(p.recommended_action)}</div>` : ""}
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function renderScores(scores) {
  if (!scores || typeof scores.overall_confidence_score !== "number") {
    el("res-scores").hidden = true;
    return;
  }
  el("res-scores").hidden = false;
  const rows = [
    ["Overall confidence", scores.overall_confidence_score],
    ["Analytical quality", scores.analytical_quality_score],
    ["Range classification", scores.range_classification_score],
    ["Relationship consistency", scores.relationship_consistency_score],
    ["Replicate quality", scores.replicate_quality_score],
  ];
  el("res-scores-body").textContent = "";
  rows.forEach(([label, value]) => {
    const v = typeof value === "number" ? value : 0;
    const row = document.createElement("div");
    row.className = "score-row";
    row.innerHTML = `
      <span class="score-label">${label}</span>
      <span class="score-track"><span class="score-fill" style="width:${Math.max(0, Math.min(100, v))}%"></span></span>
      <span class="score-value">${v.toFixed(1)}</span>
    `;
    el("res-scores-body").appendChild(row);
  });
  const note = document.createElement("p");
  note.className = "scores-note";
  note.textContent = scores.note || "";
  el("res-scores-body").appendChild(note);
}

function renderLimitations(limitations) {
  const ul = el("res-limitations");
  ul.textContent = "";
  (limitations || []).forEach((l) => {
    const li = document.createElement("li");
    li.textContent = l;
    ul.appendChild(li);
  });
}

/* ------------------------------------------------------------------ */
/* Exports (from the actual engine response only)                      */
/* ------------------------------------------------------------------ */
function exportCurrent(format) {
  const data = state.results;
  if (!data) return;
  const sample = (data.verification && data.verification.sample_id)
    || (state.lastRequest && state.lastRequest.sample_id) || "sample";
  const when = new Date().toISOString().slice(0, 19).replace(/[:-]/g, "");
  const base = `soilverify_${sample}_${when}`;
  if (format === "json") {
    download(`${base}.json`, JSON.stringify(data, null, 2), "application/json");
  } else {
    download(`${base}.csv`, responseToCsv(data), "text/csv;charset=utf-8");
  }
}

function responseToCsv(data) {
  const v = data.verification || {};
  const overall = v.overall_status || {};
  const rows = (v.parameters || []);
  const header = [
    "request_id", "generated_at", "sample_id", "overall_status", "verdict",
    "parameter", "label", "unit", "reading", "value_used", "category",
    "reference_range", "parameter_verdict", "acceptable", "final_decision",
    "explanation", "recommended_action",
  ];
  const csvRows = [header];
  rows.forEach((p) => {
    csvRows.push([
      data.request_id || "", data.generated_at || "", v.sample_id || "",
      overall.code || "", overall.verdict || "",
      p.parameter || "", p.label || "", p.unit || "",
      fmtExport(p.raw_value), fmtExport(p.value_used),
      p.category || "", p.reference_range || "", p.verdict || "",
      p.acceptable || "", p.final_decision || "", p.explanation || "",
      p.recommended_action || "",
    ]);
  });
  return csvRows.map((row) => row.map(csvCell).join(",")).join("\r\n");
}

function csvCell(value) {
  const text = String(value === null || value === undefined ? "" : value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function fmtExport(value) {
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : String(Number(value.toPrecision(6)));
  }
  return value === null || value === undefined ? "" : String(value);
}

function download(name, content, mime) {
  const blob = new Blob([content], { type: mime });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

function printReport() {
  window.print();
}

/* ------------------------------------------------------------------ */
/* Import (CSV / JSON)                                                 */
/* ------------------------------------------------------------------ */
function detectFormat(fileName, content) {
  const ext = (fileName || "").split(".").pop().toLowerCase();
  if (ext === "json") return "json";
  const trimmed = content.trim();
  if (trimmed.startsWith("{") || trimmed.startsWith("[")) return "json";
  return "csv";
}

async function importPreview() {
  const fileInput = el("import-file");
  const file = fileInput.files && fileInput.files[0];
  if (!file) {
    showImportStatus("Choose a CSV or JSON file first.", true);
    return;
  }
  let text;
  try {
    text = await file.text();
  } catch (err) {
    showImportStatus(`Could not read the file: ${err.message}`, true);
    return;
  }
  const fmt = detectFormat(file.name, text);
  try {
    const res = await fetch("/api/import/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ format: fmt, content: text }),
    });
    const data = await readJson(res);
    if (!res.ok) {
      throw new Error(formatApiError(data) || `Import preview failed (${res.status})`);
    }
    renderImportPreview(data);
  } catch (err) {
    showImportStatus(err.message, true);
  }
}

function showImportStatus(message, isError) {
  const status = el("import-status");
  status.textContent = message;
  status.className = "import-status " + (isError ? "err" : "ok");
  el("import-preview").hidden = false;
}

function renderImportPreview(data) {
  state.imported = data;
  const status = el("import-status");
  status.className = "import-status " + (data.has_errors ? "err" : "ok");
  status.textContent = data.has_errors
    ? `Imported ${data.parameters_found} parameter(s) with ${data.issues.length} issue(s). Fix issues or correct the file; nothing will be applied while errors exist.`
    : `Imported ${data.parameters_found} parameter(s) for sample "${data.sample_id || ""}".`;

  el("import-preview").hidden = false;

  const table = el("import-table");
  const tbody = el("import-table-body");
  tbody.textContent = "";
  if (data.readings.length) {
    table.hidden = false;
    data.readings.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${escapeHtml(r.parameter)}</td>
        <td>${fmtValue(r.value)} ${escapeHtml(r.unit || "")}</td>`;
      tbody.appendChild(tr);
    });
  } else {
    table.hidden = true;
  }

  const issues = el("import-issues");
  issues.textContent = "";
  data.issues.forEach((issue) => {
    const li = document.createElement("li");
    li.className = issue.severity === "error" ? "err" : "warn";
    li.textContent = `${issue.severity === "error" ? "Error" : "Warning"}: ${issue.message}`;
    issues.appendChild(li);
  });

  el("apply-import-btn").hidden = data.has_errors;
}

function applyImport() {
  const data = state.imported;
  if (!data || data.has_errors) return;
  el("sample-id").value = data.sample_id || "S01";
  setMetadataInputs(data.metadata);
  data.readings.forEach((r) => {
    const val = el(`val-${r.parameter}`);
    const unit = el(`unit-${r.parameter}`);
    if (val) val.value = (r.value === null || r.value === undefined) ? "" : r.value;
    if (unit && r.unit) unit.value = r.unit;
  });
  hideImportPreview();
  showBanner("Imported readings applied to the form. Review values (units can be overridden) then click Verify.");
}

function hideImportPreview() {
  el("import-preview").hidden = true;
  el("apply-import-btn").hidden = true;
  state.imported = null;
  el("import-file").value = "";
}

/* ------------------------------------------------------------------ */
/* Example / reset                                                     */
/* ------------------------------------------------------------------ */
async function loadExample() {
  invalidatePending();
  hideBanner();
  try {
    const res = await fetch("/api/example");
    if (!res.ok) throw new Error(`Example request failed (${res.status})`);
    const data = await res.json();
    el("sample-id").value = data.sample_id || "S01";
    (data.readings || []).forEach((r) => {
      if (el(`val-${r.parameter}`)) {
        el(`val-${r.parameter}`).value =
          r.value !== null && r.value !== undefined ? r.value : "";
        if (el(`unit-${r.parameter}`)) el(`unit-${r.parameter}`).value = r.unit || "";
      }
    });
  } catch (err) {
    showBanner(err.message);
  }
}

function resetAll() {
  hideBanner();
  hideResults();
  invalidatePending();
  el("sample-id").value = "S01";
  clearMetadataInputs();
  hideImportPreview();
  state.parameters.forEach((def) => {
    const v = el(`val-${def.parameter}`);
    const u = el(`unit-${def.parameter}`);
    if (v) {
      v.value = "";
      v.closest(".param-card").classList.remove("invalid");
    }
    if (u) u.value = "";
  });
}

/* ------------------------------------------------------------------ */
/* Local history                                                       */
/* ------------------------------------------------------------------ */
async function loadHistory() {
  try {
    const res = await fetch("/api/history");
    if (!res.ok) throw new Error(`History request failed (${res.status})`);
    const data = await res.json();
    renderHistory(data.records || []);
  } catch (err) {
    el("history-empty").textContent = `History unavailable: ${err.message}`;
    el("history-empty").hidden = false;
  }
}

function badgeFor(status) {
  const key = String(status).toLowerCase();
  if (key.includes("timeout")) return "timeout";
  if (key.includes("cancel")) return "cancelled";
  if (key === "ok") return "ok";
  return "error";
}

function renderHistory(records) {
  const empty = el("history-empty");
  const table = el("history-table");
  const body = el("history-body");
  empty.hidden = records.length > 0;
  empty.textContent = "No saved verifications yet.";
  table.hidden = records.length === 0;
  body.textContent = "";

  records.forEach((rec) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${rec.id}</td>
      <td>${escapeHtml(rec.sample_id)}</td>
      <td>${escapeHtml(formatTimestamp(rec.created_at))}</td>
      <td><span class="badge-status badge-${badgeFor(rec.status)}">${escapeHtml(rec.status)}</span></td>
      <td>${escapeHtml(rec.verdict || "\u2013")}</td>`;

    const actions = document.createElement("td");
    actions.className = "history-row-actions";
    const make = (label, cls, fn) => {
      const btn = document.createElement("button");
      btn.textContent = label;
      if (cls) btn.className = cls;
      btn.addEventListener("click", fn);
      return btn;
    };
    actions.append(
      make("View", "", () => viewHistory(rec.id)),
      make("JSON", "", () => exportHistory(rec.id, "json")),
      make("CSV", "", () => exportHistory(rec.id, "csv")),
      make("HTML", "", () => exportHistory(rec.id, "html")),
      make("Delete", "danger", () => deleteHistory(rec.id)),
    );
    tr.appendChild(actions);
    body.appendChild(tr);
  });
}

async function viewHistory(id) {
  hideBanner();
  try {
    const res = await fetch(`/api/history/${id}`);
    if (!res.ok) throw new Error(`Could not load history record: ${res.status}`);
    const record = await res.json();
    renderResults(record.response);
  } catch (err) {
    showBanner(err.message);
  }
}

function exportHistory(id, format) {
  const a = document.createElement("a");
  a.href = `/api/history/${id}/export?format=${encodeURIComponent(format)}`;
  a.download = "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function deleteHistory(id) {
  try {
    const res = await fetch(`/api/history/${id}`, { method: "DELETE" });
    if (res.status !== 204 && !res.ok) {
      throw new Error(`Could not delete history record: ${res.status}`);
    }
    state.results = null;
    await loadHistory();
  } catch (err) {
    showBanner(err.message);
  }
}

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */
function setLoading(on, text) {
  state.verifying = on;
  el("loader").hidden = !on;
  el("verify-btn").disabled = on;
  el("cancel-btn").hidden = !on;
  if (text) el("loader-text").textContent = text;
}

function showBanner(message) {
  const banner = el("banner");
  banner.textContent = message;
  banner.hidden = false;
}

function hideBanner() {
  el("banner").hidden = true;
}

function hideResults() {
  el("results").hidden = true;
  el("res-metadata").hidden = true;
}

function fmtValue(value) {
  if (value === null || value === undefined || value === "") return "\u2013";
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : String(Number(value.toPrecision(6)));
  }
  return String(value);
}

function formatTimestamp(iso) {
  if (!iso) return "\u2013";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/* ------------------------------------------------------------------ */
/* Events                                                              */
/* ------------------------------------------------------------------ */
document.getElementById("readings-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (!state.verifying) verify();
});
document.getElementById("reset-btn").addEventListener("click", resetAll);
document.getElementById("example-btn").addEventListener("click", loadExample);
document.getElementById("cancel-btn").addEventListener("click", cancelVerification);
document.getElementById("loader-cancel-btn").addEventListener("click", cancelVerification);
document.getElementById("import-preview-btn").addEventListener("click", importPreview);
document.getElementById("apply-import-btn").addEventListener("click", applyImport);
document.getElementById("import-info-btn").addEventListener("click", () => {
  const help = el("import-format-help");
  const btn = el("import-info-btn");
  const shown = !help.hidden;
  help.hidden = shown;
  btn.setAttribute("aria-expanded", String(!shown));
});
document.getElementById("export-json-btn").addEventListener("click", () => exportCurrent("json"));
document.getElementById("export-csv-btn").addEventListener("click", () => exportCurrent("csv"));
document.getElementById("print-btn").addEventListener("click", printReport);
document.getElementById("history-refresh-btn").addEventListener("click", loadHistory);

init();