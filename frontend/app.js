let charts = {};

const VIEW_TITLES = {
  dashboard: "Executive Compliance Dashboard",
  products: "Product Catalog Management",
  retailers: "Retailer & Listing Management",
  rules: "MAP Policy & Threshold Configuration",
  monitoring: "Live Price Collection & Logs",
  violations: "MAP Violation Center",
  alerts: "Alert & Notification Center",
  reports: "Compliance Analytics & Exports",
  settings: "System & Scheduler Settings",
};

function notify(msg, type = "info") {
  const el = document.getElementById("toastBanner");
  el.className = `alert alert-${type}`;
  el.textContent = msg;
  el.classList.remove("d-none");
  setTimeout(() => el.classList.add("d-none"), 4500);
}

function fmtINR(val) {
  return "₹" + Number(val || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function severityBadge(sev) {
  const map = { critical: "danger", moderate: "warning text-dark", minor: "info text-dark" };
  return `<span class="badge bg-${map[sev] || "secondary"}">${(sev || "").toUpperCase()}</span>`;
}

function switchView(viewName) {
  document.querySelectorAll(".view-section").forEach((s) => s.classList.remove("active"));
  document.getElementById(`view-${viewName}`).classList.add("active");

  document.querySelectorAll("#sidebarNav .nav-link").forEach((a) => {
    a.classList.toggle("active", a.dataset.view === viewName);
  });
  document.getElementById("pageTitle").textContent = VIEW_TITLES[viewName] || "PriceGuard";

  if (viewName === "dashboard") loadDashboard();
  if (viewName === "products") loadProducts();
  if (viewName === "retailers") loadRetailersAndLinks();
  if (viewName === "rules") loadRules();
  if (viewName === "monitoring") loadMonitoring();
  if (viewName === "violations") loadViolations();
  if (viewName === "alerts") loadAlerts();
  if (viewName === "reports") loadReports();
  if (viewName === "settings") loadScheduleStatus();
}

document.querySelectorAll("#sidebarNav .nav-link").forEach((link) => {
  link.addEventListener("click", () => switchView(link.dataset.view));
});

async function loadDashboard() {
  const res = await fetch("/api/analytics/dashboard");
  const data = await res.json();
  const k = data.kpis;

  document.getElementById("navViolationBadge").textContent = k.active_violations;

  document.getElementById("kpiRow").innerHTML = `
    <div class="col-md-3">
      <div class="card kpi-card p-3">
        <small class="text-muted fw-semibold">Monitored Products</small>
        <h3 class="fw-bold mt-1 mb-0">${k.total_monitored_products}</h3>
        <small class="text-success">${k.compliant_products} Compliant</small>
      </div>
    </div>
    <div class="col-md-3">
      <div class="card kpi-card p-3">
        <small class="text-muted fw-semibold">Monitored Retailers</small>
        <h3 class="fw-bold mt-1 mb-0">${k.total_monitored_retailers}</h3>
        <small class="text-muted">${k.total_tracked_listings} Active Listings</small>
      </div>
    </div>
    <div class="col-md-3">
      <div class="card kpi-card p-3">
        <small class="text-muted fw-semibold">Active MAP Violations</small>
        <h3 class="fw-bold text-danger mt-1 mb-0">${k.active_violations}</h3>
        <small class="text-muted">${k.total_historical_violations} Total Historical</small>
      </div>
    </div>
    <div class="col-md-3">
      <div class="card kpi-card p-3">
        <small class="text-muted fw-semibold">Catalog Violation Rate</small>
        <h3 class="fw-bold text-warning mt-1 mb-0">${k.violation_rate_pct}%</h3>
        <small class="text-muted">Products Below MAP</small>
      </div>
    </div>
  `;

  document.getElementById("recentViolationsBody").innerHTML = data.recent_violations
    .map(
      (v) => `
      <tr>
        <td><div class="fw-semibold">${v.product_name}</div><small class="text-muted">${v.sku}</small></td>
        <td>${v.retailer_name}</td>
        <td>${fmtINR(v.map_price)}</td>
        <td class="text-danger fw-semibold">${fmtINR(v.advertised_price)}</td>
        <td>-${v.violation_percentage}%</td>
        <td>${severityBadge(v.severity)}</td>
      </tr>`
    )
    .join("");

  renderCharts(data);
  loadAlertsCount();
}

function renderCharts(data) {
  Object.values(charts).forEach((c) => c.destroy());

  charts.price = new Chart(document.getElementById("priceComparisonChart"), {
    type: "bar",
    data: {
      labels: data.price_comparison.map((p) => p.sku),
      datasets: [
        {
          label: "MAP Price (₹)",
          data: data.price_comparison.map((p) => p.map_price),
          backgroundColor: "#2563eb",
        },
        {
          label: "Lowest Advertised Price (₹)",
          data: data.price_comparison.map((p) => p.lowest_advertised_price),
          backgroundColor: "#f97316",
        },
      ],
    },
    options: { responsive: true },
  });

  charts.retailers = new Chart(document.getElementById("retailerViolationsChart"), {
    type: "doughnut",
    data: {
      labels: data.top_violating_retailers.map((r) => r.retailer),
      datasets: [
        {
          data: data.top_violating_retailers.map((r) => r.violations),
          backgroundColor: ["#ef4444", "#f59e0b", "#3b82f6", "#10b981"],
        },
      ],
    },
    options: { responsive: true },
  });

  charts.trends = new Chart(document.getElementById("violationTrendChart"), {
    type: "line",
    data: {
      labels: data.violation_trends.map((t) => t.date),
      datasets: [
        {
          label: "Violations Detected",
          data: data.violation_trends.map((t) => t.count),
          borderColor: "#dc2626",
          backgroundColor: "rgba(220, 38, 38, 0.15)",
          fill: true,
          tension: 0.3,
        },
      ],
    },
    options: { responsive: true },
  });
}

async function loadProducts() {
  const search = document.getElementById("productSearchInput").value;
  const category = document.getElementById("productCategoryFilter").value;
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (category) params.set("category", category);

  const res = await fetch(`/api/products?${params.toString()}`);
  const data = await res.json();
  document.getElementById("productsTableBody").innerHTML = data.items
    .map(
      (p) => `
      <tr>
        <td class="fw-semibold">${p.sku}</td>
        <td>${p.name}</td>
        <td>${p.brand}</td>
        <td>${p.category}</td>
        <td class="fw-bold">${fmtINR(p.map_price)}</td>
        <td><span class="badge bg-${p.is_active ? "success" : "secondary"}">${p.is_active ? "Active" : "Inactive"}</span></td>
        <td>
          <button class="btn btn-sm btn-outline-danger" onclick="deleteProduct(${p.id})"><i class="bi bi-trash"></i></button>
        </td>
      </tr>`
    )
    .join("");
}

document.getElementById("createProductForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  payload.map_price = parseFloat(payload.map_price);

  const res = await fetch("/api/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    bootstrap.Modal.getInstance(document.getElementById("productModal")).hide();
    e.target.reset();
    notify("Product added to catalog.", "success");
    loadProducts();
  } else {
    const err = await res.json();
    notify(err.detail || "Failed to create product", "danger");
  }
});

async function deleteProduct(id) {
  await fetch(`/api/products/${id}`, { method: "DELETE" });
  notify("Product deleted.", "warning");
  loadProducts();
}

document.getElementById("catalogImportFile").addEventListener("change", async (e) => {
  if (!e.target.files.length) return;
  const fd = new FormData();
  fd.append("file", e.target.files[0]);
  const res = await fetch("/api/products/import", { method: "POST", body: fd });
  const data = await res.json();
  notify(`Import complete: ${data.created} created, ${data.updated} updated.`, "success");
  loadProducts();
});

async function loadRetailersAndLinks() {
  const [retRes, assocRes, prodRes] = await Promise.all([
    fetch("/api/retailers"),
    fetch("/api/retailers/associations"),
    fetch("/api/products?page_size=200"),
  ]);
  const retailers = await retRes.json();
  const assocs = await assocRes.json();
  const products = (await prodRes.json()).items;

  document.getElementById("assocProductSelect").innerHTML = products
    .map((p) => `<option value="${p.id}">${p.sku} — ${p.name}</option>`)
    .join("");
  document.getElementById("assocRetailerSelect").innerHTML = retailers
    .map((r) => `<option value="${r.id}">${r.name}</option>`)
    .join("");

  document.getElementById("retailersTableBody").innerHTML = retailers
    .map(
      (r) => `
      <tr>
        <td class="fw-semibold">${r.name}</td>
        <td class="small text-muted">${r.base_url}</td>
        <td><code>${r.price_selector || ""}</code></td>
        <td><span class="badge bg-${r.monitoring_status === "active" ? "success" : "secondary"}">${r.monitoring_status}</span></td>
      </tr>`
    )
    .join("");

  document.getElementById("associationsTableBody").innerHTML = assocs
    .map(
      (a) => `
      <tr>
        <td><div class="fw-semibold">${a.product_name}</div><small class="text-muted">${a.retailer_sku}</small></td>
        <td>${a.retailer_name}</td>
        <td>${fmtINR(a.map_price)}</td>
        <td>${a.latest_price ? fmtINR(a.latest_price) : "—"}</td>
        <td><span class="badge badge-origin-${a.latest_origin === "sample_seed" ? "seed" : "fixture"}">${a.latest_origin || "none"}</span></td>
        <td><span class="badge bg-${a.compliance_status === "violation" ? "danger" : "success"}">${a.compliance_status}</span></td>
      </tr>`
    )
    .join("");
}

document.getElementById("retailerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = Object.fromEntries(new FormData(e.target).entries());
  const res = await fetch("/api/retailers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    e.target.reset();
    notify("Retailer registered.", "success");
    loadRetailersAndLinks();
  }
});

document.getElementById("associationForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = Object.fromEntries(new FormData(e.target).entries());
  payload.product_id = parseInt(payload.product_id, 10);
  payload.retailer_id = parseInt(payload.retailer_id, 10);
  if (!payload.fixture_file) payload.fixture_file = null;

  const res = await fetch("/api/retailers/associations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    e.target.reset();
    notify("Retailer-product mapping created.", "success");
    loadRetailersAndLinks();
  } else {
    const err = await res.json();
    notify(err.detail || "Mapping error", "danger");
  }
});

async function loadRules() {
  const res = await fetch("/api/rules");
  const rules = await res.json();
  document.getElementById("rulesTableBody").innerHTML = rules
    .map(
      (r) => `
      <tr>
        <td class="fw-semibold">${r.name}</td>
        <td>${r.brand || r.category || "Global Default"}</td>
        <td>${r.grace_percentage}%</td>
        <td>Mod: ${r.minor_threshold_pct}% / Crit: ${r.major_threshold_pct}%</td>
        <td>${r.stale_after_hours}h</td>
        <td><button class="btn btn-sm btn-outline-danger" onclick="deleteRule(${r.id})">Delete</button></td>
      </tr>`
    )
    .join("");
}

document.getElementById("ruleForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = Object.fromEntries(new FormData(e.target).entries());
  payload.grace_percentage = parseFloat(payload.grace_percentage);
  payload.minor_threshold_pct = parseFloat(payload.minor_threshold_pct);
  payload.major_threshold_pct = parseFloat(payload.major_threshold_pct);
  payload.stale_after_hours = parseInt(payload.stale_after_hours, 10);
  if (!payload.brand) payload.brand = null;

  await fetch("/api/rules", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  e.target.reset();
  notify("MAP Rule saved.", "success");
  loadRules();
});

async function deleteRule(id) {
  await fetch(`/api/rules/${id}`, { method: "DELETE" });
  loadRules();
}

async function triggerScan() {
  notify("Running concurrent price extraction & MAP violation comparison...", "info");
  const res = await fetch("/api/monitoring/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_detection: true }),
  });
  const data = await res.json();
  notify(
    `Scan #${data.job_id} completed: ${data.succeeded_count}/${data.total_targets} prices extracted, ${data.violations_detected} violations active.`,
    "success"
  );
  loadDashboard();
  if (document.getElementById("view-monitoring").classList.contains("active")) {
    loadMonitoring();
  }
}

document.getElementById("btnRunGlobalScan").addEventListener("click", triggerScan);

async function loadMonitoring() {
  const [pricesRes, logsRes] = await Promise.all([
    fetch("/api/monitoring/prices"),
    fetch("/api/monitoring/logs"),
  ]);
  const prices = await pricesRes.json();
  const logData = await logsRes.json();

  document.getElementById("priceRecordsTableBody").innerHTML = prices
    .map(
      (p) => `
      <tr>
        <td><div class="fw-semibold">${p.product_name}</div><small class="text-muted">${p.product_sku}</small></td>
        <td>${p.retailer_name}</td>
        <td>${fmtINR(p.map_price)}</td>
        <td class="fw-bold ${p.advertised_price < p.map_price ? "text-danger" : "text-success"}">${fmtINR(p.advertised_price)}</td>
        <td>${p.availability}</td>
        <td><span class="badge badge-origin-${p.data_origin === "sample_seed" ? "seed" : "fixture"}">${p.data_origin}</span></td>
        <td class="small">${new Date(p.extracted_at).toLocaleString()}</td>
      </tr>`
    )
    .join("");

  document.getElementById("scrapingLogsTableBody").innerHTML = logData.logs
    .map(
      (l) => `
      <tr>
        <td>#${l.job_id || "-"}</td>
        <td class="small">${l.source_url}</td>
        <td>${l.http_status || "—"}</td>
        <td><span class="badge bg-${l.status === "success" ? "success" : "danger"}">${l.status}</span></td>
        <td>${l.raw_price_text || "—"}</td>
        <td>${l.duration_ms} ms</td>
        <td class="small text-muted">${l.error_message || "OK"}</td>
      </tr>`
    )
    .join("");
}

async function loadViolations() {
  const sev = document.getElementById("filterViolationSeverity").value;
  const st = document.getElementById("filterViolationStatus").value;
  const params = new URLSearchParams();
  if (sev) params.set("severity", sev);
  if (st) params.set("status_filter", st);

  const res = await fetch(`/api/violations?${params.toString()}`);
  const rows = await res.json();

  document.getElementById("violationsTableBody").innerHTML = rows
    .map(
      (v) => `
      <tr>
        <td>#${v.id}</td>
        <td><div class="fw-semibold">${v.product_name}</div><small class="text-muted">${v.product_sku}</small></td>
        <td>${v.retailer_name}</td>
        <td>${fmtINR(v.map_price)}</td>
        <td class="text-danger fw-bold">${fmtINR(v.advertised_price)}</td>
        <td class="text-danger">-${fmtINR(v.price_difference)}</td>
        <td class="fw-bold">${v.violation_percentage}%</td>
        <td>${severityBadge(v.severity)}</td>
        <td><span class="badge bg-secondary">${v.status}</span></td>
        <td>
          <button class="btn btn-sm btn-outline-primary" onclick="openReviewModal(${v.id})">Review</button>
        </td>
      </tr>`
    )
    .join("");
}

function openReviewModal(id) {
  document.getElementById("reviewViolationId").value = id;
  new bootstrap.Modal(document.getElementById("reviewModal")).show();
}

document.getElementById("violationReviewForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("reviewViolationId").value;
  const payload = Object.fromEntries(new FormData(e.target).entries());
  await fetch(`/api/violations/${id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  bootstrap.Modal.getInstance(document.getElementById("reviewModal")).hide();
  notify("Violation investigation recorded.", "success");
  loadViolations();
});

async function loadAlertsCount() {
  const res = await fetch("/api/alerts?unread_only=true");
  const alerts = await res.json();
  document.getElementById("navAlertBadge").textContent = alerts.length;
}

async function loadAlerts() {
  const res = await fetch("/api/alerts");
  const alerts = await res.json();
  document.getElementById("alertsListContainer").innerHTML = alerts
    .map(
      (a) => `
      <div class="list-group-item d-flex justify-content-between align-items-start ${a.is_read ? "" : "list-group-item-warning"}">
        <div>
          <div class="fw-bold">${a.title}</div>
          <div class="small">${a.message}</div>
          <small class="text-muted">${new Date(a.created_at).toLocaleString()} • Channel: ${a.channel}</small>
        </div>
        ${!a.is_read ? `<button class="btn btn-sm btn-outline-dark" onclick="markAlertRead(${a.id})">Acknowledge</button>` : `<span class="badge bg-light text-dark">Read</span>`}
      </div>`
    )
    .join("");
}

async function markAlertRead(id) {
  await fetch(`/api/alerts/${id}/read`, { method: "POST" });
  loadAlerts();
  loadAlertsCount();
}

async function markAllAlertsRead() {
  await fetch("/api/alerts/read-all", { method: "POST" });
  loadAlerts();
  loadAlertsCount();
}

async function loadReports() {
  const res = await fetch("/api/reports/compliance");
  const r = await res.json();

  document.getElementById("reportMetricsRow").innerHTML = `
    <div class="col-md-3"><div class="p-3 bg-light rounded"><strong>Total Violations:</strong> ${r.total_violations}</div></div>
    <div class="col-md-3"><div class="p-3 bg-light rounded"><strong>Mean Drop %:</strong> ${r.mean_violation_pct}%</div></div>
    <div class="col-md-3"><div class="p-3 bg-light rounded"><strong>Median Drop %:</strong> ${r.median_violation_pct}%</div></div>
    <div class="col-md-3"><div class="p-3 bg-light rounded"><strong>Max Erosion:</strong> ${fmtINR(r.max_price_drop)}</div></div>
  `;

  document.getElementById("reportRetailerBody").innerHTML = r.by_retailer
    .map(
      (row) => `
      <tr>
        <td class="fw-semibold">${row.retailer}</td>
        <td>${row.violation_count}</td>
        <td>${row.avg_violation_pct}%</td>
        <td class="text-danger fw-bold">${fmtINR(row.total_price_erosion)}</td>
      </tr>`
    )
    .join("");
}

async function loadScheduleStatus() {
  const res = await fetch("/api/monitoring/schedule");
  const s = await res.json();
  document.getElementById("scheduleStatusText").textContent =
    `Scheduler status: ${s.is_running ? `Active (every ${s.interval_minutes} min)` : "Inactive"}`;
}

async function updateSchedule(enabled) {
  const interval = parseInt(document.getElementById("scheduleIntervalInput").value, 10) || 60;
  const res = await fetch("/api/monitoring/schedule", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled, interval_minutes: interval }),
  });
  const s = await res.json();
  notify(s.is_running ? "Background scheduler started." : "Background scheduler paused.", "info");
  loadScheduleStatus();
}

loadDashboard();