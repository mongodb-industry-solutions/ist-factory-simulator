#!/bin/bash

# Run All Factory Simulator Services
# This script starts all components of the Unified Namespace system

set -e  # Exit on error

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Get the directory where the script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

echo -e "${BLUE}=== Factory Simulator - Unified Namespace System ===${NC}\n"

# Check if virtual environment exists
if [ ! -d ".venv" ]; then
    echo -e "${YELLOW}Virtual environment not found. Creating...${NC}"
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
else
    source .venv/bin/activate
fi

echo -e "${GREEN}✓ Virtual environment activated${NC}"

# Check if MongoDB is running
if ! pgrep -x "mongod" > /dev/null; then
    echo -e "${YELLOW}MongoDB not running. Starting...${NC}"
    mkdir -p "$HOME/data/db"
    cd "$HOME"
    mongod --dbpath data/db --replSet rs0 > "$SCRIPT_DIR/logs/mongodb.log" 2>&1 &
    MONGODB_PID=$!
    cd "$SCRIPT_DIR"
    sleep 3
    
    # Initialize replica set if needed
    mongosh --quiet --eval "try { rs.status() } catch(e) { rs.initiate() }" > /dev/null 2>&1
    
    echo -e "${GREEN}✓ MongoDB started as replica set (PID: $MONGODB_PID)${NC}"
else
    echo -e "${GREEN}✓ MongoDB already running${NC}"
fi

# Check if Mosquitto is running
if ! pgrep -x "mosquitto" > /dev/null; then
    echo -e "${YELLOW}Mosquitto not running. Starting...${NC}"
    brew services start mosquitto
    sleep 1
fi
echo -e "${GREEN}✓ Mosquitto running${NC}"

# Function to cleanup on exit
cleanup() {
    echo -e "\n${YELLOW}Shutting down all services...${NC}"
    pkill -P $$
    # Kill MongoDB if we started it
    if [ ! -z "$MONGODB_PID" ]; then
        kill $MONGODB_PID 2>/dev/null
    fi
    exit 0
}

trap cleanup SIGINT SIGTERM

# Create log directory
mkdir -p logs

echo -e "\n${BLUE}Starting all services...${NC}\n"

# Start Container Manager API
echo -e "${GREEN}[1/5]${NC} Starting Container Manager API (http://localhost:5050)..."
python container_manager.py > logs/container_manager.log 2>&1 &
CONTAINER_MGR_PID=$!
sleep 2

# Start MQTT to MongoDB consumer
echo -e "${GREEN}[2/5]${NC} Starting MQTT → MongoDB consumer..."
python mqtt_to_mongo.py > logs/mqtt_to_mongo.log 2>&1 &
MQTT_MONGO_PID=$!
sleep 1

# Start MQTT to InfluxDB bridge
echo -e "${GREEN}[3/5]${NC} Starting MQTT → InfluxDB bridge (auto-detects order)..."
python mqtt_to_influx.py > logs/mqtt_to_influx.log 2>&1 &
MQTT_INFLUX_PID=$!
sleep 1

# Start Libre to MQTT bridge
echo -e "${GREEN}[4/5]${NC} Starting MES → MQTT bridge..."
python libre_to_mqtt.py > logs/libre_to_mqtt.log 2>&1 &
LIBRE_MQTT_PID=$!
sleep 1

# Start Production Units Aggregator
echo -e "${GREEN}[5/5]${NC} Starting Production Units Aggregator..."
python -u aggregate_units.py > logs/aggregate_units.log 2>&1 &
AGGREGATOR_PID=$!

sleep 2

echo -e "\n${GREEN}✓ All services started!${NC}\n"
echo -e "${BLUE}=== Service URLs ===${NC}"
echo -e "  Container Manager: ${YELLOW}http://localhost:5050${NC}"
echo -e "  Test External App: ${YELLOW}http://localhost:8000${NC} (optional, start separately)"
echo -e "  Libre MES:         ${YELLOW}http://localhost:3000${NC} (Grafana)"
echo -e "  MongoDB:           ${YELLOW}mongodb://localhost:27017/factory_sim${NC}"
echo -e ""
echo -e "${BLUE}=== Process IDs ===${NC}"
echo -e "  Container Mgr:   $CONTAINER_MGR_PID"
echo -e "  MQTT→Mongo:      $MQTT_MONGO_PID"
echo -e "  MQTT→Influx:     $MQTT_INFLUX_PID"
echo -e "  MES→MQTT:        $LIBRE_MQTT_PID"
echo -e "  Aggregator:      $AGGREGATOR_PID"
echo -e ""
echo -e "${BLUE}=== Logs ===${NC}"
echo -e "  Logs are in:     ${YELLOW}./logs/${NC}"
echo -e "  Tail logs:       ${YELLOW}tail -f logs/*.log${NC}"
echo -e ""
echo -e "${BLUE}=== Quick Start ===${NC}"
echo -e "  1. Create order via API: ${YELLOW}curl -X POST http://localhost:5050/api/orders/create -H 'Content-Type: application/json' -d '{\"product_id\":\"EV-PM-4C-S\",\"quantity\":5}'${NC}"
echo -e "  2. Order creates dedicated SCADA container (auto-starts)"
echo -e "  3. Access SCADA at returned URL (e.g., http://localhost:5100)"
echo -e "  4. Watch MES Grafana for order progress: http://localhost:3000"
echo -e "  5. Stop order via API: ${YELLOW}curl -X POST http://localhost:5050/api/orders/stop -H 'Content-Type: application/json' -d '{\"order_id\":\"ORD-...\"}'${NC}"
echo -e ""
echo -e "${BLUE}=== Optional Test App ===${NC}"
echo -e "  Start test UI:   ${YELLOW}python test_external_app.py${NC} (port 8000)"
echo -e ""
echo -e "${YELLOW}Press Ctrl+C to stop all services${NC}\n"

# Wait for all background processes
wait
