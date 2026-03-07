"""
Test External App
Simple web interface to test the factory simulator container management
and predictive maintenance features.

Supports multiple concurrent users - each user creates their own order
and all operations are scoped to their order_id.
"""
from flask import Flask, render_template_string, jsonify, request
import requests
import sys

app = Flask(__name__)

# Container Manager API URL
MANAGER_URL = "http://localhost:5050"

HTML_TEMPLATE = """
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <title>Factory Simulator - External App</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; max-width: 1400px; }
        h1 { color: #333; }
        h2 { color: #555; margin-top: 0; }
        .section { margin: 20px 0; padding: 20px; border: 1px solid #ddd; border-radius: 5px; }
        .row { display: flex; gap: 20px; flex-wrap: wrap; }
        .col { flex: 1; min-width: 300px; }
        button { padding: 10px 20px; margin: 5px; cursor: pointer; background: #007bff; color: white; border: none; border-radius: 3px; }
        button:hover { background: #0056b3; }
        button.stop { background: #dc3545; }
        button.stop:hover { background: #c82333; }
        button.start { background: #28a745; }
        button.start:hover { background: #218838; }
        .output { background: #f5f5f5; padding: 10px; margin: 10px 0; border-radius: 3px; font-family: monospace; white-space: pre-wrap; max-height: 300px; overflow-y: auto; }
        input { padding: 8px; margin: 5px; }
        input[type="range"] { width: 200px; }
        .container-card { border: 1px solid #ccc; padding: 10px; margin: 10px 0; border-radius: 5px; }
        .running { border-left: 4px solid #28a745; }
        .slider-container { margin: 15px 0; padding: 15px; background: #f9f9f9; border-radius: 5px; }
        .slider-label { display: inline-block; width: 120px; font-weight: bold; }
        .slider-value { display: inline-block; width: 60px; text-align: center; font-weight: bold; }
        .threshold-input { width: 60px; }
        .alert { padding: 10px; margin: 5px 0; border-radius: 3px; }
        .alert-warning { background: #fff3cd; border: 1px solid #ffc107; }
        .alert-critical { background: #f8d7da; border: 1px solid #dc3545; }
        .alert-info { background: #d1ecf1; border: 1px solid #17a2b8; }
        .status-indicator { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 5px; }
        .status-ok { background: #28a745; }
        .status-warning { background: #ffc107; }
        .status-critical { background: #dc3545; }
        #currentOrderInfo { padding: 10px; background: #e9f7ef; border-radius: 5px; margin-bottom: 15px; }
    </style>
</head>
<body>
    <h1>🏭 Factory Simulator - External App</h1>
    
    <div id="currentOrderInfo" style="display: none;">
        <strong>Current Order:</strong> <span id="currentOrderId"></span> | 
        <strong>SCADA:</strong> <a id="currentScadaUrl" href="#" target="_blank"></a> |
        <button class="stop" onclick="stopCurrentOrder()">Stop Simulator</button>
    </div>
    
    <div class="row">
        <div class="col">
            <div class="section">
                <h2>🚀 Start Simulator</h2>
                <div style="margin-bottom: 10px;">
                    <label>Product:</label>
                    <select id="product_id" style="padding: 8px; margin: 5px;">
                        <option value="1">EV-PM-4C-S (4-Cell Series)</option>
                        <option value="2">EV-PM-4C-P (4-Cell Parallel)</option>
                    </select>
                    <label>Quantity:</label>
                    <input type="number" id="quantity" value="10" min="1" max="100" style="width: 60px;">
                </div>
                
                <div style="margin-top: 15px; padding: 10px; background: #f0f8ff; border-radius: 5px;">
                    <strong>📋 Customer Info (for ERP Sales Order)</strong><br><br>
                    <label>Customer:</label>
                    <input type="text" id="customer" value="H Motors" placeholder="Customer name" style="width: 150px;"><br>
                    <label>Customer PO:</label>
                    <input type="text" id="customer_po" value="" placeholder="PO number (optional)" style="width: 150px;"><br>
                    <label>Delivery Date:</label>
                    <input type="date" id="delivery_date" value="">
                </div>
                
                <button class="start" onclick="createOrder()" style="margin-top: 15px;">Start Simulator</button>
                <div class="output" id="createOutput"></div>
            </div>
            
            <div class="section">
                <h2>🔧 Laser Welding - Predictive Maintenance</h2>
                <p>Set thresholds and simulate sensor values using sliders:</p>
                
                <div class="slider-container">
                    <div style="margin-bottom: 10px;">
                        <span class="slider-label">Temp Threshold:</span>
                        <input type="number" id="tempThreshold" class="threshold-input" value="80" min="0" max="200"> °C
                        <button onclick="setThresholds()">Set Thresholds</button>
                    </div>
                    <div>
                        <span class="slider-label">Vibration Threshold:</span>
                        <input type="number" id="vibrationThreshold" class="threshold-input" value="50" min="0" max="100"> mm/s
                    </div>
                </div>
                
                <div class="slider-container">
                    <div style="margin-bottom: 15px;">
                        <span class="slider-label">Temperature:</span>
                        <input type="range" id="tempSlider" min="0" max="200" value="50" oninput="updateSliderValue('temp')">
                        <span class="slider-value" id="tempValue">50</span> °C
                        <span id="tempStatus" class="status-indicator status-ok"></span>
                    </div>
                    <div>
                        <span class="slider-label">Vibration:</span>
                        <input type="range" id="vibrationSlider" min="0" max="100" value="25" oninput="updateSliderValue('vibration')">
                        <span class="slider-value" id="vibrationValue">25</span> mm/s
                        <span id="vibrationStatus" class="status-indicator status-ok"></span>
                    </div>
                </div>
                
                <div class="output" id="metricsOutput"></div>
            </div>
        </div>
        
        <div class="col">
            <div class="section">
                <h2>⚠️ Alerts</h2>
                <button onclick="loadAlerts()">Refresh Alerts</button>
                <div id="alertsList"></div>
            </div>
            
            <div class="section">
                <h2>📊 Machine Events</h2>
                <select id="station_name">
                    <option value="">All Stations</option>
                    <option value="Cell Screening">Cell Screening</option>
                    <option value="Tab Processing">Tab Processing</option>
                    <option value="Z-Fold Stacking">Z-Fold Stacking</option>
                    <option value="Module Pre-Assembly">Module Pre-Assembly</option>
                    <option value="Laser Tab Welding" selected>Laser Tab Welding</option>
                    <option value="Ultrasonic Busbar Welding">Ultrasonic Busbar Welding</option>
                    <option value="TIM Dispensing & Cooling Plate Assembly">TIM/Cooling Plate</option>
                    <option value="Pouch / Pack Sealing">Pack Sealing</option>
                    <option value="Helium Leak Test">Helium Leak Test</option>
                    <option value="Pack EOL Test">Pack EOL Test</option>
                </select>
                <button onclick="loadMachineEvents()">Load Events</button>
                <div class="output" id="eventsOutput"></div>
            </div>
        </div>
    </div>
    
    <div class="section">
        <h2>📋 All Active Orders</h2>
        <button onclick="listOrders()">Refresh List</button>
        <div id="ordersList"></div>
    </div>
    
    <script>
        const MANAGER_URL = '{{ manager_url }}';
        let currentOrderId = null;
        let currentPort = null;
        
        // ==================== ORDER MANAGEMENT ====================
        
        async function createOrder() {
            const product_id = document.getElementById('product_id').value;
            const quantity = parseInt(document.getElementById('quantity').value);
            const customer = document.getElementById('customer').value;
            const customer_po = document.getElementById('customer_po').value;
            const delivery_date = document.getElementById('delivery_date').value;
            
            try {
                const response = await fetch(MANAGER_URL + '/api/orders/create', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        product_id,
                        quantity,
                        customer,
                        customer_po,
                        delivery_date
                    })
                });
                const data = await response.json();
                document.getElementById('createOutput').textContent = JSON.stringify(data, null, 2);
                
                if (data.order_id) {
                    currentOrderId = data.order_id;
                    currentPort = data.port;
                    updateCurrentOrderUI();
                    listOrders();
                    
                    // Auto-set default thresholds
                    setTimeout(setThresholds, 500);
                }
            } catch (error) {
                document.getElementById('createOutput').textContent = 'Error: ' + error;
            }
        }
        
        function updateCurrentOrderUI() {
            const infoDiv = document.getElementById('currentOrderInfo');
            if (currentOrderId) {
                infoDiv.style.display = 'block';
                document.getElementById('currentOrderId').textContent = currentOrderId;
                const scadaUrl = `http://localhost:${currentPort}`;
                document.getElementById('currentScadaUrl').href = scadaUrl;
                document.getElementById('currentScadaUrl').textContent = scadaUrl;
            } else {
                infoDiv.style.display = 'none';
            }
        }
        
        async function stopCurrentOrder() {
            if (!currentOrderId) {
                alert('No active order');
                return;
            }
            if (!confirm('Stop simulator for order ' + currentOrderId + '?')) return;
            await stopOrder(currentOrderId);
            currentOrderId = null;
            currentPort = null;
            updateCurrentOrderUI();
        }
        
        async function listOrders() {
            try {
                const response = await fetch(MANAGER_URL + '/api/orders');
                const data = await response.json();
                
                let html = '';
                if (data.active_orders && data.active_orders.length > 0) {
                    data.active_orders.forEach(order => {
                        const isCurrentOrder = order.order_id === currentOrderId;
                        html += `
                            <div class="container-card running" style="${isCurrentOrder ? 'background: #e9f7ef;' : ''}">
                                <strong>Order ID:</strong> ${order.order_id} ${isCurrentOrder ? '(Your Order)' : ''}<br>
                                <strong>Customer:</strong> ${order.customer || 'N/A'} | <strong>Sales Order:</strong> ${order.sales_order || 'N/A'}<br>
                                <strong>Port:</strong> ${order.port}<br>
                                <strong>SCADA URL:</strong> <a href="http://localhost:${order.port}" target="_blank">http://localhost:${order.port}</a><br>
                                <button class="stop" onclick="stopOrder('${order.order_id}')">Stop Order</button>
                            </div>
                        `;
                    });
                } else {
                    html = '<p>No active orders</p>';
                }
                
                document.getElementById('ordersList').innerHTML = html;
            } catch (error) {
                document.getElementById('ordersList').innerHTML = 'Error: ' + error;
            }
        }
        
        async function stopOrder(order_id) {
            try {
                const response = await fetch(MANAGER_URL + '/api/orders/stop', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({order_id})
                });
                const data = await response.json();
                console.log('Order stopped:', data);
                if (order_id === currentOrderId) {
                    currentOrderId = null;
                    currentPort = null;
                    updateCurrentOrderUI();
                }
                listOrders();
            } catch (error) {
                alert('Error: ' + error);
            }
        }
        
        // ==================== PREDICTIVE MAINTENANCE ====================
        
        async function setThresholds() {
            if (!currentOrderId) {
                alert('Please start simulator first');
                return;
            }
            
            const tempThreshold = parseInt(document.getElementById('tempThreshold').value);
            const vibrationThreshold = parseInt(document.getElementById('vibrationThreshold').value);
            
            try {
                const response = await fetch(MANAGER_URL + '/api/machines/laser-welding/thresholds', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        order_id: currentOrderId,
                        temperature_threshold: tempThreshold,
                        vibration_threshold: vibrationThreshold
                    })
                });
                const data = await response.json();
                document.getElementById('metricsOutput').textContent = 'Thresholds set: ' + JSON.stringify(data, null, 2);
            } catch (error) {
                document.getElementById('metricsOutput').textContent = 'Error: ' + error;
            }
        }
        
        function updateSliderValue(type) {
            if (type === 'temp') {
                const value = document.getElementById('tempSlider').value;
                document.getElementById('tempValue').textContent = value;
            } else {
                const value = document.getElementById('vibrationSlider').value;
                document.getElementById('vibrationValue').textContent = value;
            }
            // Send metrics after slider change
            sendMetrics();
        }
        
        async function sendMetrics() {
            if (!currentOrderId) return;
            
            const temperature = parseInt(document.getElementById('tempSlider').value);
            const vibration = parseInt(document.getElementById('vibrationSlider').value);
            const tempThreshold = parseInt(document.getElementById('tempThreshold').value);
            const vibrationThreshold = parseInt(document.getElementById('vibrationThreshold').value);
            
            // Update status indicators
            updateStatusIndicator('tempStatus', temperature, tempThreshold);
            updateStatusIndicator('vibrationStatus', vibration, vibrationThreshold);
            
            try {
                const response = await fetch(MANAGER_URL + '/api/machines/laser-welding/metrics', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        order_id: currentOrderId,
                        temperature: temperature,
                        vibration: vibration
                    })
                });
                const data = await response.json();
                
                let output = `Temperature: ${temperature}°C (threshold: ${tempThreshold}°C)\n`;
                output += `Vibration: ${vibration} mm/s (threshold: ${vibrationThreshold} mm/s)\n\n`;
                
                if (data.alerts_generated && data.alerts_generated.length > 0) {
                    output += '⚠️ ALERTS GENERATED: ' + data.alerts_generated.join(', ');
                    loadAlerts(); // Refresh alerts
                } else {
                    output += '✓ No new alerts';
                }
                
                document.getElementById('metricsOutput').textContent = output;
            } catch (error) {
                document.getElementById('metricsOutput').textContent = 'Error: ' + error;
            }
        }
        
        function updateStatusIndicator(elementId, value, threshold) {
            const indicator = document.getElementById(elementId);
            indicator.className = 'status-indicator ';
            if (value > threshold * 1.5) {
                indicator.className += 'status-critical';
            } else if (value > threshold) {
                indicator.className += 'status-warning';
            } else {
                indicator.className += 'status-ok';
            }
        }
        
        // ==================== ALERTS ====================
        
        async function loadAlerts() {
            if (!currentOrderId) {
                document.getElementById('alertsList').innerHTML = '<p>Start simulator to see alerts</p>';
                return;
            }
            
            try {
                const response = await fetch(MANAGER_URL + '/api/alerts?order_id=' + currentOrderId);
                const data = await response.json();
                
                let html = '';
                if (data.alerts && data.alerts.length > 0) {
                    data.alerts.forEach(alert => {
                        const severityClass = alert.severity === 'critical' ? 'alert-critical' : 'alert-warning';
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
                
                document.getElementById('alertsList').innerHTML = html;
            } catch (error) {
                document.getElementById('alertsList').innerHTML = 'Error: ' + error;
            }
        }
        
        // ==================== MACHINE EVENTS ====================
        
        async function loadMachineEvents() {
            if (!currentOrderId) {
                document.getElementById('eventsOutput').textContent = 'Start simulator first';
                return;
            }
            
            const station = document.getElementById('station_name').value;
            let url = MANAGER_URL + '/api/machines/events?order_id=' + currentOrderId;
            if (station) {
                url += '&station=' + encodeURIComponent(station);
            }
            
            try {
                const response = await fetch(url);
                const data = await response.json();
                
                if (data.events && data.events.length > 0) {
                    let output = `Found ${data.count} events:\n\n`;
                    data.events.forEach(event => {
                        output += `[${event.station}] Batch ${event.batch_id}\n`;
                        output += `  Timestamp: ${event.ts}\n`;
                        output += `  Metrics: ${JSON.stringify(event.metrics)}\n\n`;
                    });
                    document.getElementById('eventsOutput').textContent = output;
                } else {
                    document.getElementById('eventsOutput').textContent = 'No events found';
                }
            } catch (error) {
                document.getElementById('eventsOutput').textContent = 'Error: ' + error;
            }
        }
        
        // ==================== AUTO-REFRESH ====================
        
        // Auto-refresh orders list every 5 seconds
        setInterval(listOrders, 5000);
        
        // Auto-refresh alerts every 3 seconds
        setInterval(loadAlerts, 3000);
        
        // Initial load
        listOrders();
        loadAlerts();
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE, manager_url=MANAGER_URL)

if __name__ == '__main__':
    # Allow running on different ports for multi-user testing
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"Test External App running on http://localhost:{port}")
    print(f"Connecting to Container Manager at {MANAGER_URL}")
    print("For multi-user testing, run additional instances with: python test_external_app.py 8001")
    app.run(host='0.0.0.0', port=port, debug=True)
