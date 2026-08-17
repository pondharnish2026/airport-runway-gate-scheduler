"""
Global configuration for the Airport Runway/Gate Scheduler simulation.
Tweak these to change simulation behaviour without touching core logic.
"""

# --- Simulation timing ---
TICK_SECONDS = 1.0          # real seconds per simulated tick (web/console)
AGING_THRESHOLD = 5         # ticks a plane can wait before priority is boosted
AGING_BOOST = 2             # how much priority improves per aging step (lower number = higher prio)

# --- Runways ---
NUM_RUNWAYS = 2

# --- Gates: (gate_id, size) — size in {"small", "medium", "large"} ---
GATES = [
    ("G1", "small"),
    ("G2", "small"),
    ("G3", "medium"),
    ("G4", "medium"),
    ("G5", "large"),
]

# Plane size must be <= gate size to dock (best-fit allocation)
SIZE_ORDER = {"small": 1, "medium": 2, "large": 3}

# --- Priority levels (lower = more urgent) ---
PRIORITY_EMERGENCY = 0
PRIORITY_LOW_FUEL = 1
PRIORITY_NORMAL = 5

# --- Cache ---
CACHE_CAPACITY = 3           # number of flight manifests kept in fast cache (LRU)
DISK_LATENCY_MS = 400        # simulated latency for an uncached ("disk") manifest fetch
CACHE_LATENCY_MS = 15        # simulated latency for a cached manifest fetch

# --- Security ---
AUTHORIZED_ROLES = {"ATC_TOWER", "ATC_SUPERVISOR"}

# --- Storage ---
DB_PATH = "data/airport.db"
