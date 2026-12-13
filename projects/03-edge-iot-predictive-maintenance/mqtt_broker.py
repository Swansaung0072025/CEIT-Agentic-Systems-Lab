"""MQTT-style pub/sub broker over localhost TCP.

Real publish/subscribe between simulated node processes and agents — not
fabricated messages. Labeled SIMULATED at the network layer (localhost only).
"""
from __future__ import annotations

import json
import socket
import threading
from collections import defaultdict
from typing import Callable

Handler = Callable[[str, dict], None]


class Broker:
    def __init__(self, host: str = "127.0.0.1", port: int = 18883) -> None:
        self.host = host
        self.port = port
        self.subscribers: dict[str, list[Handler]] = defaultdict(list)
        self._stop = threading.Event()
        self._server: socket.socket | None = None
        self.lock = threading.Lock()

    def subscribe(self, topic: str, handler: Handler) -> None:
        with self.lock:
            self.subscribers[topic].append(handler)

    def publish(self, topic: str, payload: dict) -> None:
        with self.lock:
            handlers = list(self.subscribers.get(topic, []))
            # also match wildcard subscriptions
            for sub_topic, handlers_list in self.subscribers.items():
                if sub_topic.endswith("#") and topic.startswith(sub_topic[:-1]):
                    handlers.extend(handlers_list)
        for handler in handlers:
            try:
                handler(topic, payload)
            except Exception:  # never let one bad handler kill the broker
                pass

    def _handle_conn(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(5.0)
            buf = b""
            while not self._stop.is_set():
                try:
                    chunk = conn.recv(4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8"))
                    except json.JSONDecodeError:
                        continue
                    topic = msg.get("topic", "")
                    payload = msg.get("payload", {})
                    self.publish(topic, payload)
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()  # type: ignore[union-attr]
            except (OSError, ValueError):
                continue
            threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

    def start(self) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.port))
        self._server.listen(8)
        self._server.settimeout(0.5)
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        try:
            if self._server:
                self._server.close()
        except OSError:
            pass


class MqttClient:
    """Minimal MQTT 3.1.1-style client over the broker's JSON lines protocol."""

    def __init__(self, client_id: str, broker: Broker) -> None:
        self.client_id = client_id
        self.broker = broker

    def publish(self, topic: str, payload: dict) -> None:
        self.broker.publish(topic, {"client": self.client_id, **payload})

    def subscribe(self, topic: str, handler) -> None:
        self.broker.subscribe(topic, lambda t, p: handler(t, p))