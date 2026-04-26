"""Session-level JSONL log writer. One line per tick + death/respawn events.

CP4 schema (replaces Phase-1 5×5):
  - tick entry:
      {"tick", "perception": {"left_rays", "right_rays", "ray_angles_rad", ...},
       "action", "reasoning", "success", "state_after",
       ["target_debug": {...}]?}
  - event entry:   {"event", "tick", ...}  # death, respawn, reset

File path: ``logs/session_YYYYMMDD_HHMMSS.jsonl``. Opened at construction,
closed via ``close()`` or context-manager exit. Flushed per write so a crash
mid-run still leaves a readable log.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from agent.body import Action, Body
from agent.senses import Perception
from world.grid import Grid


def _perception_to_dict(p: Perception) -> dict[str, Any]:
    return {
        "left_rays":  [[color_id, dist] for color_id, dist in p.left.rays],
        "right_rays": [[color_id, dist] for color_id, dist in p.right.rays],
        # Left and right eyes share the same set of angles (same facing + FOV).
        "ray_angles_rad": list(p.left.ray_angles_rad),
        "hunger": p.hunger.value,
        "thirst": p.thirst.value,
        "health": p.health.value,
        "hunger_val": round(p.hunger_val, 3),
        "thirst_val": round(p.thirst_val, 3),
        "health_val": round(p.health_val, 3),
        "last_action_success": p.last_action_success,
        "current_color": p.current_color,   # int color_id
        "touch": {
            "self":  p.touch_self,
            "north": p.touch_north,
            "south": p.touch_south,
            "east":  p.touch_east,
            "west":  p.touch_west,
        },
    }


def _state_after(body: Body) -> dict[str, Any]:
    return {
        "hunger": round(body.hunger, 3),
        "thirst": round(body.thirst, 3),
        "health": round(body.health, 3),
        "position": [body.x, body.y],
        "facing": body.facing.name,
        "age": body.age,
    }


def infer_death_cause(body: Body, current_color: int) -> str:
    from world.entities import CellType
    reasons: list[str] = []
    if body.hunger >= 80:
        reasons.append("hunger")
    if body.thirst >= 80:
        reasons.append("thirst")
    if current_color == CellType.HAZARD.value:   # == 4
        reasons.append("hazard")
    return "+".join(reasons) if reasons else "unknown"


class SessionLog:
    def __init__(self, logs_dir: Path | str = "logs") -> None:
        self._dir = Path(logs_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = self._dir / f"session_{stamp}.jsonl"
        self._fh = self.path.open("w", encoding="utf-8")

    def log_tick(
        self,
        tick: int,
        perception: Perception,
        action: Action,
        reasoning: str,
        body: Body,
        *,
        brain: Any = None,
        grid: Grid | None = None,
    ) -> None:
        entry: dict[str, Any] = {
            "tick": tick,
            "perception": _perception_to_dict(perception),
            "action": action.name,
            "reasoning": reasoning,
            "success": perception.last_action_success,
            "state_after": _state_after(body),
        }
        # Optional CP4 ground-truth debug block for the committed target.
        if brain is not None and grid is not None and getattr(brain, "current_target", None) is not None:
            tgt = brain.current_target
            gt_name, gt_dist = grid.raycast(
                (body.x + 0.5, body.y + 0.5),
                tgt.bearing_rad,
                20.0,
            )
            entry["target_debug"] = {
                "type": tgt.type,
                "bearing_rad": tgt.bearing_rad,
                "estimated_distance": tgt.distance,
                "ground_truth_cells": gt_dist,
                "ground_truth_hit": gt_name,
                "ttl": tgt.ttl,
            }
        self._write(entry)

    def log_event(self, event: str, tick: int, **extra: Any) -> None:
        self._write({"event": event, "tick": tick, **extra})

    def log_death(self, tick: int, body: Body, cause: str) -> None:
        self.log_event(
            "death",
            tick,
            cause=cause,
            final_state=_state_after(body),
            food_eaten=body.food_eaten,
            water_drunk=body.water_drunk,
        )

    def log_respawn(self, tick: int, body: Body) -> None:
        self.log_event(
            "respawn",
            tick,
            pos=[body.x, body.y],
            facing=body.facing.name,
        )

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def _write(self, entry: dict[str, Any]) -> None:
        json.dump(entry, self._fh, ensure_ascii=False)
        self._fh.write("\n")
        self._fh.flush()

    def __enter__(self) -> "SessionLog":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
