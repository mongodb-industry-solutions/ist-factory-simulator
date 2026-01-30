FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app.py .
COPY simulator.py .
COPY mqtt_pub.py .

# Create logs directory
RUN mkdir -p logs data

# Environment variables (will be overridden at runtime)
ENV ORDER_ID=""
ENV MONGO_URI="mongodb://host.docker.internal:27017/"
ENV MONGO_DB="factory_sim"
ENV MQTT_HOST="host.docker.internal"
ENV MQTT_PORT="1883"
ENV PORT="5003"

# Expose port (will be mapped dynamically)
EXPOSE ${PORT}

# Run the SCADA application
CMD python app.py
