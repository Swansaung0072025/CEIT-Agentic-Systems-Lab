"""In-process pub/sub event bus for inter-agent and inter-project signaling."""
from __future__ import annotations

from collections import defaultdict
from typing import Callable

Handler = Callable[[dict], None]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Handler) -> None:
        self._subscribers[topic].append(handler)

    def publish(self, topic: str, payload: dict) -> None:
        for handler in list(self._subscribers.get(topic, [])):
            handler(payload)

    def publish_sync(self, topic: str, payload: dict) -> list:
        results = []
        for handler in list(self._subscribers.get(topic, [])):
            results.append(handler(payload))
        return results