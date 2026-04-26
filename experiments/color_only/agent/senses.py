"""Sensory layer: turns world state into a Perception for the brain.

CP4 replaces the Phase-1 5×5 grid vision with binocular 1D raycasts.
`Senses` now owns a `VisionSystem` and delegates the geometric sweep
to it; its own job is to package the eye output together with
categorical internal-state levels.

The brain never touches grid coordinates directly — only the Perception
produced here. This keeps the agent's "experience" well-defined and
replaceable.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from agent.body import Body, DIRECTION_DELTA, Direction
from agent.types import VisionInput, _FACING_TO_ANGLE
from world.entities import CellType
from world.grid import Grid


STATE_LOW_THRESHOLD = 30.0
STATE_HIGH_THRESHOLD = 70.0


class StateLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True)
class Perception:
    """color_only Stage 1b: vision + 5-cell touch + internal state.

    Rays carry integer color IDs (EMPTY=0 … BED=5, UNKNOWN=6) instead of
    cell-type name strings, so the brain never sees semantic cell labels.

    Float state values (hunger_val / thirst_val / health_val) are included
    alongside the categorical StateLevel fields for precise delta calculations.

    Stage 1b adds 5-cell touch (self + 4 absolute-direction neighbors).
    Brain uses neighbor colors to look up Passability and avoid blocked turns.
    """
    left: VisionInput
    right: VisionInput
    hunger: StateLevel
    thirst: StateLevel
    health: StateLevel
    hunger_val: float        # body.hunger raw value (0-100)
    thirst_val: float
    health_val: float
    last_action_success: bool
    current_color: int       # grid.get(body.x, body.y).value — never UNKNOWN(6)
    # Stage 1b: 5-cell touch.  touch_self == current_color (kept explicit).
    # Out-of-bounds neighbors map to WALL(1).
    touch_self: int
    touch_north: int
    touch_south: int
    touch_east: int
    touch_west: int


def categorize_state(value: float) -> StateLevel:
    # MD: 0~30 LOW, 30~70 MEDIUM, 70~100 HIGH. Boundaries inclusive on the lower side.
    if value < STATE_LOW_THRESHOLD:
        return StateLevel.LOW
    if value < STATE_HIGH_THRESHOLD:
        return StateLevel.MEDIUM
    return StateLevel.HIGH


def _right_vec(facing: Direction) -> tuple[int, int]:
    dx, dy = DIRECTION_DELTA[facing]
    # 90° clockwise: (dx, dy) -> (-dy, dx). NORTH (0,-1) -> (1,0) ✓
    return (-dy, dx)


def _eye_world_pos(
    body: Body,
    local_offset: tuple[float, float],   # (lateral, forward) in agent-local cells
) -> tuple[float, float]:
    """Rotate an agent-local eye offset into world coordinates.

    Uses existing DIRECTION_DELTA (forward unit vector) and _right_vec
    (90° CW rotation) so all four facings work without special casing.
    +lateral is the agent's RIGHT; the LEFT eye has negative lateral.
    """
    lateral, forward = local_offset
    fx, fy = DIRECTION_DELTA[body.facing]
    rx, ry = _right_vec(body.facing)
    cx = body.x + 0.5
    cy = body.y + 0.5
    return (cx + forward * fx + lateral * rx,
            cy + forward * fy + lateral * ry)


class VisionSystem:
    """Binocular raycasting sensor.

    Pure read: never mutates the grid, never touches RNG, never writes
    to the session log. Safe to call every render frame without
    affecting experiment-mode reproducibility.
    """

    def __init__(
        self,
        *,
        fov_degrees: float,
        rays_per_eye: int,
        max_distance: float,
        step_size: float,
        left_offset: tuple[float, float],
        right_offset: tuple[float, float],
    ) -> None:
        self._fov_rad = math.radians(fov_degrees)
        self._n = rays_per_eye
        self._max = max_distance
        self._step = step_size
        self._offsets = {"left": left_offset, "right": right_offset}

    def perceive_monocular(
        self, body: Body, grid: Grid, side: str = "left",
    ) -> VisionInput:
        offset = self._offsets[side]
        eye = _eye_world_pos(body, offset)
        facing_angle = _FACING_TO_ANGLE[body.facing]
        half = self._fov_rad / 2.0
        step = self._fov_rad / self._n
        rays: list[tuple[int, float]] = []
        angles: list[float] = []
        for i in range(self._n):
            # (i + 0.5) centers each sample inside its angular bin → left/right symmetric.
            a = facing_angle - half + (i + 0.5) * step
            name, dist = grid.raycast(eye, a, self._max, step_size=self._step)
            color_id = CellType[name].value   # EMPTY→0, WALL→1, …, BED→5, UNKNOWN→6
            rays.append((color_id, dist))
            angles.append(a)
        return VisionInput(
            side=side,
            eye_world_pos=eye,
            facing_angle_rad=facing_angle,
            rays=tuple(rays),
            ray_angles_rad=tuple(angles),
        )

    def perceive(self, body: Body, grid: Grid) -> tuple[VisionInput, VisionInput]:
        """Binocular sweep — both eyes share facing angle and FOV but use
        different eye world positions, producing parallax.

        Returns (left, right) in that fixed order; index 0 of each VisionInput
        is still the leftmost ray in that eye's own FOV.
        """
        return (
            self.perceive_monocular(body, grid, side="left"),
            self.perceive_monocular(body, grid, side="right"),
        )


class Senses:
    """Packages VisionSystem output with categorical internal-state levels.

    CP4: no more 5×5 sampling or rear glimpse — the brain now operates
    directly on the binocular ray arrays.
    """

    def __init__(self, vision_system: VisionSystem) -> None:
        self._vision = vision_system

    def perceive(self, body: Body, grid: Grid) -> Perception:
        left, right = self._vision.perceive(body, grid)

        def _t(dx: int, dy: int) -> int:
            x, y = body.x + dx, body.y + dy
            if not grid.in_bounds(x, y):
                return CellType.WALL.value   # OOB → treat as wall (defensive)
            return grid.get(x, y).value

        self_color = grid.get(body.x, body.y).value
        return Perception(
            left=left,
            right=right,
            hunger=categorize_state(body.hunger),
            thirst=categorize_state(body.thirst),
            health=categorize_state(body.health),
            hunger_val=body.hunger,
            thirst_val=body.thirst,
            health_val=body.health,
            last_action_success=body.last_action_success,
            current_color=self_color,
            touch_self=self_color,
            touch_north=_t(0, -1),
            touch_south=_t(0, +1),
            touch_east=_t(+1, 0),
            touch_west=_t(-1, 0),
        )
