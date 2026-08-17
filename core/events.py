"""
core/events.py

Models hardware-interrupt-style events: runway sensors, radar/weather,
radio requests, and unauthorized clearance attempts. Events are queued
and drained once per tick, the same way an OS drains its interrupt queue
between scheduling decisions.
"""

from dataclasses import dataclass, field
from enum import Enum
import itertools

_event_id = itertools.count(1)


class EventType(Enum):
    WEATHER_ALERT = "WEATHER_ALERT"
    RUNWAY_SENSOR_FAULT = "RUNWAY_SENSOR_FAULT"
    EMERGENCY_LANDING = "EMERGENCY_LANDING"
    UNAUTHORIZED_CLEARANCE = "UNAUTHORIZED_CLEARANCE"
    RADIO_REQUEST = "RADIO_REQUEST"


@dataclass
class Event:
    type: EventType
    payload: dict = field(default_factory=dict)
    id: int = field(default_factory=lambda: next(_event_id))

    def to_dict(self):
        return {"id": self.id, "type": self.type.value, "payload": self.payload}


class EventQueue:
    def __init__(self):
        self._queue: list[Event] = []
        self.history: list[Event] = []

    def push(self, event: Event):
        self._queue.append(event)

    def drain(self):
        """Return and clear all pending events (called once per tick)."""
        drained = self._queue
        self._queue = []
        self.history.extend(drained)
        self.history = self.history[-50:]  # keep history bounded
        return drained
