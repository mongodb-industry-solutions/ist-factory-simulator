from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable

import paho.mqtt.client as mqtt

from config import Settings


class MqttGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._publisher: mqtt.Client | None = None
        self._lock = threading.Lock()
        self._listeners: list[mqtt.Client] = []

    def _connect_client(self, client: mqtt.Client) -> mqtt.Client:
        if self.settings.mqtt_user:
            client.username_pw_set(self.settings.mqtt_user, self.settings.mqtt_pass)
        client.connect(self.settings.mqtt_host, self.settings.mqtt_port, keepalive=30)
        return client

    def publisher(self) -> mqtt.Client:
        if self._publisher is not None:
            return self._publisher
        with self._lock:
            if self._publisher is not None:
                return self._publisher
            client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=f"vf-publisher-{uuid.uuid4().hex[:8]}",
            )
            self._connect_client(client)
            client.loop_start()
            self._publisher = client
            return client

    def publish(self, topic: str, payload: dict) -> None:
        data = json.dumps(payload, separators=(",", ":"), default=str)
        self.publisher().publish(
            topic,
            data,
            qos=self.settings.mqtt_qos,
            retain=self.settings.mqtt_retain,
        )

    def publish_event(self, payload: dict) -> None:
        topic = f"{self.settings.mqtt_root}/stations/{payload['station'].replace(' ', '-')}"
        self.publish(topic, payload)

    def publish_state(self, payload: dict) -> None:
        self.publish(f"{self.settings.mqtt_root}/state", payload)

    def start_listener(
        self,
        *,
        name: str,
        topics: list[str],
        on_message: Callable[[dict, str], None],
    ) -> mqtt.Client:
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"vf-{name}-{uuid.uuid4().hex[:8]}",
        )

        def _handle_message(mqttc: mqtt.Client, userdata, msg) -> None:
            del mqttc, userdata
            try:
                payload = json.loads(msg.payload.decode("utf-8"))
            except Exception as exc:  # pragma: no cover - defensive logging
                print(f"[mqtt:{name}] JSON parse error: {exc}")
                return
            on_message(payload, msg.topic)

        def _handle_connect(mqttc: mqtt.Client, userdata, flags, reason_code, properties) -> None:
            del userdata, flags, properties
            print(f"[mqtt:{name}] connected rc={reason_code}")
            for topic in topics:
                mqttc.subscribe(topic, qos=self.settings.mqtt_qos)

        client.on_connect = _handle_connect
        client.on_message = _handle_message
        self._connect_client(client)
        client.loop_start()
        self._listeners.append(client)
        return client

    def stop(self) -> None:
        if self._publisher is not None:
            self._publisher.loop_stop()
            self._publisher.disconnect()
            self._publisher = None
        for client in self._listeners:
            client.loop_stop()
            client.disconnect()
        self._listeners.clear()
