/* arena-daa00cc7 standalone GATED audit review.
   Local payload only; no credentials, orders, connected apps or third-party calls. */
(function () {
  "use strict";

  const SCHEMA = "zencoryx.daa00cc7.audit/v1";
  const SNAPSHOT_FORMAT = "zencoryx.daa00cc7.input-snapshot/v1";
  const SNAPSHOT_PATH = "data/review/daa00cc7/input_snapshot.zip";
  const STATUSES = new Set(["pass", "fail", "review", "unverified"]);
  const AUTH_KEYS = new Set([
    "authentication_succeeded", "run_id", "workflow", "ref", "observed_at",
    "source_url", "evidence_type", "secret_values_included", "account_fields_included",
  ]);
  const FORBIDDEN_KEYS = new Set([
    "balance_cents", "balance_dollars", "portfolio", "positions", "pnl_usd",
    "net_pnl_usd", "net_pnl_usd_settled", "private_key", "kalshi_private_key",
    "kalshi_key_id", "signature", "kalshi-access-signature",
  ]);
  const state = { doc: null, bound: false };

  function el(id) { return document.getElementById(id); }
  function fmt(value) {
    if (value === null || value === undefined || value === "") return "—";
    if (typeof value === "boolean") return value ? "true" : "false";
    return String(value);
  }
  function validHttp(value) {
    if (typeof value !== "string" || !value) return false;
    try {
      const url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password;
    } catch (error) { return false; }
  }
  function make(tag, className, value) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (value !== undefined) node.textContent = fmt(value);
    return node;
  }
  function link(url, label) {
    if (!validHttp(url)) return make("span", "daa-status daa-unverified", "SOURCE UNVERIFIED");
    const a = make("a", "", label || "source");
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }
  function statusBadge(status) {
    const safe = STATUSES.has(status) ? status : "unverified";
    return make("span", "daa-status daa-" + safe, safe);
  }
  function cell(row, value, className) {
    const td = make("td", className || "");
    if (value !== "") td.textContent = fmt(value);
    row.appendChild(td);
    return td;
  }
  function sourceCell(row, record) {
    const td = make("td");
    td.appendChild(link(record && record.source_url, "primary source"));
    const extras = record && Array.isArray(record.source_urls) ? record.source_urls.slice(1) : [];
    if (extras.length) {
      const details = make("details", "daa-evidence");
      details.appendChild(make("summary", "", "+" + extras.length + " more"));
      extras.forEach((url, index) => {
        const line = make("div");
        line.appendChild(link(url, "source " + (index + 2)));
        details.appendChild(line);
      });
      td.appendChild(details);
    }
    row.appendChild(td);
  }
  function evidenceDetails(value) {
    const details = make("details", "daa-evidence");
    details.appendChild(make("summary", "", "View observed evidence"));
    const pre = make("pre", "", JSON.stringify(value === undefined ? null : value, null, 2));
    details.appendChild(pre);
    return details;
  }
  function clear(id) {
    const root = el(id);
    const node = root.tagName === "TABLE" ? root.querySelector("tbody") : root;
    while (node.firstChild) node.removeChild(node.firstChild);
    return root;
  }
  function selectByStatus(rows, selected) {
    return (Array.isArray(rows) ? rows : []).filter((row) => selected === "all" || row.status === selected);
  }
  function walkForbidden(node, path, problems) {
    if (Array.isArray(node)) {
      node.forEach((value, index) => walkForbidden(value, path + "[" + index + "]", problems));
      return;
    }
    if (!node || typeof node !== "object") return;
    Object.keys(node).forEach((key) => {
      if (FORBIDDEN_KEYS.has(key.toLowerCase())) problems.push("forbidden account/credential field at " + path + "." + key);
      walkForbidden(node[key], path + "." + key, problems);
    });
  }

  function payloadProblems(doc) {
    const problems = [];
    if (!doc || typeof doc !== "object" || Array.isArray(doc)) return ["payload is not an object"];
    if (doc.schema !== SCHEMA) problems.push("unexpected schema");
    if (doc.session !== "arena-daa00cc7") problems.push("unexpected session");
    if (typeof doc.source_commit !== "string" || !/^[0-9a-f]{40}$/i.test(doc.source_commit)) problems.push("source commit is not a full SHA");
    if (typeof doc.generated_at !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(doc.generated_at)) problems.push("invalid generated_at");
    const snapshot = doc.input_snapshot;
    if (!snapshot || typeof snapshot !== "object" || Array.isArray(snapshot)) {
      problems.push("frozen input snapshot metadata missing");
    } else {
      const expectedKeys = ["bytes", "files", "format", "path", "sha256"];
      if (Object.keys(snapshot).sort().join(",") !== expectedKeys.join(",")) problems.push("unexpected snapshot metadata fields");
      if (snapshot.format !== SNAPSHOT_FORMAT || snapshot.path !== SNAPSHOT_PATH) problems.push("snapshot format/path mismatch");
      if (typeof snapshot.sha256 !== "string" || !/^[0-9a-f]{64}$/i.test(snapshot.sha256)) problems.push("invalid snapshot SHA-256");
      if (!Number.isSafeInteger(snapshot.bytes) || snapshot.bytes <= 0 || !Number.isSafeInteger(snapshot.files) || snapshot.files <= 0) problems.push("invalid snapshot byte/file count");
    }
    if (doc.data_class !== "OBSERVED" || doc.mode !== "GATED" || doc.publishable !== false) problems.push("audit envelope is not OBSERVED/GATED/closed");
    if (doc.decision !== "NO_BET_NO_NEW_ORDER") problems.push("unexpected decision");
    if (doc.network_requests_made_by_auditor !== 0 || doc.orders_placed_by_auditor !== 0) problems.push("offline/no-order invariant failed");
    if (!doc.summary || doc.summary.decision !== doc.decision) problems.push("summary decision missing/mismatched");
    ["checks", "workflow_findings", "inputs", "questions", "limitations", "official_references"].forEach((key) => {
      if (!Array.isArray(doc[key])) problems.push(key + " must be an array");
    });
    const checks = Array.isArray(doc.checks) ? doc.checks : [];
    const counts = { pass: 0, fail: 0, review: 0, unverified: 0 };
    checks.forEach((row, index) => {
      if (!row || !STATUSES.has(row.status)) problems.push("invalid check status at " + index);
      else counts[row.status] += 1;
      if (!row || !validHttp(row.source_url)) problems.push("check source missing at " + index);
      if (!row || typeof row.id !== "string" || !row.id) problems.push("check id missing at " + index);
    });
    const summary = doc.summary || {};
    if (summary.checks !== checks.length) problems.push("check total does not reconcile");
    Object.keys(counts).forEach((key) => {
      if (summary[key] !== counts[key]) problems.push("summary " + key + " count does not reconcile");
    });
    const computedOk = counts.fail === 0 && counts.unverified === 0;
    if (summary.publication_integrity_ok !== computedOk || doc.ok !== computedOk) problems.push("ok/publication flag does not reconcile");
    const workflows = Array.isArray(doc.workflow_findings) ? doc.workflow_findings : [];
    if (summary.workflow_findings !== workflows.length) problems.push("workflow finding total does not reconcile");
    workflows.forEach((row, index) => {
      if (!row || !STATUSES.has(row.status) || !validHttp(row.source_url)) problems.push("invalid workflow row at " + index);
    });
    const inputs = Array.isArray(doc.inputs) ? doc.inputs : [];
    inputs.forEach((row, index) => {
      if (!row || !validHttp(row.source_url)) problems.push("input source missing at " + index);
      if (!row || typeof row.path !== "string" || !row.path || row.path.startsWith("/") || row.path.split("/").includes("..")) problems.push("unsafe input path at " + index);
      if (!row || typeof row.available !== "boolean") problems.push("input availability missing at " + index);
      if (row && row.sha256 !== null && (typeof row.sha256 !== "string" || !/^[0-9a-f]{64}$/i.test(row.sha256))) problems.push("invalid input hash at " + index);
    });
    const questions = Array.isArray(doc.questions) ? doc.questions : [];
    questions.forEach((row, index) => {
      if (!row || !validHttp(row.source_url)) problems.push("question source missing at " + index);
    });
    const surfaces = doc.surfaces || {};
    ["projection", "morning_research", "bet"].forEach((key) => {
      if (!surfaces[key] || !validHttp(surfaces[key].source_url)) problems.push("surface/source missing: " + key);
    });
    if (!surfaces.bet || surfaces.bet.publishable !== false) problems.push("bet surface is not gated closed");
    if (!doc.demo_artifact || doc.demo_artifact.account_verified !== false || !validHttp(doc.demo_artifact.source_url)) problems.push("demo artifact must remain account-unverified and sourced");
    const auth = doc.authentication;
    if (!auth || auth.authentication_succeeded !== true || !Number.isInteger(auth.run_id) || !validHttp(auth.source_url)) {
      problems.push("exact successful auth evidence missing");
    } else {
      Object.keys(auth).forEach((key) => { if (!AUTH_KEYS.has(key)) problems.push("unexpected auth field: " + key); });
      if (auth.secret_values_included !== false || auth.account_fields_included !== false) problems.push("auth sanitization flags are not false");
      if (auth.source_url !== "https://github.com/itchywonton558-del/Zencoryx3/actions/runs/" + auth.run_id) problems.push("auth run link mismatch");
    }
    if (!doc.test_evidence || typeof doc.test_evidence !== "object" || Array.isArray(doc.test_evidence)) {
      problems.push("executed baseline evidence missing");
    } else {
      if (!validHttp(doc.test_evidence.source_url)) problems.push("baseline source missing");
      if (typeof doc.test_evidence.source_commit !== "string" || !/^[0-9a-f]{40}$/i.test(doc.test_evidence.source_commit)) problems.push("baseline commit invalid");
      if (!Array.isArray(doc.test_evidence.failures)) problems.push("baseline failures must be an array");
    }
    (Array.isArray(doc.official_references) ? doc.official_references : []).forEach((row, index) => {
      if (!row || !validHttp(row.url)) problems.push("official reference source missing at " + index);
    });
    walkForbidden(doc, "$", problems);
    const pemMarker = "BEGIN " + "PRIVATE KEY";
    if (JSON.stringify(doc).includes(pemMarker)) problems.push("private-key marker detected");
    return [...new Set(problems)];
  }

  function renderSummary() {
    const doc = state.doc, summary = doc.summary, auth = doc.authentication;
    el("audit-meta").textContent = "Generated " + doc.generated_at + " · auditor/input commit " + doc.source_commit +
      " · " + doc.inputs.length + " hashed inputs · frozen snapshot " + doc.input_snapshot.files + " files / " +
      doc.input_snapshot.sha256.slice(0, 16) + "… · offline network requests " + doc.network_requests_made_by_auditor;
    el("auth-value").textContent = auth.authentication_succeeded ? "SUCCEEDED" : "FAILED / UNVERIFIED";
    el("auth-note").textContent = "Run " + auth.run_id + " · " + auth.evidence_type + " · no balance, position, key or signature fields.";
    const authLink = el("auth-note");
    authLink.appendChild(document.createTextNode(" "));
    authLink.appendChild(link(auth.source_url, "Actions run"));
    el("fail-value").textContent = fmt(summary.fail);
    el("review-value").textContent = fmt(summary.review + summary.unverified);
    el("workflow-value").textContent = summary.workflow_findings + " static workflow findings · external branch protection unverified.";
    el("decision-value").textContent = "NO BET / NO NEW ORDER";
    el("audit-note").textContent = doc.note + " Publication integrity ok=" + fmt(doc.ok) + ".";
  }

  function renderSurfaces() {
    const doc = state.doc, surfaces = doc.surfaces;
    const projection = clear("projection-table").querySelector("tbody");
    const prows = [
      { name: "Model projections", publishable: surfaces.projection.publishable, rows: surfaces.projection.rows,
        conditional: null, parlays: null, generated: surfaces.projection.generated_at, source_url: surfaces.projection.source_url },
      { name: "Morning research", publishable: "research only", rows: surfaces.morning_research.bets,
        conditional: surfaces.morning_research.conditional, parlays: surfaces.morning_research.parlays,
        generated: surfaces.morning_research.generated_at, source_url: surfaces.morning_research.source_url },
    ];
    prows.forEach((record) => {
      const row = document.createElement("tr");
      cell(row, record.name); cell(row, record.publishable); cell(row, record.rows);
      cell(row, record.conditional); cell(row, record.parlays); cell(row, record.generated); sourceCell(row, record);
      projection.appendChild(row);
    });
    const bet = clear("bet-table").querySelector("tbody");
    const brow = document.createElement("tr");
    cell(brow, "Gated picks"); cell(brow, surfaces.bet.publishable); cell(brow, surfaces.bet.rows);
    cell(brow, surfaces.bet.generated_at); sourceCell(brow, surfaces.bet);
    bet.appendChild(brow);

    const demo = doc.demo_artifact;
    const dbody = clear("demo-table").querySelector("tbody");
    const drow = document.createElement("tr");
    cell(drow, demo.generated_at); cell(drow, demo.trades_total); cell(drow, demo.settled_total);
    cell(drow, demo.gate_status); cell(drow, fmt(demo.open_total) + " / " + fmt(demo.resting_rows));
    cell(drow, demo.account_verified); sourceCell(drow, demo);
    dbody.appendChild(drow);
    el("demo-note").textContent = demo.note + " Gate minimum " + fmt(demo.gate_min_settled) +
      " settled; data class " + fmt(demo.data_class) + ". Local arithmetic is not account verification or profitability evidence.";
  }

  function renderChecks() {
    const selected = el("check-filter").value;
    const rows = selectByStatus(state.doc.checks, selected);
    const body = clear("checks-table").querySelector("tbody");
    rows.forEach((record) => {
      const row = document.createElement("tr");
      cell(row, record.id, "daa-hash");
      cell(row, ""); row.lastChild.appendChild(statusBadge(record.status));
      cell(row, record.severity); cell(row, record.title);
      const observed = make("td"); observed.appendChild(evidenceDetails(record.observed)); row.appendChild(observed);
      const action = make("td"); action.appendChild(make("div", "", record.expected)); action.appendChild(make("div", "daa-note", record.recommendation)); row.appendChild(action);
      sourceCell(row, record);
      body.appendChild(row);
    });
    el("check-count").textContent = rows.length + " of " + state.doc.checks.length + " checks";
  }

  function renderWorkflows() {
    const selected = el("workflow-filter").value;
    const rows = selectByStatus(state.doc.workflow_findings, selected);
    const body = clear("workflow-table").querySelector("tbody");
    rows.forEach((record) => {
      const row = document.createElement("tr");
      cell(row, record.workflow, "daa-hash"); cell(row, record.category);
      cell(row, ""); row.lastChild.appendChild(statusBadge(record.status));
      cell(row, record.severity);
      const evidence = make("td"); evidence.appendChild(evidenceDetails(record.observed));
      evidence.appendChild(make("div", "daa-note", record.recommendation)); row.appendChild(evidence);
      sourceCell(row, record); body.appendChild(row);
    });
    el("workflow-count").textContent = rows.length + " of " + state.doc.workflow_findings.length + " findings";
  }

  function renderBaseline() {
    const evidence = state.doc.test_evidence;
    const body = clear("baseline-table").querySelector("tbody");
    const row = document.createElement("tr");
    cell(row, evidence.command, "daa-hash"); cell(row, evidence.exit_code); cell(row, evidence.passed);
    cell(row, evidence.failed); cell(row, evidence.skipped); cell(row, evidence.subtests_passed);
    cell(row, evidence.source_commit, "daa-hash"); sourceCell(row, evidence);
    body.appendChild(row);
    const failures = clear("baseline-failures");
    (evidence.failures || []).forEach((failure) => {
      const box = make("div", "daa-card");
      box.appendChild(make("strong", "", failure.test || "Unnamed failed test"));
      box.appendChild(make("div", "daa-hash", "document " + fmt(failure.document_sha256) + " · actual " + fmt(failure.actual_sha256)));
      box.appendChild(link(evidence.source_url, "Open test source"));
      failures.appendChild(box);
    });
  }

  function renderInputs() {
    const query = el("input-filter").value.trim().toLowerCase();
    const rows = state.doc.inputs.filter((row) => !query || row.path.toLowerCase().includes(query));
    const body = clear("inputs-table").querySelector("tbody");
    rows.forEach((record) => {
      const row = document.createElement("tr");
      cell(row, record.path, "daa-hash"); cell(row, record.available); cell(row, record.bytes);
      cell(row, record.sha256, "daa-hash"); sourceCell(row, record); body.appendChild(row);
    });
    el("input-count").textContent = rows.length + " of " + state.doc.inputs.length + " inputs";
  }

  function renderQueue() {
    const list = clear("queue-list");
    const priority = { fail: 0, unverified: 1, review: 2, pass: 3 };
    const rows = state.doc.checks.filter((row) => row.status !== "pass" && (row.status === "fail" || row.severity === "high" || row.severity === "critical"))
      .sort((a, b) => (priority[a.status] - priority[b.status]) || a.id.localeCompare(b.id));
    rows.forEach((record) => {
      const item = document.createElement("li");
      item.appendChild(make("strong", "", record.id + ": "));
      item.appendChild(document.createTextNode(record.recommendation + " "));
      item.appendChild(link(record.source_url, "Review source"));
      list.appendChild(item);
    });
    if (!rows.length) list.appendChild(make("li", "", "No high-priority recommendation was generated."));
  }

  function renderQuestionsAndLimits() {
    const body = clear("questions-table").querySelector("tbody");
    state.doc.questions.forEach((record) => {
      const row = document.createElement("tr");
      cell(row, record.question); cell(row, record.known); cell(row, record.needed); cell(row, record.discovery);
      sourceCell(row, record); body.appendChild(row);
    });
    const limits = clear("limitations-list");
    state.doc.limitations.forEach((value) => limits.appendChild(make("li", "", value)));
    const references = clear("references-list");
    state.doc.official_references.forEach((record) => {
      const item = document.createElement("li");
      item.appendChild(link(record.url, record.name));
      item.appendChild(document.createTextNode(" — " + record.use));
      references.appendChild(item);
    });
  }

  function showError(message) {
    const box = el("audit-error");
    box.hidden = false;
    box.textContent = "Could not load data: " + message;
    el("audit-meta").textContent = "No audit values rendered.";
  }

  function render() {
    const problems = payloadProblems(state.doc);
    if (problems.length) {
      showError("payload validation failed — " + problems.slice(0, 4).join("; "));
      return;
    }
    el("audit-error").hidden = true;
    renderSummary();
    renderSurfaces();
    renderChecks();
    renderWorkflows();
    renderBaseline();
    renderInputs();
    renderQueue();
    renderQuestionsAndLimits();
  }

  function bindFilters() {
    if (state.bound) return;
    state.bound = true;
    el("check-filter").addEventListener("change", renderChecks);
    el("workflow-filter").addEventListener("change", renderWorkflows);
    el("input-filter").addEventListener("input", renderInputs);
  }

  async function load() {
    bindFilters();
    try {
      const response = await fetch("data/review_daa00cc7.json");
      if (!response.ok) throw new Error("HTTP " + response.status);
      state.doc = await response.json();
      render();
    } catch (error) {
      showError(error && error.message ? error.message : String(error));
    }
  }

  window.ReviewDAA = { payloadProblems, selectByStatus, validHttp, fmt };
  load();
})();
