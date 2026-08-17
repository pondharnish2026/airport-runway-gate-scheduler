"""
core/airport.py

Top-level orchestrator. Wires together every subsystem:

  scheduler (process/CPU scheduling)     -> core/scheduler.py
  gate_manager (memory allocation)       -> core/gate_manager.py
  deadlock resolver                      -> core/deadlock.py
  event_queue (I/O interrupts)           -> core/events.py
  flight_records (disk-to-register/cache)-> storage/flight_records.py
  auth (protection & security)           -> security/auth.py
  audit_log                              -> security/audit_log.py
  radio (I/O request queue)              -> io_subsystem/radio.py
  sensors (interrupt generators)         -> io_subsystem/sensors.py

One call to `Airport.tick()` advances the whole simulated airport by one
time step and is the single integration point used by both the console
demo (main.py) and the web dashboard (web/app.py).
"""

import random

from config import GATES, NUM_RUNWAYS, PRIORITY_NORMAL, PRIORITY_EMERGENCY, PRIORITY_LOW_FUEL
from core.clock import SimClock
from core.plane import Plane, PlaneState
from core.scheduler import RunwayScheduler, SchedulingPolicy
from core.gate_manager import GateManager
from core.deadlock import DeadlockResolver
from core.events import EventQueue, Event, EventType

from security.audit_log import AuditLog
from security.auth import AuthService

from storage.flight_records import FlightRecordService
from storage import db as storage_db

from io_subsystem.radio import RadioQueue
from io_subsystem import sensors as sensor_io

CALLSIGN_PREFIXES = ["UAL", "DAL", "AAL", "SWA", "JBU", "BAW", "AFR", "DLH"]


class Airport:
    def __init__(self, policy: SchedulingPolicy = SchedulingPolicy.PRIORITY_AGING):
        self.clock = SimClock()
        self.audit_log = AuditLog()
        self.auth = AuthService(audit_log=self.audit_log)
        self.event_queue = EventQueue()
        self.scheduler = RunwayScheduler(NUM_RUNWAYS, policy=policy, audit_log=self.audit_log)
        self.gate_manager = GateManager(GATES, audit_log=self.audit_log)
        self.deadlock = DeadlockResolver(audit_log=self.audit_log)
        self.flight_records = FlightRecordService(audit_log=self.audit_log)
        self.radio = RadioQueue(self.event_queue, audit_log=self.audit_log)

        self.planes = {}          # id -> Plane
        self.runway_out_of_service = {}   # runway_id -> ticks remaining out of service
        self.weather_events = []
        self.last_deadlock_result = None

        storage_db.init_db(seed_data=self._seed_manifests())

    # ---------------------------------------------------------- setup
    def _seed_manifests(self):
        seed = []
        for i, prefix in enumerate(CALLSIGN_PREFIXES):
            seed.append({
                "callsign": f"{prefix}{100+i}",
                "origin": random.choice(["JFK", "LAX", "ORD", "LHR", "CDG", "NRT"]),
                "destination": "THIS_AIRPORT",
                "passengers": random.randint(80, 300),
                "flight_plan": "standard approach corridor A",
            })
        return seed

    # ---------------------------------------------------------- plane lifecycle
    def spawn_plane(self, callsign=None, size=None, fuel=None, priority=PRIORITY_NORMAL):
        callsign = callsign or f"{random.choice(CALLSIGN_PREFIXES)}{random.randint(100,999)}"
        size = size or random.choices(["small", "medium", "large"], weights=[0.5, 0.35, 0.15])[0]
        fuel = fuel if fuel is not None else random.randint(20, 100)
        plane = Plane(callsign=callsign, size=size, fuel_level=fuel,
                       priority=priority, arrival_tick=self.clock.tick_count)
        self.planes[plane.id] = plane
        self.scheduler.submit(plane)
        # kick off manifest lookup immediately (disk-to-register path starts on approach)
        self.flight_records.get_manifest(plane.callsign)
        return plane

    # ---------------------------------------------------------- event handling
    def _handle_event(self, event: Event):
        if event.type == EventType.WEATHER_ALERT:
            self.weather_events.append(event.payload)
            self.audit_log.log("IO_SENSOR", f"Weather alert: {event.payload['severity']}")

        elif event.type == EventType.RUNWAY_SENSOR_FAULT:
            rwy = event.payload["runway_id"]
            self.runway_out_of_service[rwy] = 3
            self.audit_log.log("IO_SENSOR", f"Sensor fault on {rwy} — taken out of service for 3 ticks")

        elif event.type == EventType.EMERGENCY_LANDING:
            callsign = event.payload["callsign"]
            plane = self._find_by_callsign(callsign)
            if plane:
                self.scheduler.preempt_for_emergency(plane)

        elif event.type == EventType.UNAUTHORIZED_CLEARANCE:
            self.auth.check_clearance_request(event.payload["role"], event.payload["callsign"])

        elif event.type == EventType.RADIO_REQUEST:
            role = event.payload.get("role", "ATC_TOWER")
            callsign = event.payload["callsign"]
            if self.auth.check_clearance_request(role, callsign):
                plane = self._find_by_callsign(callsign)
                if plane:
                    plane.priority = PRIORITY_LOW_FUEL

    def _find_by_callsign(self, callsign):
        for p in self.planes.values():
            if p.callsign == callsign:
                return p
        return None

    # ---------------------------------------------------------- public actions (used by web API too)
    def inject_emergency(self, callsign=None):
        plane = self._find_by_callsign(callsign) if callsign else None
        if plane is None:
            plane = self.spawn_plane(priority=PRIORITY_EMERGENCY, fuel=8)
        self.event_queue.push(Event(EventType.EMERGENCY_LANDING, {"callsign": plane.callsign}))
        return plane.callsign

    def inject_spoofed_clearance(self):
        target = random.choice(list(self.planes.values())) if self.planes else self.spawn_plane()
        self.radio.request_unauthorized_clearance(target.callsign, fake_role="UNVERIFIED_RELAY")
        return target.callsign

    def inject_weather_event(self):
        sensor_io.maybe_generate_weather_alert(self.event_queue, chance=1.0)

    def trigger_deadlock_demo(self):
        """
        Manufactures the classic two-plane circular-wait scenario:
          Plane A holds GATE-DEMO-1, requests RUNWAY-DEMO
          Plane B holds RUNWAY-DEMO, requests GATE-DEMO-1
        Then runs detection + preemption-based resolution.
        """
        a = self.spawn_plane(callsign="DDX-A1", priority=3)
        b = self.spawn_plane(callsign="DDX-B2", priority=4)

        self.deadlock.graph.set_hold("GATE-DEMO-1", a.id)
        self.deadlock.graph.set_hold("RUNWAY-DEMO", b.id)
        self.deadlock.graph.set_request(a.id, "RUNWAY-DEMO")
        self.deadlock.graph.set_request(b.id, "GATE-DEMO-1")

        self.audit_log.log("DEADLOCK_DEMO",
                            f"Circular wait constructed: {a.callsign} holds GATE-DEMO-1 wants RUNWAY-DEMO; "
                            f"{b.callsign} holds RUNWAY-DEMO wants GATE-DEMO-1")

        victim_id = self.deadlock.detect_and_resolve(
            self.planes, priority_lookup=lambda pid: self.planes[pid].priority
        )
        if victim_id:
            self.planes[victim_id].state = PlaneState.HOLDING
        self.last_deadlock_result = {
            "planes": [a.callsign, b.callsign],
            "victim": self.planes[victim_id].callsign if victim_id else None,
        }
        return self.last_deadlock_result

    # ---------------------------------------------------------- main tick
    def tick(self):
        t = self.clock.advance()

        # 1. I/O subsystem: maybe generate new interrupts
        sensor_io.maybe_generate_weather_alert(self.event_queue)
        sensor_io.maybe_generate_sensor_fault(
            self.event_queue, [r.runway_id for r in self.scheduler.runways]
        )

        # 2. drain and handle all pending events (interrupt servicing)
        for event in self.event_queue.drain():
            self._handle_event(event)

        # 3. tick runways out of service back down
        for rwy in list(self.runway_out_of_service.keys()):
            self.runway_out_of_service[rwy] -= 1
            if self.runway_out_of_service[rwy] <= 0:
                del self.runway_out_of_service[rwy]
                self.audit_log.log("IO_SENSOR", f"{rwy} back in service")

        # 4. scheduler tick -> planes that just finished landing
        just_landed = self.scheduler.tick(t)

        # 5. for each newly landed plane: fetch manifest (disk/cache) then request a gate
        for plane in just_landed:
            self.flight_records.get_manifest(plane.callsign)
            self.gate_manager.allocate(plane)

        # 6. retry anyone stuck in the gate holding pattern
        self.gate_manager.retry_holding_pattern()

        # 7. small chance of a brand new plane entering the airspace
        if random.random() < 0.35 and len(self.planes) < 40:
            self.spawn_plane()

        return t

    # ---------------------------------------------------------- serialization for the web UI
    def to_dict(self):
        return {
            "tick": self.clock.tick_count,
            "scheduler": self.scheduler.to_dict(),
            "gates": self.gate_manager.to_dict(),
            "storage": self.flight_records.to_dict(),
            "security": self.auth.to_dict(),
            "deadlock": self.deadlock.to_dict(),
            "last_deadlock_result": self.last_deadlock_result,
            "runway_out_of_service": self.runway_out_of_service,
            "recent_weather": self.weather_events[-3:],
            "audit_log": self.audit_log.recent(15),
            "plane_count": len(self.planes),
        }
