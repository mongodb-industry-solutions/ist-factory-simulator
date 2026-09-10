let currentOrderId = null;
let currentScadaUrl = null;
let productionUnitsData = [];

function apiUrl(path) {
  return path;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatTimestamp(value) {
  if (!value) {
    return "N/A";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }
  return date.toLocaleString();
}

function formatCycleTime(value) {
  const seconds = Number(value);
  if (!Number.isFinite(seconds)) {
    return "N/A";
  }
  return `${seconds.toFixed(1)}s`;
}

let isCreatingOrder = false;

async function createOrder() {
  if (isCreatingOrder) {
    return;
  }

  const product_id = document.getElementById("product_id").value;
  const quantity = parseInt(document.getElementById("quantity").value, 10);
  const customer = document.getElementById("customer").value;
  const customer_po = document.getElementById("customer_po").value;
  const delivery_date = document.getElementById("delivery_date").value;

  const button = document.getElementById("startSimulatorBtn");
  const originalLabel = button ? button.innerHTML : "";

  isCreatingOrder = true;
  if (button) {
    button.disabled = true;
    button.classList.add("btn-loading");
    button.innerHTML = '<span class="btn-spinner"></span>Starting Simulator…';
  }
  document.getElementById("createOutput").textContent =
    "Creating order… this can take a few seconds while the ERP sales order is created.";

  try {
    const response = await fetch(apiUrl("/api/orders/create"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        product_id,
        quantity,
        customer,
        customer_po,
        delivery_date,
      }),
    });
    const data = await response.json();
    document.getElementById("createOutput").textContent = JSON.stringify(data, null, 2);

    if (data.order_id) {
      currentOrderId = data.order_id;
      currentScadaUrl = data.scada_url || data.scada_path || null;
      updateCurrentOrderUI();
      listOrders();
      setTimeout(setThresholds, 500);
    }
  } catch (error) {
    document.getElementById("createOutput").textContent = "Error: " + error;
  } finally {
    isCreatingOrder = false;
    if (button) {
      button.disabled = false;
      button.classList.remove("btn-loading");
      button.innerHTML = originalLabel;
    }
  }
}

function updateCurrentOrderUI() {
  const infoDiv = document.getElementById("currentOrderInfo");
  if (currentOrderId) {
    infoDiv.classList.remove("hidden");
    document.getElementById("currentOrderId").textContent = currentOrderId;
    const scadaUrl = currentScadaUrl || "";
    const link = document.getElementById("currentScadaUrl");
    link.href = scadaUrl;
    link.textContent = scadaUrl;
  } else {
    infoDiv.classList.add("hidden");
  }
}

async function stopCurrentOrder() {
  if (!currentOrderId) {
    alert("No active order");
    return;
  }
  if (!confirm("Stop simulator for order " + currentOrderId + "?")) {
    return;
  }
  await stopOrder(currentOrderId);
  currentOrderId = null;
  currentScadaUrl = null;
  updateCurrentOrderUI();
}

async function listOrders() {
  try {
    const response = await fetch(apiUrl("/api/orders"));
    const data = await response.json();

    let html = "";
    if (data.active_orders && data.active_orders.length > 0) {
      data.active_orders.forEach((order) => {
        const isCurrentOrder = order.order_id === currentOrderId;
        const scadaUrl = order.scada_url || order.scada_path || "";
        html += `
          <div class="container-card running ${isCurrentOrder ? "current-order-card" : ""}">
            <strong>Order ID:</strong> ${order.order_id} ${isCurrentOrder ? "(Your Order)" : ""}<br>
            <strong>Customer:</strong> ${order.customer || "N/A"} | <strong>Sales Order:</strong> ${order.sales_order || "N/A"}<br>
            <strong>SCADA URL:</strong> <a href="${scadaUrl}" target="_blank">${scadaUrl}</a><br>
            <button class="btn-danger stop" onclick="stopOrder('${order.order_id}')">Stop Order</button>
          </div>
        `;
      });
    } else {
      html = "<p>No active orders</p>";
    }

    document.getElementById("ordersList").innerHTML = html;
  } catch (error) {
    document.getElementById("ordersList").innerHTML = "Error: " + error;
  }
}

async function loadProductionUnits() {
  const target = document.getElementById("productionUnitsList");
  if (!target) {
    return;
  }

  try {
    const response = await fetch(apiUrl("/api/production-units?limit=8"));
    const data = await response.json();

    let html = "";
    if (data.production_units && data.production_units.length > 0) {
      productionUnitsData = data.production_units;
      data.production_units.forEach((unit, idx) => {
        const order = unit.order || {};
        const status = unit.final_status === "pass" ? "Pass" : "Fail";
        const statusClass = unit.final_status === "pass" ? "status-pass" : "status-fail";
        const processCount = Object.keys(unit.process || {}).length;
        html += `
          <div class="container-card production-unit-card">
            <div class="card-header">
              <strong>Order ${escapeHtml(unit.order_id || "N/A")} · Batch ${escapeHtml(unit.batch_id || "N/A")}</strong>
              <div class="card-header-actions">
                <button class="btn-json" onclick="showUnitJson(${idx})" title="View raw JSON">{ }</button>
                <span class="status-pill ${statusClass}">${status}</span>
              </div>
            </div>
            <div class="card-meta">Completed ${escapeHtml(formatTimestamp(unit.completed_at))}</div>
            <div><strong>Customer:</strong> ${escapeHtml(order.customer || "N/A")} | <strong>Sales Order:</strong> ${escapeHtml(order.sales_order || "N/A")}</div>
            <div><strong>Cycle Time:</strong> ${escapeHtml(formatCycleTime(unit.cycle_time_sec))} | <strong>Cells:</strong> ${escapeHtml((unit.cells || []).length)} | <strong>Process Steps:</strong> ${escapeHtml(processCount)}</div>
          </div>
        `;
      });
    } else {
      html = '<div class="empty-state">No production units yet. Complete a pack EOL test to see finished units here.</div>';
    }

    target.innerHTML = html;
  } catch (error) {
    target.innerHTML = "Error: " + error;
  }
}

async function stopOrder(order_id) {
  try {
    const response = await fetch(apiUrl("/api/orders/stop"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ order_id }),
    });
    const data = await response.json();
    console.log("Order stopped:", data);
    if (order_id === currentOrderId) {
      currentOrderId = null;
      currentScadaUrl = null;
      updateCurrentOrderUI();
    }
    listOrders();
  } catch (error) {
    alert("Error: " + error);
  }
}

async function setThresholds() {
  if (!currentOrderId) {
    alert("Please start simulator first");
    return;
  }

  const tempThreshold = parseInt(document.getElementById("tempThreshold").value, 10);
  const vibrationThreshold = parseInt(document.getElementById("vibrationThreshold").value, 10);

  try {
    const response = await fetch(apiUrl("/api/machines/laser-welding/thresholds"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        order_id: currentOrderId,
        temperature_threshold: tempThreshold,
        vibration_threshold: vibrationThreshold,
      }),
    });
    const data = await response.json();
    document.getElementById("metricsOutput").textContent = "Thresholds set: " + JSON.stringify(data, null, 2);
  } catch (error) {
    document.getElementById("metricsOutput").textContent = "Error: " + error;
  }
}

function updateSliderValue(type) {
  if (type === "temp") {
    const value = document.getElementById("tempSlider").value;
    document.getElementById("tempValue").textContent = value;
  } else {
    const value = document.getElementById("vibrationSlider").value;
    document.getElementById("vibrationValue").textContent = value;
  }
}

function commitSliderValue(type) {
  updateSliderValue(type);
  sendMetrics();
}

async function sendMetrics() {
  if (!currentOrderId) {
    return;
  }

  const temperature = parseInt(document.getElementById("tempSlider").value, 10);
  const vibration = parseInt(document.getElementById("vibrationSlider").value, 10);
  const tempThreshold = parseInt(document.getElementById("tempThreshold").value, 10);
  const vibrationThreshold = parseInt(document.getElementById("vibrationThreshold").value, 10);

  try {
    const response = await fetch(apiUrl("/api/machines/laser-welding/metrics"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        order_id: currentOrderId,
        temperature,
        vibration,
      }),
    });
    const data = await response.json();

    updateStatusIndicator("tempStatus", data.temperature, tempThreshold);
    updateStatusIndicator("vibrationStatus", data.vibration, vibrationThreshold);

    let output = `Temperature: ${data.temperature} C (setpoint: ${temperature} C, threshold: ${tempThreshold} C)\n`;
    output += `Vibration: ${data.vibration} mm/s (setpoint: ${vibration} mm/s, threshold: ${vibrationThreshold} mm/s)\n\n`;

    if (data.alerts_generated && data.alerts_generated.length > 0) {
      output += "ALERTS GENERATED: " + data.alerts_generated.join(", ");
      loadAlerts();
    } else {
      output += "No new alerts";
    }

    document.getElementById("metricsOutput").textContent = output;
  } catch (error) {
    document.getElementById("metricsOutput").textContent = "Error: " + error;
  }
}

function updateStatusIndicator(elementId, value, threshold) {
  const indicator = document.getElementById(elementId);
  indicator.className = "status-indicator ";
  if (value > threshold * 1.5) {
    indicator.className += "status-critical";
  } else if (value > threshold) {
    indicator.className += "status-warning";
  } else {
    indicator.className += "status-ok";
  }
}

async function loadAlerts() {
  if (!currentOrderId) {
    document.getElementById("alertsList").innerHTML = "<p>Start simulator to see alerts</p>";
    return;
  }

  try {
    const response = await fetch(apiUrl("/api/alerts?order_id=" + encodeURIComponent(currentOrderId)));
    const data = await response.json();

    let html = "";
    if (data.alerts && data.alerts.length > 0) {
      data.alerts.forEach((alert) => {
        const severityClass = alert.severity === "critical" ? "alert-critical" : "alert-warning";
        html += `
          <div class="alert ${severityClass}">
            <strong>${alert.metric.toUpperCase()}</strong> - ${alert.severity.toUpperCase()}<br>
            Value: ${alert.value} | Threshold: ${alert.threshold}<br>
            <small>${alert.timestamp}</small>
          </div>
        `;
      });
    } else {
      html = '<div class="alert alert-info">No alerts</div>';
    }

    document.getElementById("alertsList").innerHTML = html;
  } catch (error) {
    document.getElementById("alertsList").innerHTML = "Error: " + error;
  }
}

async function loadMachineEvents() {
  if (!currentOrderId) {
    document.getElementById("eventsOutput").textContent = "Start simulator first";
    return;
  }

  const station = document.getElementById("station_name").value;
  let url = "/api/machines/events?order_id=" + encodeURIComponent(currentOrderId);
  if (station) {
    url += "&station=" + encodeURIComponent(station);
  }

  try {
    const response = await fetch(apiUrl(url));
    const data = await response.json();

    if (data.events && data.events.length > 0) {
      let output = `Found ${data.count} events:\n\n`;
      data.events.forEach((event) => {
        output += `[${event.station}] Batch ${event.batch_id}\n`;
        output += `  Timestamp: ${event.ts}\n`;
        output += `  Metrics: ${JSON.stringify(event.metrics)}\n\n`;
      });
      document.getElementById("eventsOutput").textContent = output;
    } else {
      document.getElementById("eventsOutput").textContent = "No events found";
    }
  } catch (error) {
    document.getElementById("eventsOutput").textContent = "Error: " + error;
  }
}

function openJsonModal(title, payload) {
  const existing = document.getElementById("jsonModal");
  if (existing) existing.remove();

  const overlay = document.createElement("div");
  overlay.id = "jsonModal";
  overlay.className = "modal-overlay";
  overlay.innerHTML = `
    <div class="modal-content">
      <div class="modal-header">
        <strong>${escapeHtml(title)}</strong>
        <button class="btn-default modal-close" onclick="closeJsonModal()">&times;</button>
      </div>
      <pre class="modal-body">${escapeHtml(JSON.stringify(payload, null, 2))}</pre>
    </div>
  `;
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) closeJsonModal();
  });
  document.body.appendChild(overlay);
}

function showUnitJson(index) {
  const unit = productionUnitsData[index];
  if (!unit) return;
  openJsonModal("Production Unit JSON", unit);
}

function showPipelineModal(key) {
  const pipeline = metricsPipelines[key];
  if (!pipeline) {
    openJsonModal("Aggregation Pipeline", { info: "Pipeline not loaded yet. Refresh analytics and try again." });
    return;
  }
  openJsonModal(`Aggregation Pipeline - db.${metricsPipelines.collection || "production_units"}.aggregate()`, pipeline);
}

function closeJsonModal() {
  const modal = document.getElementById("jsonModal");
  if (modal) modal.remove();
}

function setDefaultDeliveryDate() {
  const input = document.getElementById("delivery_date");
  if (input && !input.value) {
    const now = new Date();
    const offsetMs = now.getTimezoneOffset() * 60000;
    input.value = new Date(now - offsetMs).toISOString().slice(0, 10);
  }
}

const metricsCharts = {};
let metricsPipelines = {};

function chartBaseOptions(showLegend) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    // Animations are disabled so the 3s auto-refresh updates data in place
    // instead of re-animating (no spinning doughnuts / growing bars each tick).
    animation: false,
    animations: { colors: false, x: false, y: false },
    transitions: { active: { animation: { duration: 0 } } },
    plugins: { legend: { display: !!showLegend, position: "bottom" } },
  };
}

function shortTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value ?? "");
  }
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function upsertChart(canvasId, config) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) {
    return;
  }
  const existing = metricsCharts[canvasId];
  if (existing) {
    existing.data = config.data;
    existing.update("none");
  } else {
    metricsCharts[canvasId] = new Chart(canvas, config);
  }
}

async function loadMetrics() {
  if (typeof Chart === "undefined") {
    return;
  }

  try {
    const response = await fetch(apiUrl("/api/metrics/overview?limit=100"));
    const data = await response.json();

    metricsPipelines = data.pipelines || {};

    const kpis = data.kpis || {};
    document.getElementById("kpiTotalUnits").textContent = kpis.total_units ?? 0;
    document.getElementById("kpiYield").textContent = `${kpis.first_pass_yield ?? 0}%`;
    document.getElementById("kpiCycle").textContent = `${kpis.avg_cycle_time_sec ?? 0}s`;
    document.getElementById("kpiActiveOrders").textContent = kpis.active_orders ?? 0;
    document.getElementById("kpiAlerts").textContent = kpis.open_alerts ?? 0;

    const throughput = data.throughput || [];
    upsertChart("throughputChart", {
      type: "bar",
      data: {
        labels: throughput.map((point) => shortTime(point.bucket)),
        datasets: [{ label: "Units", data: throughput.map((point) => point.count), backgroundColor: "#00684a" }],
      },
      options: chartBaseOptions(false),
    });

    const yieldData = data.yield || { pass: 0, fail: 0 };
    upsertChart("yieldChart", {
      type: "doughnut",
      data: {
        labels: ["Pass", "Fail"],
        datasets: [{ data: [yieldData.pass || 0, yieldData.fail || 0], backgroundColor: ["#00ed64", "#db3030"] }],
      },
      options: chartBaseOptions(true),
    });

    const trend = data.cycle_time_trend || [];
    upsertChart("cycleTimeChart", {
      type: "line",
      data: {
        labels: trend.map((point) => point.label),
        datasets: [
          {
            label: "Cycle time (s)",
            data: trend.map((point) => point.cycle_time_sec),
            borderColor: "#016bf8",
            backgroundColor: "rgba(1, 107, 248, 0.15)",
            fill: true,
            tension: 0.3,
          },
        ],
      },
      options: chartBaseOptions(false),
    });

    const grade = data.grade_distribution || {};
    upsertChart("gradeChart", {
      type: "doughnut",
      data: {
        labels: ["A", "B", "C", "Reject"],
        datasets: [
          {
            data: [grade.A || 0, grade.B || 0, grade.C || 0, grade.Reject || 0],
            backgroundColor: ["#00ed64", "#ffec9e", "#ffa600", "#db3030"],
          },
        ],
      },
      options: chartBaseOptions(true),
    });

    const defects = data.defects_by_station || [];
    upsertChart("defectsChart", {
      type: "bar",
      data: {
        labels: defects.map((entry) => entry.station),
        datasets: [{ label: "Defects", data: defects.map((entry) => entry.defects), backgroundColor: "#db3030" }],
      },
      options: chartBaseOptions(false),
    });
  } catch (error) {
    console.error("metrics error:", error);
  }
}

const POLL_INTERVAL_MS = 3000;

async function manualRefresh(button, loader) {
  if (button) {
    button.classList.add("spinning");
  }
  try {
    await loader();
  } finally {
    if (button) {
      setTimeout(() => button.classList.remove("spinning"), 500);
    }
  }
}

setInterval(listOrders, POLL_INTERVAL_MS);
setInterval(loadProductionUnits, POLL_INTERVAL_MS);
setInterval(loadAlerts, POLL_INTERVAL_MS);
setInterval(loadMachineEvents, POLL_INTERVAL_MS);
setInterval(loadMetrics, POLL_INTERVAL_MS);

setDefaultDeliveryDate();
listOrders();
loadProductionUnits();
loadAlerts();
loadMachineEvents();
loadMetrics();
