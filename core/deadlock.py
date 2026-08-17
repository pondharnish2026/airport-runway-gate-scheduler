"""
core/deadlock.py

Deadlock scenario: two planes each HOLD a resource the other one NEEDS,
with no alternate resource available (e.g. Plane A holds the only free gate
and needs the single runway; Plane B holds the runway and needs that same
gate to taxi clear). This is a classic circular-wait deadlock.

Two strategies are implemented, selectable at call time:

  1. Banker's-algorithm-style AVOIDANCE:
     before granting a resource request, simulate whether the resulting
     state is "safe" (i.e. every plane can eventually finish). If not,
     the request is deferred rather than granted.

  2. PREEMPTION resolution:
     if a deadlock is already detected (circular wait exists), forcibly
     preempt the lowest-priority plane's held resource (send it back to a
     holding pattern) to break the cycle.
"""


class ResourceAllocationGraph:
    """
    Tracks, per resource id: who currently HOLDS it, and per plane: what
    resource it is REQUESTING. A cycle in the resulting bipartite graph
    (plane -> requested resource -> holder plane -> ...) indicates deadlock.
    """

    def __init__(self):
        self.holds = {}      # resource_id -> plane_id
        self.requests = {}   # plane_id -> resource_id

    def set_hold(self, resource_id, plane_id):
        self.holds[resource_id] = plane_id

    def clear_hold(self, resource_id):
        self.holds.pop(resource_id, None)

    def set_request(self, plane_id, resource_id):
        self.requests[plane_id] = resource_id

    def clear_request(self, plane_id):
        self.requests.pop(plane_id, None)

    def find_cycle(self):
        """
        Walk plane -> requested_resource -> holding_plane -> requested_resource...
        Returns the list of plane_ids in the cycle, or None if no cycle exists.
        """
        for start_plane in list(self.requests.keys()):
            path = []
            current = start_plane
            while current is not None:
                if current in path:
                    return path[path.index(current):]
                path.append(current)
                if current not in self.requests:
                    break  # this plane isn't waiting on anything -> no cycle from here
                needed_resource = self.requests[current]
                holder = self.holds.get(needed_resource)
                if holder is None:
                    break  # resource is free, no wait -> no cycle from here
                current = holder
        return None


class DeadlockResolver:
    def __init__(self, audit_log=None):
        self.graph = ResourceAllocationGraph()
        self.deadlocks_detected = 0
        self.audit_log = audit_log

    def would_be_safe(self, plane_id, resource_id, available_resources: set) -> bool:
        """
        Simplified Banker's-style safety check: granting resource_id to
        plane_id is 'safe' if that resource is currently free OR the plane
        currently holding it has no outstanding request of its own (i.e.
        granting won't create/extend a wait cycle).
        """
        holder = self.graph.holds.get(resource_id)
        if holder is None or resource_id in available_resources:
            return True
        # if the holder itself is waiting on something the requester holds -> unsafe (would cycle)
        holder_needs = self.graph.requests.get(holder)
        if holder_needs and self.graph.holds.get(holder_needs) == plane_id:
            return False
        return True

    def request(self, plane_id, resource_id, available_resources: set) -> bool:
        """Returns True if granted, False if deferred (unsafe)."""
        if self.would_be_safe(plane_id, resource_id, available_resources):
            self.graph.clear_request(plane_id)
            self.graph.set_hold(resource_id, plane_id)
            if self.audit_log:
                self.audit_log.log("DEADLOCK_AVOIDANCE", f"Granted {resource_id} to plane {plane_id} (safe)")
            return True
        self.graph.set_request(plane_id, resource_id)
        if self.audit_log:
            self.audit_log.log("DEADLOCK_AVOIDANCE",
                                f"Deferred {resource_id} for plane {plane_id} (would be unsafe)")
        return False

    def detect_and_resolve(self, planes_by_id, priority_lookup):
        """
        Check for an existing circular wait. If found, preempt the
        lowest-priority (i.e. least urgent / highest number) plane in the
        cycle: force-release its held resource so the cycle breaks.
        Returns the callsign of the preempted plane, or None.
        """
        cycle = self.graph.find_cycle()
        if not cycle:
            return None
        self.deadlocks_detected += 1
        # pick the plane in the cycle with the lowest urgency (highest priority number)
        victim = max(cycle, key=lambda pid: priority_lookup(pid))
        # release everything the victim holds
        released = [r for r, holder in list(self.graph.holds.items()) if holder == victim]
        for r in released:
            self.graph.clear_hold(r)
        self.graph.clear_request(victim)
        if self.audit_log:
            plane = planes_by_id.get(victim)
            name = plane.callsign if plane else victim
            self.audit_log.log("DEADLOCK_RESOLVER",
                                f"DEADLOCK DETECTED: cycle {cycle} — preempting {name}, "
                                f"releasing {released}, sent to holding pattern")
        return victim

    def to_dict(self):
        return {
            "holds": dict(self.graph.holds),
            "requests": dict(self.graph.requests),
            "deadlocks_detected": self.deadlocks_detected,
        }
