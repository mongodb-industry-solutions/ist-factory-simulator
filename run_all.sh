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

# Start SCADA
echo -e "${GREEN}[1/5]${NC} Starting SCADA (http://localhost:5003)..."
python app.py > logs/scada.log 2>&1 &
SCADA_PID=$!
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
echo -e "  SCADA UI:        ${YELLOW}http://localhost:5003${NC}"
echo -e "  Libre MES:       ${YELLOW}http://localhost:3000${NC} (Grafana)"
echo -e "  MongoDB:         ${YELLOW}mongodb://localhost:27017/factory_sim${NC}"
echo -e ""
echo -e "${BLUE}=== Process IDs ===${NC}"
echo -e "  SCADA:           $SCADA_PID"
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
echo -e "  1. Create order in Libre and set to 'Running'"
echo -e "  2. Open SCADA: http://localhost:5003"
echo -e "  3. Click 'Start' button"
echo -e "  4. Watch order complete automatically in Libre"
echo -e "  5. Check MongoDB production_units collection for UNS data"
echo -e ""
echo -e "${YELLOW}Press Ctrl+C to stop all services${NC}\n"

# Wait for all background processes
wait
