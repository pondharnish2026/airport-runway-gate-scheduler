"""
core/gate_manager.py

Gates are the "memory blocks" analogy. Each gate has a fixed size
(small/medium/large) and can hold exactly one plane whose size is
<= the gate's size (best-fit allocation, like fixed-partition memory
allocation in an OS).

This module deliberately demonstrates internal fragmentation: a large
plane may be denied a gate even when total free gate capacity would be
"enough" on paper, because no single free gate is large enough.
"""

from config import SIZE_ORDER
from core.plane import Plane, PlaneState


class Gate:
    def __init__(self, gate_id, size):
        self.gate_id = gate_id
        self.size = size
        self.occupied_by: Plane = None

    @property
    def is_free(self):
        return self.occupied_by is None

    def fits(self, plane: Plane) -> bool:
        return SIZE_ORDER[plane.size] <= SIZE_ORDER[self.size]

    def to_dict(self):
        return {
            "gate_id": self.gate_id,
            "size": self.size,
            "occupied_by": self.occupied_by.callsign if self.occupied_by else None,
        }


class GateManager:
    def __init__(self, gate_defs, audit_log=None):
        self.gates = [Gate(gid, size) for gid, size in gate_defs]
        self.holding_pattern: list[Plane] = []   # planes that landed but have no gate yet
        self.fragmentation_events = 0
        self.audit_log = audit_log

    def _best_fit_gate(self, plane: Plane) -> Gate:
        """
        Best-fit: among all free gates that are big enough, pick the
        smallest one that still fits (minimises wasted capacity — the
        classic best-fit memory allocation strategy).
        """
        candidates = [g for g in self.gates if g.is_free and g.fits(plane)]
        if not candidates:
            return None
        return min(candidates, key=lambda g: SIZE_ORDER[g.size])

    def allocate(self, plane: Plane) -> bool:
        gate = self._best_fit_gate(plane)
        if gate is None:
            # Detect true fragmentation: is there free capacity in aggregate,
            # just not in one contiguous/large-enough block?
            free_gates = [g for g in self.gates if g.is_free]
            if free_gates:
                self.fragmentation_events += 1
                if self.audit_log:
                    self.audit_log.log(
                        "GATE_MANAGER",
                        f"FRAGMENTATION: {plane.callsign} (size={plane.size}) denied a gate — "
                        f"{len(free_gates)} gate(s) free but none large enough."
                    )
            plane.state = PlaneState.HOLDING
            if plane not in self.holding_pattern:
                self.holding_pattern.append(plane)
            return False

        gate.occupied_by = plane
        plane.gate_id = gate.gate_id
        plane.state = PlaneState.DOCKED
        if plane in self.holding_pattern:
            self.holding_pattern.remove(plane)
        if self.audit_log:
            self.audit_log.log("GATE_MANAGER", f"{plane.callsign} allocated gate {gate.gate_id} "
                                                 f"(best-fit, gate size={gate.size})")
        return True

    def release(self, plane: Plane):
        for g in self.gates:
            if g.occupied_by == plane:
                g.occupied_by = None
                plane.gate_id = None
                plane.state = PlaneState.DEPARTED
                if self.audit_log:
                    self.audit_log.log("GATE_MANAGER", f"{plane.callsign} released gate {g.gate_id}")
                return True
        return False

    def retry_holding_pattern(self):
        """Call each tick: try to place any plane stuck in the holding pattern."""
        for plane in list(self.holding_pattern):
            self.allocate(plane)

    def to_dict(self):
        return {
            "gates": [g.to_dict() for g in self.gates],
            "holding_pattern": [p.to_dict() for p in self.holding_pattern],
            "fragmentation_events": self.fragmentation_events,
        }
