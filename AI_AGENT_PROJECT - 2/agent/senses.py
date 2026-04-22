"""Sensory layer: turns world state into a Perception object for the brain.

The brain never touches grid coordinates directly — only the structured
Perception produced here. This keeps the "experience" of the agent
well-defined and replaceable (e.g. different vision geometries later).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from agent.body import Action, Body, DIRECTION_DELTA, Direction
from world.entities import CellType
from world.grid import Grid


# --- Geometry ---

FRONT_DEPTH = 5         # cells forward
FRONT_SIDE = 2          # cells left/right (total width = 2*SIDE + 1 = 5)
REAR_DEPTH = 3
REAR_SIDE = 1

STATE_LOW_THRESHOLD = 30.0
STATE_HIGH_THRESHOLD = 70.0


class StateLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True)
class Perception:
    # Each cell is a CellType.name string (e.g. "EMPTY", "WALL", ..., "UNKNOWN").
    vision: list[list[str]]                    # 5x5, row 0 = farthest, row 4 = nearest
    rear_glimpse: list[list[str]] | None       # 3x3 or None (only when last action was GLANCE_BACK)
    visible_cells: list[tuple[int, int]]       # grid coords of *visible* (non-UNKNOWN) front cells
    rear_visible_cells: list[tuple[int, int]]  # same for rear (empty when rear_glimpse is None)
    hunger: StateLevel
    thirst: StateLevel
    health: StateLevel
    last_action_success: bool
    current_cell: str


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


def _reverse(facing: Direction) -> Direction:
    return Direction((int(facing) + 2) % 4)


def _bresenham(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    points: list[tuple[int, int]] = []
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    x, y = x0, y0
    while True:
        points.append((x, y))
        if x == x1 and y == y1:
            return points
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy


def _blocked(grid: Grid, ax: int, ay: int, tx: int, ty: int) -> bool:
    # Target itself is allowed to be a WALL (that's what the agent sees).
    # Only *intermediate* walls block the line of sight.
    line = _bresenham(ax, ay, tx, ty)
    for x, y in line[1:-1]:
        if not grid.in_bounds(x, y) or grid.get(x, y) is CellType.WALL:
            return True
    return False


def _sample_patch(
    grid: Grid,
    ax: int,
    ay: int,
    facing: Direction,
    depth: int,
    side: int,
) -> tuple[list[list[str]], list[tuple[int, int]]]:
    fx, fy = DIRECTION_DELTA[facing]
    rx, ry = _right_vec(facing)
    rows = depth
    cols = 2 * side + 1
    cells = [[CellType.UNKNOWN.name for _ in range(cols)] for _ in range(rows)]
    visible: list[tuple[int, int]] = []

    for row in range(rows):
        f = depth - row  # row 0 = farthest, last row = nearest (f=1)
        for col in range(cols):
            s = col - side
            tx = ax + fx * f + rx * s
            ty = ay + fy * f + ry * s
            if not grid.in_bounds(tx, ty) or _blocked(grid, ax, ay, tx, ty):
                continue  # stays UNKNOWN
            cells[row][col] = grid.get(tx, ty).name
            visible.append((tx, ty))
    return cells, visible


class Senses:
    def perceive(self, body: Body, grid: Grid) -> Perception:
        front, front_visible = _sample_patch(
            grid, body.x, body.y, body.facing, FRONT_DEPTH, FRONT_SIDE
        )

        rear_cells: list[list[str]] | None = None
        rear_visible: list[tuple[int, int]] = []
        if body.last_action is Action.GLANCE_BACK:
            rear_cells, rear_visible = _sample_patch(
                grid, body.x, body.y, _reverse(body.facing), REAR_DEPTH, REAR_SIDE
            )

        return Perception(
            vision=front,
            rear_glimpse=rear_cells,
            visible_cells=front_visible,
            rear_visible_cells=rear_visible,
            hunger=categorize_state(body.hunger),
            thirst=categorize_state(body.thirst),
            health=categorize_state(body.health),
            last_action_success=body.last_action_success,
            current_cell=grid.get(body.x, body.y).name,
        )
