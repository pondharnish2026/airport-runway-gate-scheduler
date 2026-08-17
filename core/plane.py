"""
core/plane.py

A Plane is the OS-analogy "process". It moves through a state machine:

    APPROACHING -> WAITING -> LANDING -> TAXIING -> DOCKED -> DEPARTED

Each plane carries scheduling metadata (priority, arrival tick, wait time)
the same way a PCB (Process Control Block) carries a process's scheduling
info in a real OS.
"""

from enum import Enum
from dataclasses import dataclass, field
import itertools

from config import PRIORITY_NORMAL

_id_counter = itertools.count(1)


class PlaneState(Enum):
    APPROACHING = "APPROACHING"
    WAITING = "WAITING"
    LANDING = "LANDING"
    TAXIING = "TAXIING"
    DOCKED = "DOCKED"
    DEPARTED = "DEPARTED"
    HOLDING = "HOLDING"      # preempted / sent back to holding pattern


@dataclass
class Plane:
    callsign: str
    size: str = "small"                 # small | medium | large -> gate-fit requirement
    fuel_level: int = 100                # 0-100 ; low fuel raises priority
    priority: int = PRIORITY_NORMAL      # lower number = more urgent
    arrival_tick: int = 0
    state: PlaneState = PlaneState.APPROACHING
    wait_ticks: int = 0                  # how long it has waited in queue (for aging)
    gate_id: str = None
    id: int = field(default_factory=lambda: next(_id_counter))

    def is_emergency(self) -> bool:
        return self.priority == 0

    def is_low_fuel(self) -> bool:
        return self.fuel_level <= 15

    def tick_wait(self):
        """Called once per simulation tick while the plane is queued."""
        self.wait_ticks += 1
        # fuel burns while holding — creates emergent low-fuel escalation
        if self.state in (PlaneState.WAITING, PlaneState.HOLDING):
            self.fuel_level = max(0, self.fuel_level - 2)

    def to_dict(self):
        return {
            "id": self.id,
            "callsign": self.callsign,
            "size": self.size,
            "fuel_level": self.fuel_level,
            "priority": self.priority,
            "state": self.state.value,
            "wait_ticks": self.wait_ticks,
            "gate_id": self.gate_id,
        }

    def __repr__(self):
        return f"<Plane {self.callsign} state={self.state.value} prio={self.priority} fuel={self.fuel_level}>"
