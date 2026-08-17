"""
core/clock.py

Minimal discrete time-step engine. Everything in the simulation advances
one "tick" at a time, mirroring an OS scheduler's timer-interrupt-driven
time slices.
"""


class SimClock:
    def __init__(self):
        self.tick_count = 0

    def advance(self):
        self.tick_count += 1
        return self.tick_count
