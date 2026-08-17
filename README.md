# Airport Runway/Gate Scheduler — OS Concepts Simulation

A working simulation that maps core Operating Systems concepts onto an
airport: planes are processes, runways are the CPU, gates are memory
blocks, flight manifests live on "disk" behind a cache, and ATC is the
protection/security layer. See `report/os_concept_mapping.md` for the
full concept-by-concept breakdown you can use for your submission.

## What's implemented

- **Process/CPU scheduling** — FCFS, Priority, and Priority+Aging (starvation prevention), selectable live.
- **Memory management** — best-fit gate allocation with a real fragmentation-detection demo.
- **Storage / disk-to-register path** — SQLite-backed manifests behind an LRU cache, with simulated latency for cache hit vs. disk miss.
- **I/O subsystem** — interrupt-style events (weather alerts, runway sensor faults, radio requests) drained once per tick.
- **Protection & security** — role-based access control for landing clearance, with a full audit log and a spoofed-clearance rejection demo.
- **Deadlock** — a constructed circular-wait scenario (two planes each holding a resource the other needs), detected via a resource-allocation graph and resolved by preempting the lower-priority plane. A Banker's-algorithm-style safety check is also implemented for avoidance on ordinary requests.
- **Live web dashboard** — radar-style visualization of runways, gates, the queue, the cache, security, and the audit log, with buttons to inject every demo scenario.

## Project layout

```
airport-scheduler/
├── core/            # scheduler, gate manager, deadlock resolver, plane, events, clock
├── storage/          # SQLite "disk" + LRU cache + disk-to-register service
├── security/          # role-based auth + audit log
├── io_subsystem/       # sensors (interrupts) + radio request queue
├── web/                # Flask dashboard (app.py, templates/, static/)
├── tests/               # unit tests for scheduler, gates, deadlock
├── report/               # os_concept_mapping.md — use this for your writeup
├── config.py              # all tunable constants in one place
└── main.py                 # console demo, runs every module end-to-end
```

## Setup

```bash
pip install -r requirements.txt
```

## Run the console demo

Walks through every subsystem with readable printed output — good for a
quick correctness check or for screenshots/log excerpts in your report:

```bash
python main.py
```

## Run the live web dashboard

```bash
python -m web.app
```

Then open **http://127.0.0.1:5000**. The simulation runs automatically
(one tick per second). Use the buttons at the bottom to:

- **Inject Emergency** — spawns/escalates a plane to priority 0 and shows it preempt the queue.
- **Spoof Clearance** — sends an unauthorized clearance request; watch it get rejected in the audit log and the Security panel's counter increment.
- **Weather Alert** — fires a random weather interrupt.
- **Trigger Deadlock Demo** — manufactures the two-plane circular-wait scenario and shows the resolver preempt the lower-priority plane.
- **Spawn Plane** — adds another plane to the queue on demand.

You can also switch the scheduling policy (FCFS / Priority / Priority+Aging) live from the dropdown and watch average/max wait time in the Queue panel change.

## Run the tests

```bash
python tests/test_scheduler.py
python tests/test_gate_manager.py
python tests/test_deadlock.py
```

## Notes for your report

- `report/os_concept_mapping.md` has a ready-to-use table mapping every module to its exact OS concept/algorithm, a scheduling-policy comparison writeup, and a deadlock walkthrough.
- Re-run `main.py` with `SchedulingPolicy.FCFS` vs `.PRIORITY_AGING` in `Airport(policy=...)` to get concrete avg/max wait time numbers for a before/after comparison in your writeup.
- The audit log (`security/audit_log.py`) is your single source of truth for "prove it happened" evidence — every allocation, eviction, rejection, and preemption is timestamped there.
