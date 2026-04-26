"""Short-term ring-buffer memory (Phase 2b CP1).

Records four event types tied to grid positions:

    "ate"          -- EAT succeeded on this cell
    "drank"        -- DRINK succeeded on this cell
    "hazard_hit"   -- the agent is standing on a HAZARD at end-of-tick
    "move_blocked" -- MOVE_FORWARD failed (wall or boundary) from this cell

Reset is implicit: ``main.py`` creates a new ``Brain`` on every respawn,
so a fresh ``MemoryStore`` comes with it (per-life memory only). This
matches PHASE2B_TASK.md "생애 간 유지 없음".

Retrieval is a flat Manhattan-radius filter. No valence, no activation,
no decay -- deliberately minimal per PHASE2B_TASK.md "하지 말 것".
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Memory:
    position: tuple[int, int]
    tick: int
    event_type: str  # one of the four literals above


class MemoryStore:
    def __init__(self, capacity: int = 500) -> None:
        self.memories: deque[Memory] = deque(maxlen=capacity)

    def add(self, memory: Memory) -> None:
        self.memories.append(memory)

    def recent_at(
        self, position: tuple[int, int], radius: int = 3
    ) -> list[Memory]:
        x, y = position
        return [m for m in self.memories
                if abs(m.position[0] - x) <= radius
                and abs(m.position[1] - y) <= radius]

    def has_hazard_near(
        self, position: tuple[int, int], radius: int = 2
    ) -> bool:
        return any(m.event_type == "hazard_hit"
                   for m in self.recent_at(position, radius))

    def dump(self) -> list[dict]:
        return [{"pos": list(m.position), "tick": m.tick, "type": m.event_type}
                for m in self.memories]
