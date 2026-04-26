"""Shared agent-layer data types.

Kept in a separate module so Brain, Senses, and future memory/sleep
components can share small immutable records without pulling in each
other's logic.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from agent.body import Direction


# Angle assigned to each facing in the SCREEN angle convention
# (see CONVENTIONS.md §2 and Grid.raycast docstring):
#     dx = cos(a), dy = sin(a);  +y is SOUTH (downward).
# Shared between Senses (eye angle) and Brain (bearing → facing relative).
_FACING_TO_ANGLE: dict[Direction, float] = {
    Direction.NORTH: -math.pi / 2,   # -y is UP (screen)
    Direction.EAST:   0.0,           # +x
    Direction.SOUTH:  math.pi / 2,   # +y is DOWN
    Direction.WEST:   math.pi,       # -x
}


@dataclass
class Target:
    """A seek target expressed in angular/distance coordinates.

    Replaces the Phase-1 grid-coordinate target. The brain no longer
    knows integer cells — it only has what the eyes report.

    bearing_rad is a *world-absolute* angle (same convention as
    Grid.raycast), so pursuit code must subtract the agent's facing
    angle to get a body-relative bearing.
    """
    type: str                # "WATER" | "FOOD"
    bearing_rad: float       # world-absolute
    distance: float          # cells — disparity estimate at last update
    ttl: int


@dataclass(frozen=True)
class VisionInput:
    """One eye's FOV sweep result.

    Rays are ordered LEFT → RIGHT in the eye's field of view
    (index 0 = leftmost ray, index N-1 = rightmost).
    """
    side: str                                    # "left" | "right"
    eye_world_pos: tuple[float, float]           # float grid coords
    facing_angle_rad: float                      # central ray angle
    rays: tuple[tuple[int, float], ...]           # N × (color_id, distance); UNKNOWN=6
    ray_angles_rad: tuple[float, ...]            # N absolute ray angles
