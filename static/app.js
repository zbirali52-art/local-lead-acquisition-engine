/* Convertix Lead Engine — Vanilla JS SPA */

// Global error trap so a JS crash never leaves a blank page
window.onerror = function (msg, url, line) {
  console.error("JS ERROR:", msg, "at", url, line);
  toast("Client error: " + msg, "error");
  return true;
};
window.onunhandledrejection = function (ev) {
  console.error("UNHANDLED REJECTION:", ev.reason);
  toast("Client error: " + (ev.reason && ev.reason.message ? ev.reason.message : String(ev.reason)), "error");
};

const BASE = "";
let currentView = "dashboard";
let sse = null;
let selectedLeadIds = new Set();
let batchReview = { ids: [], subject: "", body: "", niche: "", city: "" };

// ---------- Helpers ----------
function toast(msg, type = "info") {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = `toast ${type === "error" ? "error" : ""}`;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 3000);
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function showView(name) {
  try {
    document.querySelectorAll(".view").forEach(v => {
      v.classList.remove("active");
      v.classList.add("hidden");
    });
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));

    let target = document.getElementById("view-" + name);
    if (!target) {
      console.error("View not found: view-" + name);
      toast("View not found: " + name, "error");
      name = "dashboard";
      target = document.getElementById("view-dashboard");
    }
    target.classList.remove("hidden");
    target.classList.add("active");
    const active = document.querySelector(`[data-view="${name}"]`);
    if (active) active.classList.add("active");
    currentView = name;
    document.getElementById("pageTitle").textContent = name.charAt(0).toUpperCase() + name.slice(1);

    if (name === "leads") { try { loadLeads(); } catch (e) { toast("Failed to load leads", "error"); } }
    if (name === "jobs")  { try { loadJobs(); }  catch (e) { toast("Failed to load jobs", "error"); } }
    if (name === "batches") { try { loadBatches(); } catch (e) { toast("Failed to load batches", "error"); } }
    if (name === "audit")   { try { loadAudit(); } catch (e) { toast("Failed to load audit", "error"); } }
    if (name === "settings"){ try { loadSettings(); } catch (e) { toast("Failed to load settings", "error"); } }
  } catch (e) {
    toast("View switch failed: " + (e.message || String(e)), "error");
    showView("dashboard");
  }
}

document.querySelectorAll(".nav-item").forEach(n => {
  n.addEventListener("click", e => {
    e.preventDefault();
    showView(n.dataset.view);
  });
});

// ---------- API ----------
async function api(path, opts = {}) {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json", ...opts.headers },
    ...opts,
  });
  if (!res.ok) throw new Error(`API ${res.status}`);
  return res.json();
}

// ---------- Health ----------
async function loadHealth() {
  try {
    const h = await api("/api/health");
    const pill = document.getElementById("healthText");
    const dot = document.querySelector("#healthPill .dot");
    pill.textContent = `Redis: n/a · Queue: ${h.queue_size} · DB: ${h.database}`;
    dot.className = "dot";
    document.getElementById("stats").innerHTML = `
      <div class="stat"><div class="val">${h.stats.leads || 0}</div><div class="lab">Leads</div></div>
      <div class="stat"><div class="val">${h.stats.scrape_jobs || 0}</div><div class="lab">Jobs</div></div>
      <div class="stat"><div class="val">${h.stats.email_batches || 0}</div><div class="lab">Batches</div></div>
      <div class="stat"><div class="val">${h.stats.email_sends || 0}</div><div class="lab">Emails Sent</div></div>
    `;
  } catch (e) {
    toast("Health check failed", "error");
  }
}
setInterval(loadHealth, 10000);
loadHealth();

// ---------- Niches ----------
async function loadNiches() {
  const { niches } = await api("/api/niches");
  const sel = document.getElementById("scrapeNiche");
  const fNiche = document.getElementById("fNiche");
  const toggles = document.getElementById("nicheToggles");
  sel.innerHTML = '<option value="">Select niche</option>';
  fNiche.innerHTML = '<option value="">All Niches</option>';
  toggles.innerHTML = "";
  for (const n of niches) {
    const o1 = document.createElement("option");
    o1.value = n.id; o1.textContent = `${n.label}${n.active ? "" : " (locked)"}`;
    o1.disabled = !n.active;
    sel.appendChild(o1);

    const o2 = document.createElement("option");
    o2.value = n.id; o2.textContent = n.label;
    fNiche.appendChild(o2);

    const row = document.createElement("div");
    row.className = "niche-row";
    row.innerHTML = `
      <span>${n.label}</span>
      <span class="badge ${n.active ? "badge-new" : "badge-locked"}">${n.active ? "ACTIVE" : "LOCKED"}</span>
      <span style="font-size:0.75rem;color:var(--text-muted)">${n.locked_msg || ""}</span>
    `;
    toggles.appendChild(row);
  }
}
loadNiches();

// ---------- Scrape Job ----------
let scrapeInFlight = false;

document.getElementById("formScrape").addEventListener("submit", async e => {
  e.preventDefault();
  if (scrapeInFlight) { toast("A scrape job is already running", "error"); return; }
  scrapeInFlight = true;
  const btn = document.getElementById("btnStartScrape");
  const origText = btn.textContent;
  btn.textContent = "Starting…";
  btn.disabled = true;

  const niche = document.getElementById("scrapeNiche").value;
  const city = document.getElementById("scrapeCity").value;
  const keyword = document.getElementById("scrapeKeyword").value;
  if (!niche || !city) {
    toast("Please select a niche and enter a city", "error");
    scrapeInFlight = false;
    btn.disabled = false;
    btn.textContent = origText;
    return;
  }

  try {
    const job = await api("/api/jobs/scrape", {
      method: "POST",
      body: JSON.stringify({ niche_id: niche, city, keyword }),
    });
    toast(`🚀 Scrape job started for ${city}... Finding leads!`);
    openSSE(job.job_id);
    // Automatically switch to the Leads view so user sees leads immediately
    setTimeout(() => {
      showView("leads");
      loadLeads();
      loadHealth();
    }, 2500);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    scrapeInFlight = false;
    btn.disabled = false;
    btn.textContent = origText;
  }
});

function openSSE(jobId) {
  if (sse) sse.close();
  const es = new EventSource(`${BASE}/api/jobs/${jobId}/stream`);
  sse = es;
  es.onmessage = ev => {
    try {
      const data = JSON.parse(ev.data);
      toast(`Job: ${data.message}`);
      if (data.event === "job_done") {
        es.close();
        sse = null;
        toast(`✅ Scrape complete: ${data.message}`);
        showView("leads");
        loadLeads();
        loadJobs();
        loadHealth();
      }
    } catch (e) {}
  };
  es.onerror = () => { es.close(); };
}

// ---------- Leads ----------
async function loadLeads() {
  const fNiche = document.getElementById("fNiche").value;
  const fCity = document.getElementById("fCity").value;
  const fStatus = document.getElementById("fStatus").value;
  const params = new URLSearchParams();
  if (fNiche) params.append("niche_id", fNiche);
  if (fCity) params.append("city", fCity);
  if (fStatus) params.append("status", fStatus);
  params.append("limit", "100");

  try {
    const { leads } = await api(`/api/leads?${params}`);
    const tbody = document.getElementById("tblLeadsBody");
    tbody.innerHTML = "";
    selectedLeadIds.clear();
    document.getElementById("chkSelectAll").checked = false;
    if (!leads || leads.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;padding:2.5rem;color:var(--text-muted)">No leads found yet. Use the <strong>Dashboard</strong> to run a scrape job for any city!</td></tr>';
      return;
    }
    for (const l of leads) {
      const tr = document.createElement("tr");
      const statusClass = `badge-${l.outreach_status || "new"}`;
      tr.innerHTML = `
        <td><input type="checkbox" class="chkLead" value="${l.id}"></td>
        <td><strong>${l.business_name}</strong>${l.owner_name ? `<br><span style="font-size:0.8rem;color:var(--text-muted)">${l.owner_name}</span>` : ""}</td>
        <td>${l.city || "—"}</td>
        <td>${l.google_rating !== null ? l.google_rating + "★" : "—"}</td>
        <td><span class="badge ${l.website_status === "has_website" ? "badge-new" : "badge-dead"}">${l.website_status || "none"}</span></td>
        <td><span class="badge ${statusClass}">${(l.outreach_status || "new").replace("_"," ")}</span></td>
        <td>
          <a href="${l.wa_deep_link || "#"}" target="_blank" class="btn btn-sm btn-outline" style="${!l.wa_deep_link ? "opacity:0.4" : ""}" title="WhatsApp">💬</a>
          <button class="btn btn-sm btn-outline" onclick="copyTrojan('${l.trojan_link || ""}')" title="Copy Trojan Link" ${!l.trojan_link ? "disabled" : ""}>🔗</button>
          <button class="btn btn-sm btn-outline" onclick="addToBatch('${l.id}')" title="Add to Batch">+</button>
        </td>
      `;
      tbody.appendChild(tr);
    }
  } catch (err) {
    toast("Failed to load leads", "error");
  }
}

document.getElementById("chkSelectAll").addEventListener("change", e => {
  const checked = e.target.checked;
  document.querySelectorAll(".chkLead").forEach(cb => { cb.checked = checked; if (checked) selectedLeadIds.add(cb.value); else selectedLeadIds.delete(cb.value); });
});
document.getElementById("tblLeadsBody").addEventListener("change", e => {
  if (e.target.classList.contains("chkLead")) {
    if (e.target.checked) selectedLeadIds.add(e.target.value);
    else selectedLeadIds.delete(e.target.value);
  }
});

document.getElementById("fNiche").addEventListener("change", loadLeads);
document.getElementById("fCity").addEventListener("input", loadLeads);
document.getElementById("fStatus").addEventListener("change", loadLeads);

// ---------- Jobs ----------
async function loadJobs() {
  try {
    const res = await api("/api/jobs?limit=50");
    const jobs = Array.isArray(res) ? res : (res.jobs || []);
    const tbody = document.getElementById("tblJobsBody");
    tbody.innerHTML = "";
    if (jobs.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:1.5rem;color:var(--text-muted)">No scrape jobs recorded yet.</td></tr>';
      return;
    }
    for (const j of jobs) {
      const dateStr = j.created_at ? j.created_at.replace("T", " ").substring(0, 19) : "—";
      tbody.innerHTML += `<tr>
        <td><code>${j.id}</code></td>
        <td>${j.niche_id}</td>
        <td>${j.city}</td>
        <td><span class="badge ${j.status === "done" ? "badge-new" : j.status === "running" ? "badge-warning" : "badge-dead"}">${j.status}</span></td>
        <td><strong>${j.leads_found}</strong> leads</td>
        <td>${dateStr}</td>
      </tr>`;
    }
  } catch (e) {
    console.error("loadJobs error:", e);
    toast("Failed to load jobs", "error");
  }
}

// ---------- Batches ----------
async function loadBatches() {
  try {
    const res = await api("/api/batches?limit=50");
    const batches = Array.isArray(res) ? res : (res.batches || []);
    const tbody = document.getElementById("tblBatchesBody");
    tbody.innerHTML = "";
    if (!batches.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:var(--text-muted);padding:30px">No email batches created yet. Select leads from the Leads tab to assemble an approval batch.</td></tr>';
      return;
    }
    for (const b of batches) {
      tbody.innerHTML += `<tr>
        <td><code>${escapeHtml(b.id)}</code></td>
        <td><span class="badge ${b.status === "approved" ? "badge-new" : b.status === "sent" ? "badge-email-sent" : "badge-dead"}">${escapeHtml(b.status)}</span></td>
        <td>${b.total_count}</td>
        <td>${b.sent_count}</td>
        <td><small>${escapeHtml(b.created_at || "")}</small></td>
        <td>
          <button class="btn btn-sm btn-outline" onclick="reviewBatch('${b.id}')" ${b.status !== "draft" ? "disabled" : ""}>Review</button>
        </td>
      </tr>`;
    }
  } catch (e) {
    console.error("loadBatches error:", e);
    toast("Failed to load batches", "error");
  }
}

function addToBatch(leadId) {
  selectedLeadIds.add(leadId);
  toast("Added to selection");
}

document.getElementById("btnCreateBatch").addEventListener("click", async () => {
  if (selectedLeadIds.size === 0) { toast("Select at least one lead", "error"); return; }
  const ids = Array.from(selectedLeadIds);
  // Fetch lead details for batch review
  const details = [];
  for (const id of ids) {
    try { details.push(await api(`/api/leads/${id}`)); } catch {}
  }
  batchReview = { ids, subject: "", body: "", niche: "", city: "", details };
  openBatchModal(details);
});

function openBatchModal(details) {
  const modal = document.getElementById("modalBatch");
  const tbody = document.getElementById("tblBatchReviewBody");
  const info = document.getElementById("batchInfo");
  const nicheSet = new Set(); const citySet = new Set();
  tbody.innerHTML = "";
  for (const d of details) {
    nicheSet.add(d.niche_id); citySet.add(d.city);
    const checked = selectedLeadIds.has(d.id) ? "checked" : "";
    tbody.innerHTML += `<tr>
      <td><input type="checkbox" class="chkBatch" value="${d.id}" ${checked} onchange="updateBatchSelection(this)"></td>
      <td>${d.business_name}</td>
      <td>${d.email || "<span style='color:var(--text-muted)'>no email</span>"}</td>
      <td><em>${(batchReview.subject || "We built a live demo for your business").slice(0, 40)}…</em></td>
    </tr>`;
  }
  info.innerHTML = `Reviewing <b>${details.length}</b> leads · <b>${Array.from(nicheSet).join(", ")}</b> · <b>${Array.from(citySet).join(", ")}</b>`;
  modal.classList.remove("hidden");
}

function closeBatchModal() {
  document.getElementById("modalBatch").classList.add("hidden");
}

function updateBatchSelection(cb) {
  if (cb.checked) selectedLeadIds.add(cb.value);
  else selectedLeadIds.delete(cb.value);
}

async function approveBatch() {
  const ids = Array.from(selectedLeadIds);
  if (ids.length === 0) { toast("No leads selected", "error"); return; }
  const subject = "We built a live demo for {business_name}";
  const body = `Hi {business_name} owner,\n\nWe built a custom live demo for your {city} business:\n{demo_url}\n\nOpen it on your phone and see how it looks.\n\n{wa_link}\n\n— Convertix`;
  try {
    const res = await api("/api/batches/create", {
      method: "POST", body: JSON.stringify({ lead_ids: ids, subject_tpl: subject, body_tpl: body }),
    });
    // Auto-approve flow: operator must confirm via modal. Here we just create draft.
    toast(`Batch ${res.batch_id} created (draft). Review and approve in Batches tab.`);
    closeBatchModal();
    selectedLeadIds.clear();
    loadBatches();
  } catch (err) { toast(err.message, "error"); }
}

async function reviewBatch(batchId) {
  const b = await api(`/api/batches/${batchId}`);
  // fetch lead details
  const ids = JSON.parse(b.lead_ids);
  const details = [];
  for (const id of ids) { try { details.push(await api(`/api/leads/${id}`)); } catch {} }
  batchReview = { ids, subject: b.subject_tpl, body: b.body_tpl, batch_id: batchId, details };
  openBatchModal(details);
  // show approve button only for draft
  document.getElementById("btnApproveBatch").onclick = async () => {
    try {
      await api(`/api/batches/${batchId}/approve`, { method: "POST", body: JSON.stringify({ approved_by: "operator" }) });
      toast("Batch approved — dispatch starting at 60s pacing");
      closeBatchModal();
      loadBatches();
    } catch (err) { toast(err.message, "error"); }
  };
}

async function rejectBatch() {
  toast("Reject not implemented in this build (draft remains)", "info");
  closeBatchModal();
}

function copyTrojan(link) {
  if (!link) return;
  navigator.clipboard.writeText(link).then(() => toast("Trojan link copied"));
}

// ---------- Export ----------
document.getElementById("btnExportLeads").addEventListener("click", async () => {
  try {
    const res = await fetch(`${BASE}/api/leads?limit=10000`);
    const { leads } = await res.json();
    const csv = ["Business,City,Rating,Email,WhatsApp,Website,Status\n"]
      .concat(leads.map(l => `${l.business_name},${l.city},${l.google_rating || ""},${l.email || ""},${l.whatsapp || ""},${l.website_url || ""},${l.outreach_status || ""}`).join("\n"))
      .join("");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "convertix_leads.csv"; a.click();
  } catch (e) { toast("Export failed", "error"); }
});

// ---------- Settings (placeholder) ----------
async function loadSettings() {
  // SMTP values stored in memory only; UI shows form but persists to localStorage for demo
  document.getElementById("smtpHost").value = localStorage.getItem("smtpHost") || "smtp.gmail.com";
  document.getElementById("smtpPort").value = localStorage.getItem("smtpPort") || "587";
  document.getElementById("smtpUser").value = localStorage.getItem("smtpUser") || "";
  document.getElementById("smtpPass").value = localStorage.getItem("smtpPass") || "";
  document.getElementById("smtpFrom").value = localStorage.getItem("smtpFrom") || "";
  document.getElementById("maxDaily").value = localStorage.getItem("maxDaily") || "50";
}
document.getElementById("formSmtp").addEventListener("submit", e => {
  e.preventDefault();
  const f = document.getElementById("formSmtp");
  localStorage.setItem("smtpHost", f.smtpHost.value);
  localStorage.setItem("smtpPort", f.smtpPort.value);
  localStorage.setItem("smtpUser", f.smtpUser.value);
  localStorage.setItem("smtpPass", f.smtpPass.value);
  localStorage.setItem("smtpFrom", f.smtpFrom.value);
  localStorage.setItem("maxDaily", f.maxDaily.value);
  toast("SMTP config saved locally (not in DB)");
});

// ---------- Audit ----------
async function loadAudit() {
  try {
    const res = await api("/api/audit?limit=50");
    const logs = Array.isArray(res) ? res : (res.audit || []);
    const tbody = document.getElementById("tblAuditBody");
    if (!logs.length) {
      tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:30px">No audit events recorded yet</td></tr>';
      return;
    }
    tbody.innerHTML = logs.map(a => `
      <tr>
        <td><code>${escapeHtml(a.created_at || "")}</code></td>
        <td><span class="badge badge-new">${escapeHtml(a.actor || "")}</span></td>
        <td><strong>${escapeHtml(a.action || "")}</strong></td>
        <td>${escapeHtml(a.target_type || "")}${a.target_id ? ` / ${escapeHtml(a.target_id)}` : ""}</td>
        <td><small style="color:var(--text-muted);word-break:break-all">${escapeHtml(a.payload || "")}</small></td>
      </tr>
    `).join("");
  } catch (e) {
    console.error("loadAudit error:", e);
    toast("Failed to load audit log", "error");
  }
}

// ---------- Init ----------
document.getElementById("btnRefresh").addEventListener("click", () => {
  loadHealth();
  loadLeads();
  loadJobs();
  loadBatches();
});

showView("dashboard");
