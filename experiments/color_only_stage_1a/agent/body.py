from __future__ import annotations

from enum import IntEnum

import config
from world.entities import CellType
from world.grid import Grid


class Direction(IntEnum):
    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3


class Action(IntEnum):
    IDLE = 0            # no input from user this tick
    MOVE_FORWARD = 1
    TURN_LEFT = 2
    TURN_RIGHT = 3
    EAT = 4
    DRINK = 5
    REST = 6
    GLANCE_BACK = 7     # spend this tick looking behind (no move, keeps facing)


# (dx, dy) in grid coords; +y is down (screen convention)
DIRECTION_DELTA: dict[Direction, tuple[int, int]] = {
    Direction.NORTH: (0, -1),
    Direction.EAST: (1, 0),
    Direction.SOUTH: (0, 1),
    Direction.WEST: (-1, 0),
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class Body:
    def __init__(self, x: int, y: int, facing: Direction = Direction.NORTH) -> None:
        self.x = x
        self.y = y
        self.facing = facing
        self.hunger = config.AGENT_START_HUNGER
        self.thirst = config.AGENT_START_THIRST
        self.health = config.AGENT_START_HEALTH
        self.age = 0
        self.food_eaten = 0
        self.water_drunk = 0
        self.last_action: Action = Action.IDLE
        self.last_action_success: bool = True

    @property
    def is_dead(self) -> bool:
        return self.health <= 0

    def step(self, grid: Grid, action: Action) -> None:
        self.last_action = action
        self.last_action_success = self._apply_action(grid, action)
        self.age += 1
        self._passive_tick(grid)

    def _apply_action(self, grid: Grid, action: Action) -> bool:
        if action is Action.MOVE_FORWARD:
            return self._move_forward(grid)
        if action is Action.TURN_LEFT:
            self.facing = Direction((int(self.facing) - 1) % 4)
            return True
        if action is Action.TURN_RIGHT:
            self.facing = Direction((int(self.facing) + 1) % 4)
            return True
        if action is Action.EAT:
            return self._eat(grid)
        if action is Action.DRINK:
            return self._drink(grid)
        if action is Action.REST:
            return self._rest()
        if action is Action.GLANCE_BACK:
            # No movement, no turn. Senses layer detects this action
            # to attach a rear_glimpse to this tick's Perception.
            return True
        return True  # IDLE

    def _move_forward(self, grid: Grid) -> bool:
        dx, dy = DIRECTION_DELTA[self.facing]
        nx, ny = self.x + dx, self.y + dy
        if not grid.in_bounds(nx, ny) or grid.get(nx, ny) is CellType.WALL:
            return False
        self.x, self.y = nx, ny
        return True

    def _eat(self, grid: Grid) -> bool:
        """Unified consume action: handles both FOOD (hunger) and WATER (thirst).

        Brain uses only Action.EAT in Stage 0 — no distinction between solid/liquid.
        """
        cell = grid.get(self.x, self.y)
        if cell is CellType.FOOD:
            self.hunger = _clamp(self.hunger - config.EAT_RESTORE, 0, 100)
            grid.set(self.x, self.y, CellType.EMPTY)
            self.food_eaten += 1
            return True
        if cell is CellType.WATER:
            self.thirst = _clamp(self.thirst - config.DRINK_RESTORE, 0, 100)
            grid.set(self.x, self.y, CellType.EMPTY)
            self.water_drunk += 1
            return True
        return False

    def _drink(self, grid: Grid) -> bool:
        if grid.get(self.x, self.y) is not CellType.WATER:
            return False
        self.thirst = _clamp(self.thirst - config.DRINK_RESTORE, 0, 100)
        grid.set(self.x, self.y, CellType.EMPTY)
        self.water_drunk += 1
        return True

    def _rest(self) -> bool:
        # MD: REST only meaningful when hunger and thirst are both below the cap.
        if self.hunger > config.REST_STATE_CAP or self.thirst > config.REST_STATE_CAP:
            return False
        self.health = _clamp(self.health + config.REST_HEALTH_GAIN, 0, 100)
        return True

    def _passive_tick(self, grid: Grid) -> None:
        self.hunger = _clamp(self.hunger + config.HUNGER_PER_TICK, 0, 100)
        self.thirst = _clamp(self.thirst + config.THIRST_PER_TICK, 0, 100)
        if self.hunger > config.HEALTH_DRAIN_THRESHOLD or self.thirst > config.HEALTH_DRAIN_THRESHOLD:
            self.health = _clamp(self.health - config.HEALTH_DRAIN_PER_TICK, 0, 100)
        if grid.get(self.x, self.y) is CellType.HAZARD:
            self.health = _clamp(self.health - config.HAZARD_DAMAGE_PER_TICK, 0, 100)
        if grid.get(self.x, self.y) is CellType.BED:
            self.health = _clamp(self.health + config.BED_HEAL_RATE, 0, 100)
