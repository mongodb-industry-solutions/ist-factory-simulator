const orderId = document.body.dataset.orderId;
const stations = window.SCADA_STATIONS || [];

function apiUrl(path) {
  return `/scada/${orderId}/api/${path}`;
}

function render(data) {
  const tbody = document.getElementById("rows");
  tbody.innerHTML = "";
  stations.forEach((station) => {
    const result = data.last_results?.[station.name] || null;
    let batchId = result ? result.batch_id : data.batch_id;
    if ((station.name === "Cell Screening" || station.name === "Tab Processing") && result && result.batch_id === 0) {
      batchId = "";
    }
    let cellId = "";
    if (result && (station.name === "Cell Screening" || station.name === "Tab Processing")) {
      cellId = result.metrics?.cell_id ?? "";
    }
    const metrics = result ? JSON.stringify(result.metrics) : "";
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${station.name}</td>
      <td>${cellId}</td>
      <td>${batchId ?? ""}</td>
      <td>${station.step}</td>
      <td>${result ? station.output_label : ""}</td>
      <td>${metrics}</td>
    `;
    tbody.appendChild(row);
  });
}

async function refresh() {
  const response = await fetch(apiUrl("state"));
  const data = await response.json();
  render(data);
}

async function startOrder() {
  await fetch(apiUrl("start"), { method: "POST" });
}

async function stopOrder() {
  await fetch(apiUrl("stop"), { method: "POST" });
}

window.startOrder = startOrder;
window.stopOrder = stopOrder;

setInterval(refresh, 1000);
refresh();
