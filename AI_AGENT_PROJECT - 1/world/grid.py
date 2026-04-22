from __future__ import annotations

import numpy as np

from world.entities import CellType


class Grid:
    def __init__(self, width: int, height: int, seed: int | None = None) -> None:
        self.width = width
        self.height = height
        # Isolate randomness per-grid so callers aren't affected by global random state.
        self._rng = np.random.default_rng(seed)
        self._cells = np.full((height, width), CellType.EMPTY.value, dtype=np.int8)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def get(self, x: int, y: int) -> CellType:
        if not self.in_bounds(x, y):
            raise IndexError(f"({x},{y}) out of bounds")
        return CellType(int(self._cells[y, x]))

    def set(self, x: int, y: int, t: CellType) -> None:
        if not self.in_bounds(x, y):
            raise IndexError(f"({x},{y}) out of bounds")
        self._cells[y, x] = t.value

    def random_empty_cell(self) -> tuple[int, int]:
        empties = np.argwhere(self._cells == CellType.EMPTY.value)
        if len(empties) == 0:
            raise RuntimeError("No empty cell available")
        row, col = empties[self._rng.integers(len(empties))]
        return int(col), int(row)

    def populate(
        self,
        num_inner_walls: int,
        num_food: int,
        num_water: int,
        num_hazards: int,
    ) -> None:
        self._place_border_walls()
        self._place_inner_walls(num_inner_walls)
        self._place_entities(CellType.FOOD, num_food)
        self._place_entities(CellType.WATER, num_water)
        self._place_entities(CellType.HAZARD, num_hazards)

    def _place_border_walls(self) -> None:
        self._cells[0, :] = CellType.WALL.value
        self._cells[-1, :] = CellType.WALL.value
        self._cells[:, 0] = CellType.WALL.value
        self._cells[:, -1] = CellType.WALL.value

    def _place_inner_walls(self, n: int) -> None:
        self._place_entities(CellType.WALL, n)

    def _place_entities(self, cell_type: CellType, n: int) -> None:
        if n <= 0:
            return
        empties = np.argwhere(self._cells == CellType.EMPTY.value)
        # Exclude the absolute border (already walls); argwhere already does so.
        if len(empties) == 0:
            return
        take = min(n, len(empties))
        idx = self._rng.choice(len(empties), size=take, replace=False)
        for row, col in empties[idx]:
            self._cells[row, col] = cell_type.value

    def count(self, cell_type: CellType) -> int:
        return int(np.count_nonzero(self._cells == cell_type.value))

    def spawn_one(self, cell_type: CellType) -> tuple[int, int] | None:
        """Place one cell of this type at a random EMPTY location. None if world is full."""
        empties = np.argwhere(self._cells == CellType.EMPTY.value)
        if len(empties) == 0:
            return None
        row, col = empties[self._rng.integers(len(empties))]
        self._cells[row, col] = cell_type.value
        return int(col), int(row)

    def snapshot_full_state(self) -> dict:
        return {
            "cells": self._cells.tolist(),
            "width": self.width,
            "height": self.height,
            "counts": {
                "FOOD":   self.count(CellType.FOOD),
                "WATER":  self.count(CellType.WATER),
                "HAZARD": self.count(CellType.HAZARD),
                "WALL":   self.count(CellType.WALL),
                "EMPTY":  self.count(CellType.EMPTY),
            },
            "rng_state": self._rng.bit_generator.state,
        }

    def maybe_respawn(
        self,
        tick: int,
        *,
        food_interval: int,
        food_cap: int,
        water_interval: int,
        water_cap: int,
    ) -> list[tuple[CellType, int, int]]:
        """At tick boundaries, top up FOOD/WATER toward caps. Returns spawns for logging."""
        spawns: list[tuple[CellType, int, int]] = []
        if tick <= 0:
            return spawns
        if food_interval and tick % food_interval == 0 and self.count(CellType.FOOD) < food_cap:
            pos = self.spawn_one(CellType.FOOD)
            if pos is not None:
                spawns.append((CellType.FOOD, pos[0], pos[1]))
        if water_interval and tick % water_interval == 0 and self.count(CellType.WATER) < water_cap:
            pos = self.spawn_one(CellType.WATER)
            if pos is not None:
                spawns.append((CellType.WATER, pos[0], pos[1]))
        return spawns
