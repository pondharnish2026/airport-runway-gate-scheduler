"""
core/scheduler.py

The scheduler is the "CPU scheduler" analogy: runways are the CPU cores,
planes are processes competing for runway time.

Implements three selectable policies:
  - FCFS              : classic first-come-first-served baseline
  - PRIORITY           : lower priority number runs first; emergencies/low-fuel
                          planes preempt the queue
  - PRIORITY_AGING     : same as PRIORITY, but a plane's priority improves the
                          longer it waits, preventing starvation

Each runway is a "core" that can service exactly one plane at a time for a
fixed LANDING_DURATION number of ticks.
"""

from enum import Enum
from config import AGING_THRESHOLD, AGING_BOOST, PRIORITY_NORMAL
from core.plane import Plane, PlaneState

LANDING_DURATION_TICKS = 2   # how many ticks a plane occupies a runway while landing


class SchedulingPolicy(Enum):
    FCFS = "FCFS"
    PRIORITY = "PRIORITY"
    PRIORITY_AGING = "PRIORITY_AGING"


class Runway:
    def __init__(self, runway_id):
        self.runway_id = runway_id
        self.busy_with: Plane = None
        self.ticks_remaining = 0

    @property
    def is_free(self):
        return self.busy_with is None

    def occupy(self, plane: Plane):
        self.busy_with = plane
        self.ticks_remaining = LANDING_DURATION_TICKS
        plane.state = PlaneState.LANDING

    def tick(self):
        """Advance runway state by one tick. Returns the plane if it just finished landing."""
        if self.busy_with is None:
            return None
        self.ticks_remaining -= 1
        if self.ticks_remaining <= 0:
            finished = self.busy_with
            finished.state = PlaneState.TAXIING
            self.busy_with = None
            return finished
        return None


class RunwayScheduler:
    def __init__(self, num_runways: int, policy: SchedulingPolicy = SchedulingPolicy.PRIORITY_AGING,
                 audit_log=None):
        self.runways = [Runway(f"RWY-{i+1}") for i in range(num_runways)]
        self.policy = policy
        self.waiting_queue: list[Plane] = []
        self.taxiing = []       # planes that landed, waiting for gate assignment
        self.wait_time_log = []  # completed wait times, for stats/comparison
        self.audit_log = audit_log

    def submit(self, plane: Plane):
        plane.state = PlaneState.WAITING
        self.waiting_queue.append(plane)
        if self.audit_log:
            self.audit_log.log("SCHEDULER", f"{plane.callsign} joined runway queue (prio={plane.priority})")

    def _apply_aging(self):
        """Boost priority for planes that have waited too long -> prevents starvation."""
        for p in self.waiting_queue:
            if p.wait_ticks > 0 and p.wait_ticks % AGING_THRESHOLD == 0:
                old = p.priority
                p.priority = max(0, p.priority - AGING_BOOST)
                if p.priority != old and self.audit_log:
                    self.audit_log.log(
                        "SCHEDULER",
                        f"Aging: {p.callsign} priority boosted {old} -> {p.priority} (starvation prevention)"
                    )

    def _select_next(self) -> Plane:
        if not self.waiting_queue:
            return None
        if self.policy == SchedulingPolicy.FCFS:
            return self.waiting_queue[0]
        # PRIORITY or PRIORITY_AGING: lowest priority number first, ties -> earliest arrival
        return min(self.waiting_queue, key=lambda p: (p.priority, p.arrival_tick))

    def tick(self, current_tick: int):
        """
        Advance the scheduler by one tick:
          1. age waiting planes (if using aging policy)
          2. free up any runway that finished landing
          3. assign the next plane to any free runway
        Returns list of planes that just finished landing this tick (-> ready for gate assignment).
        """
        for p in self.waiting_queue:
            p.tick_wait()

        # dynamically escalate priority for emergencies / low fuel discovered mid-wait
        for p in self.waiting_queue:
            if p.is_low_fuel() and p.priority > 1:
                old = p.priority
                p.priority = 1
                if self.audit_log:
                    self.audit_log.log("SCHEDULER", f"{p.callsign} LOW FUEL — priority escalated {old} -> 1")

        if self.policy == SchedulingPolicy.PRIORITY_AGING:
            self._apply_aging()

        just_landed = []
        for rw in self.runways:
            finished = rw.tick()
            if finished:
                just_landed.append(finished)
                self.taxiing.append(finished)

        # assign free runways
        for rw in self.runways:
            if rw.is_free and self.waiting_queue:
                nxt = self._select_next()
                self.waiting_queue.remove(nxt)
                self.wait_time_log.append(nxt.wait_ticks)
                rw.occupy(nxt)
                if self.audit_log:
                    self.audit_log.log("SCHEDULER", f"{nxt.callsign} cleared to land on {rw.runway_id} "
                                                      f"(waited {nxt.wait_ticks} ticks)")

        return just_landed

    def preempt_for_emergency(self, emergency_plane: Plane):
        """
        Force an emergency plane to the front. If all runways busy with
        non-critical traffic, we don't rip a plane off mid-landing (unsafe);
        instead the emergency simply wins the next free runway via priority 0.
        This models preemptive priority scheduling without unsafe mid-op interrupts.
        """
        emergency_plane.priority = 0
        if emergency_plane not in self.waiting_queue:
            self.submit(emergency_plane)
        if self.audit_log:
            self.audit_log.log("SCHEDULER", f"EMERGENCY: {emergency_plane.callsign} escalated to priority 0")

    def stats(self):
        if not self.wait_time_log:
            return {"avg_wait": 0, "max_wait": 0, "landed_count": 0}
        return {
            "avg_wait": round(sum(self.wait_time_log) / len(self.wait_time_log), 2),
            "max_wait": max(self.wait_time_log),
            "landed_count": len(self.wait_time_log),
        }

    def to_dict(self):
        return {
            "policy": self.policy.value,
            "runways": [
                {"runway_id": r.runway_id, "busy": not r.is_free,
                 "plane": r.busy_with.callsign if r.busy_with else None,
                 "ticks_remaining": r.ticks_remaining}
                for r in self.runways
            ],
            "waiting_queue": [p.to_dict() for p in self.waiting_queue],
            "stats": self.stats(),
        }
