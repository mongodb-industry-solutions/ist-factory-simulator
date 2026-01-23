from __future__ import annotations
import json
import os
import uuid
import threading
from typing import TypedDict, Dict

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_ROOT = os.getenv("MQTT_ROOT", "factory/ev-line")
MQTT_QOS = int(os.getenv("MQTT_QOS", "1"))
MQTT_RETAIN = os.getenv("MQTT_RETAIN", "false").lower() == "true"

_client: mqtt.Client | None = None
_client_lock = threading.Lock()

class StationResult(TypedDict):
    station: str
    batch_id: int
    metrics: Dict[str, float | int | str | bool]
    ok: bool
    ts_iso: str


def _ensure_client() -> mqtt.Client:
    global _client
    if _client is not None:
        return _client
    with _client_lock:
        if _client is not None:
            return _client
        client = mqtt.Client()
        if MQTT_USER:
            client.username_pw_set(MQTT_USER, MQTT_PASS)
        # Keep network loop in background
        client.loop_start()
        try:
            client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
        except Exception as e:
            # Defer errors; caller may continue without MQTT
            print(f"[mqtt] connect failed: {e}")
        _client = client
        return client


def publish_event(result: StationResult) -> None:
    client = _ensure_client()
    # Attach an event_id if missing
    payload = dict(result)
    if "event_id" not in payload:
        payload["event_id"] = str(uuid.uuid4())
    topic = f"{MQTT_ROOT}/stations/{payload['station'].replace(' ', '-')}"
    try:
        data = json.dumps(payload, separators=(",", ":"))
        client.publish(topic, data, qos=MQTT_QOS, retain=MQTT_RETAIN)
    except Exception as e:
        print(f"[mqtt] publish error on {topic}: {e}")


def publish_state(event: Dict) -> None:
    """Publish line state change events"""
    client = _ensure_client()
    topic = f"{MQTT_ROOT}/state"
    try:
        data = json.dumps(event, separators=(",", ":"))
        client.publish(topic, data, qos=MQTT_QOS, retain=MQTT_RETAIN)
    except Exception as e:
        print(f"[mqtt] publish error on {topic}: {e}")
