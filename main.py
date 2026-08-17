"""
main.py

Console demo of the Airport Runway/Gate Scheduler. Runs a scripted
simulation that exercises every OS-concept module and prints readable
output, so you can see (and screenshot, for your report) each mechanism
firing:

  - process/CPU scheduling  (priority + aging)
  - memory allocation       (best-fit gates, fragmentation)
  - disk-to-register path   (manifest cache hits/misses)
  - I/O interrupts          (weather, sensor faults)
  - protection & security   (spoofed clearance rejection)
  - deadlock                (circular wait detection + preemption)

Run: python main.py
"""

import time
from core.airport import Airport
from core.scheduler import SchedulingPolicy


def banner(text):
    print("\n" + "=" * 70)
    print(text)
    print("=" * 70)


def print_state(airport: Airport):
    state = airport.to_dict()
    sched = state["scheduler"]
    print(f"\n--- TICK {state['tick']} | policy={sched['policy']} | planes tracked={state['plane_count']} ---")
    print("Runways:")
    for r in sched["runways"]:
        status = f"landing {r['plane']} ({r['ticks_remaining']} ticks left)" if r["busy"] else "free"
        print(f"  {r['runway_id']}: {status}")
    if state["runway_out_of_service"]:
        print(f"  OUT OF SERVICE: {state['runway_out_of_service']}")
    print(f"Waiting queue ({len(sched['waiting_queue'])}): " +
          ", ".join(f"{p['callsign']}(prio={p['priority']},fuel={p['fuel_level']},wait={p['wait_ticks']})"
                    for p in sched["waiting_queue"]) or "  (empty)")
    print(f"Scheduler stats: {sched['stats']}")

    gates = state["gates"]
    print("Gates: " + ", ".join(f"{g['gate_id']}[{g['size']}]={g['occupied_by'] or '-'}" for g in gates["gates"]))
    if gates["holding_pattern"]:
        print(f"  Holding pattern (no gate yet): {[p['callsign'] for p in gates['holding_pattern']]}")
    print(f"  Fragmentation events so far: {gates['fragmentation_events']}")

    storage = state["storage"]
    print(f"Manifest cache: {storage['cache']}")

    sec = state["security"]
    print(f"Security: unauthorized clearance attempts rejected so far = {sec['rejected_count']}")


def print_recent_log(airport: Airport, n=8):
    print(f"\nRecent audit log (last {n}):")
    for entry in airport.audit_log.recent(n):
        print(f"  [{entry['source']:>18}] {entry['message']}")


def main():
    airport = Airport(policy=SchedulingPolicy.PRIORITY_AGING)

    banner("PHASE 1-2: seeding initial traffic + priority/aging scheduling")
    for _ in range(4):
        airport.spawn_plane()
    for _ in range(4):
        airport.tick()
    print_state(airport)

    banner("PHASE 3: gate allocation + fragmentation demo")
    # force a large plane in while only small gates are likely free
    airport.spawn_plane(callsign="BIG777", size="large", priority=2)
    for _ in range(3):
        airport.tick()
    print_state(airport)
    print_recent_log(airport, 6)

    banner("PHASE 4: disk-to-register / cache demo")
    # request the same manifest twice: first is a disk miss, second a cache hit
    airport.flight_records.get_manifest("UAL100")
    record, hit, latency = airport.flight_records.get_manifest("UAL100")
    print(f"Second lookup of UAL100 -> cache hit={hit}, latency={latency}ms, record={record}")

    banner("PHASE 5-6: I/O interrupt + security demo")
    print("Injecting a low-fuel emergency landing request...")
    cs = airport.inject_emergency()
    print(f"  emergency plane: {cs}")
    print("Injecting a spoofed/unauthorized clearance attempt...")
    spoofed_target = airport.inject_spoofed_clearance()
    print(f"  spoofed target: {spoofed_target}")
    for _ in range(2):
        airport.tick()
    print_state(airport)
    print_recent_log(airport, 8)

    banner("PHASE 7: deadlock scenario (circular wait) + preemption resolution")
    result = airport.trigger_deadlock_demo()
    print(f"Deadlock demo result: {result}")
    print_recent_log(airport, 4)

    banner("Running 10 more ticks of general traffic...")
    for _ in range(10):
        airport.tick()
    print_state(airport)

    banner("Final scheduler stats (compare vs FCFS by re-running with SchedulingPolicy.FCFS)")
    print(airport.scheduler.stats())


if __name__ == "__main__":
    main()
