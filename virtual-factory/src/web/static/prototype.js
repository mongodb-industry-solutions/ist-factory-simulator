let currentOrderId = null;
let currentScadaUrl = null;

function apiUrl(path) {
  return path;
}

async function createOrder() {
  const product_id = document.getElementById("product_id").value;
  const quantity = parseInt(document.getElementById("quantity").value, 10);
  const customer = document.getElementById("customer").value;
  const customer_po = document.getElementById("customer_po").value;
  const delivery_date = document.getElementById("delivery_date").value;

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
          <div class="container-card running" style="${isCurrentOrder ? "background: #e9f7ef;" : ""}">
            <strong>Order ID:</strong> ${order.order_id} ${isCurrentOrder ? "(Your Order)" : ""}<br>
            <strong>Customer:</strong> ${order.customer || "N/A"} | <strong>Sales Order:</strong> ${order.sales_order || "N/A"}<br>
            <strong>SCADA URL:</strong> <a href="${scadaUrl}" target="_blank">${scadaUrl}</a><br>
            <button class="stop" onclick="stopOrder('${order.order_id}')">Stop Order</button>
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

  updateStatusIndicator("tempStatus", temperature, tempThreshold);
  updateStatusIndicator("vibrationStatus", vibration, vibrationThreshold);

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

    let output = `Temperature: ${temperature} C (threshold: ${tempThreshold} C)\n`;
    output += `Vibration: ${vibration} mm/s (threshold: ${vibrationThreshold} mm/s)\n\n`;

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

setInterval(listOrders, 5000);
setInterval(loadAlerts, 3000);

listOrders();
loadAlerts();
