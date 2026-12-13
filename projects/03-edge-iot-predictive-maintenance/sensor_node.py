"""Simulated sensor node: publishes telemetry, accepts control commands."""
from __future__ import annotations

import json
import random
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mqtt_broker import MqttClient  # noqa: E402


class SensorNode:
    def __init__(
        self,
        node_id: str,
        broker,
        sample_interval: float = 0.5,
        data_dir: Path | None = None,
    ) -> None:
        self.node_id = node_id
        self.broker = broker
        self.sample_interval = sample_interval
        self.data_dir = data_dir
        self.client = MqttClient(node_id, broker)
        self._stop = threading.Event()

        # Baseline telemetry
        self.vibration_baseline = 0.02  # g
        self.temp_baseline = 45.0  # C
        self.voltage_baseline = 4.9  # V

        # Fault state (injected externally for demo / testing)
        self.fault_vibration: float | None = None  # additive spike
        self.fault_voltage_drop: float | None = None  # V decay per sample
        self.fault_temp_offset: float | None = None
        self.fault_stale: bool = False  # stop publishing

        # Control state (from coordination agent)
        self.lock = threading.Lock()
        self.sample_interval_ms = sample_interval * 1000.0
        self.routed_via = "primary"
        self.acks: list[dict] = []
        self.voltage = self.voltage_baseline  # cumulative voltage state

    # ---------------------------------------------------------------- control
    def apply_command(self, command: dict) -> dict:
        action = command.get("action")
        with self.lock:
            if action == "set_sample_rate":
                self.sample_interval_ms = float(command.get("value_ms", self.sample_interval_ms))
            elif action == "reroute":
                self.routed_via = command.get("via", self.routed_via)
            elif action == "reset_faults":
                self.fault_vibration = None
                self.fault_voltage_drop = None
                self.fault_temp_offset = None
                self.voltage = self.voltage_baseline
        self.acks.append({"ts": time.time(), "command": command, "applied": True})
        return {"node": self.node_id, "ack": True, "applied": action}

    def _reading(self) -> dict:
        with self.lock:
            interval = self.sample_interval_ms
            routed = self.routed_via
        vib = self.vibration_baseline + random.gauss(0, 0.005)
        if self.fault_vibration is not None:
            vib += self.fault_vibration
        temp = self.temp_baseline + random.gauss(0, 0.5)
        if self.fault_temp_offset is not None:
            temp += self.fault_temp_offset
        if self.fault_voltage_drop is not None:
            self.voltage -= self.fault_voltage_drop
        voltage = max(0.0, self.voltage)
        return {
            "node_id": self.node_id,
            "ts": time.time(),
            "vibration_g": round(max(0.0, vib), 4),
            "temperature_c": round(temp, 2),
            "voltage_v": round(max(0.0, voltage), 3),
            "sample_interval_ms": interval,
            "routed_via": routed,
            "online": not self.fault_stale,
        }

    def run(self) -> None:
        while not self._stop.is_set():
            if not self.fault_stale:
                reading = self._reading()
                self.client.publish(f"telemetry/{self.node_id}", reading)
            time.sleep(self.sample_interval)  # seconds

    def start(self) -> threading.Thread:
        t = threading.Thread(target=self.run, daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        self._stop.set()


def inject_fault(node: SensorNode, kind: str, **params) -> None:
    """Demo/test helper: make a node malfunction."""
    if kind == "vibration_spike":
        node.fault_vibration = params.get("spike_g", 0.15)
    elif kind == "voltage_decay":
        node.fault_voltage_drop = params.get("v_per_sample", 0.05)
    elif kind == "temp_drift":
        node.fault_temp_offset = params.get("offset_c", 15.0)
    elif kind == "go_stale":
        node.fault_stale = True
    elif kind == "recover":
        node.apply_command({"action": "reset_faults"})
        node.fault_stale = False