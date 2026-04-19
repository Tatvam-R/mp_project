const $ = (id) => document.getElementById(id);

const state = {
  jobId: null,
  pollTimer: null,
  publicationFields: [],
  sheetOptions: [],
};

function show(el, on) {
  el.classList.toggle("hidden", !on);
}

function setError(el, msg) {
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
  } else {
    el.hidden = false;
    el.textContent = msg;
  }
}

function stopPoll() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...opts.headers },
    ...opts,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = j.detail || (typeof j.detail === "string" ? j.detail : JSON.stringify(j));
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res;
}

function renderFieldOptions() {
  const container = $("field-options");
  container.innerHTML = "";
  for (const f of state.publicationFields) {
    const label = document.createElement("label");
    label.className = "checkbox";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = f.id;
    cb.checked = f.default !== false;
    label.appendChild(cb);
    label.appendChild(document.createTextNode(` ${f.label}`));
    container.appendChild(label);
  }
}

function renderSheetOptions() {
  const container = $("sheet-options");
  container.innerHTML = "";
  for (const s of state.sheetOptions) {
    const label = document.createElement("label");
    label.className = "checkbox";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.dataset.sheetId = s.id;
    cb.checked = s.default !== false;
    label.appendChild(cb);
    label.appendChild(document.createTextNode(` ${s.label}`));
    container.appendChild(label);
  }
}

function getSelectedFieldIds() {
  const boxes = $("field-options").querySelectorAll('input[type="checkbox"]:checked');
  return Array.from(boxes).map((b) => b.value);
}

function getSheetFlags() {
  const profile = $("sheet-options").querySelector('[data-sheet-id="profile"]');
  const summary = $("sheet-options").querySelector('[data-sheet-id="summary"]');
  return {
    include_profile_sheet: profile ? profile.checked : true,
    include_summary_sheet: summary ? summary.checked : true,
  };
}

function getYearExportPayload() {
  const mode = document.querySelector('input[name="year-mode"]:checked')?.value || "all";
  if (mode === "all") {
    return { year_from: null, year_to: null };
  }
  const yfRaw = $("year-from").value.trim();
  const ytRaw = $("year-to").value.trim();
  const present = $("year-to-present").checked;
  const year_from = yfRaw === "" ? null : parseInt(yfRaw, 10);
  const year_to = present ? null : ytRaw === "" ? null : parseInt(ytRaw, 10);
  if (yfRaw !== "" && Number.isNaN(year_from)) {
    throw new Error('"From year" must be a valid number.');
  }
  if (!present && ytRaw !== "" && Number.isNaN(year_to)) {
    throw new Error('"To year" must be a valid number.');
  }
  if (year_from === null && year_to === null) {
    throw new Error("For a custom range, set a start year, end year, or both.");
  }
  return { year_from, year_to };
}

document.querySelectorAll('input[name="year-mode"]').forEach((el) => {
  el.addEventListener("change", () => {
    const custom = document.querySelector('input[name="year-mode"]:checked')?.value === "custom";
    show($("year-custom"), custom);
  });
});

$("year-to-present").addEventListener("change", () => {
  const on = $("year-to-present").checked;
  $("year-to").disabled = on;
  if (on) $("year-to").value = "";
});

async function pollJob() {
  if (!state.jobId) return;
  try {
    const data = await api(`/api/jobs/${state.jobId}`);
    $("progress-message").textContent = data.message || data.status;

    if (data.status === "completed") {
      stopPoll();
      state.publicationFields = data.publication_fields || [];
      state.sheetOptions = data.sheet_options || [];
      $("export-summary").innerHTML = `Ready: <strong>${escapeHtml(data.researcher_name || "Researcher")}</strong> — ${data.publication_count ?? 0} publications.`;
      const h = data.year_range_hint;
      const yh = $("year-dataset-hint");
      if (h && h.min_year != null && h.max_year != null) {
        yh.textContent = `Years present in scraped data: ${h.min_year}–${h.max_year}.`;
      } else if (h && (h.min_year != null || h.max_year != null)) {
        yh.textContent = `Years in scraped data: ${h.min_year ?? "…"}–${h.max_year ?? "…"}.`;
      } else {
        yh.textContent = "";
      }
      renderSheetOptions();
      renderFieldOptions();
      show($("step-progress"), false);
      show($("step-export"), true);
    } else if (data.status === "failed") {
      stopPoll();
      show($("step-progress"), false);
      show($("step-form"), true);
      setError($("form-error"), data.error || "Build failed.");
    }
  } catch (e) {
    stopPoll();
    show($("step-progress"), false);
    show($("step-form"), true);
    setError($("form-error"), e.message || "Status check failed.");
  }
}

function escapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

$("btn-start").addEventListener("click", async () => {
  const url = $("scholar-url").value.trim();
  setError($("form-error"), null);
  if (!url) {
    setError($("form-error"), "Enter a Google Scholar URL or author ID.");
    return;
  }

  const limitRaw = $("pub-limit").value.trim();
  const publication_limit = limitRaw ? parseInt(limitRaw, 10) : null;
  if (publication_limit !== null && (Number.isNaN(publication_limit) || publication_limit < 1)) {
    setError($("form-error"), "Publication limit must be a positive number.");
    return;
  }

  const body = {
    scholar_url: url,
    publication_limit,
    use_proxy: $("use-proxy").checked,
    enrich_crossref: $("enrich-crossref").checked,
    enrich_scopus: $("enrich-scopus").checked,
    enrich_semantic_scholar: $("enrich-semantic").checked,
  };

  try {
    const created = await api("/api/jobs", { method: "POST", body: JSON.stringify(body) });
    state.jobId = created.job_id;
    show($("step-form"), false);
    show($("step-progress"), true);
    $("progress-message").textContent = "Starting…";
    pollJob();
    state.pollTimer = setInterval(pollJob, 2000);
  } catch (e) {
    setError($("form-error"), e.message || "Could not start job.");
  }
});

$("btn-download").addEventListener("click", async () => {
  setError($("export-error"), null);
  const publication_fields = getSelectedFieldIds();
  if (!publication_fields.length) {
    setError($("export-error"), "Select at least one publication column.");
    return;
  }
  const sheets = getSheetFlags();
  let years;
  try {
    years = getYearExportPayload();
  } catch (ye) {
    setError($("export-error"), ye.message || "Invalid year range.");
    return;
  }

  try {
    const res = await fetch(`/api/jobs/${state.jobId}/export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        publication_fields,
        include_profile_sheet: sheets.include_profile_sheet,
        include_summary_sheet: sheets.include_summary_sheet,
        year_from: years.year_from,
        year_to: years.year_to,
      }),
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const j = await res.json();
        detail = j.detail || detail;
      } catch {
        /* ignore */
      }
      throw new Error(detail);
    }
    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition");
    let fname = "bibliometric_profile.xlsx";
    const m = cd && cd.match(/filename="?([^";]+)"?/i);
    if (m) fname = m[1];
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = fname;
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (e) {
    setError($("export-error"), e.message || "Download failed.");
  }
});

$("btn-select-all").addEventListener("click", () => {
  $("field-options").querySelectorAll('input[type="checkbox"]').forEach((cb) => {
    cb.checked = true;
  });
});

$("btn-select-none").addEventListener("click", () => {
  $("field-options").querySelectorAll('input[type="checkbox"]').forEach((cb) => {
    cb.checked = false;
  });
});

$("btn-new").addEventListener("click", () => {
  stopPoll();
  state.jobId = null;
  state.publicationFields = [];
  state.sheetOptions = [];
  const allYears = document.querySelector('input[name="year-mode"][value="all"]');
  if (allYears) allYears.checked = true;
  $("year-from").value = "";
  $("year-to").value = "";
  $("year-to-present").checked = true;
  $("year-to").disabled = true;
  show($("year-custom"), false);
  $("year-dataset-hint").textContent = "";
  show($("step-export"), false);
  show($("step-progress"), false);
  show($("step-form"), true);
  setError($("form-error"), null);
  setError($("export-error"), null);
});
