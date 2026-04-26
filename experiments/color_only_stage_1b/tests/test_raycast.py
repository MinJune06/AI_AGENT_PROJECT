"""Unit tests for Grid.raycast() — Phase 2a Checkpoint 1.

Runs with stdlib unittest to avoid a pytest dependency:
    python -m unittest tests.test_raycast -v

No pygame, no agent/brain imports — Grid is standalone.
"""
from __future__ import annotations

import math
import unittest

from world.entities import CellType
from world.grid import Grid


STEP = 0.1  # must match Grid.raycast default


def _make_empty_grid(w: int = 20, h: int = 20) -> Grid:
    """Grid with no border walls and no entities. Ray tests set their own cells."""
    return Grid(w, h, seed=0)


class RaycastTests(unittest.TestCase):
    # --- (a) empty grid, 4 directions -------------------------------------

    def test_empty_grid_returns_unknown(self):
        grid = _make_empty_grid()
        origin = (10.5, 10.5)
        max_d = 5.0
        # (angle, label)
        cases = [
            (0.0, "EAST"),
            (math.pi / 2, "SOUTH"),
            (math.pi, "WEST"),
            (-math.pi / 2, "NORTH"),
        ]
        for angle, label in cases:
            with self.subTest(direction=label):
                cell, dist = grid.raycast(origin, angle, max_d)
                self.assertEqual(cell, "UNKNOWN")
                self.assertAlmostEqual(dist, max_d, places=9)

    # --- (b) frontal wall, cardinal distance ------------------------------

    def test_frontal_wall_distance(self):
        grid = _make_empty_grid()
        grid.set(10, 5, CellType.WALL)  # wall cell spans x∈[10,11), y∈[5,6)
        cell, dist = grid.raycast((5.5, 5.5), 0.0, 10.0)
        self.assertEqual(cell, "WALL")
        # Ideal distance to wall's near edge is 4.5; linear stepping rounds up
        # to the step at which floor(x)==10, so expect 4.5 <= d <= 4.5 + STEP.
        self.assertGreaterEqual(dist, 4.5 - 1e-9)
        self.assertLessEqual(dist, 4.5 + STEP + 1e-9)

    # --- (c) diagonal, euclidean distance ---------------------------------

    def test_diagonal_euclidean_distance(self):
        grid = _make_empty_grid()
        grid.set(8, 8, CellType.WALL)
        cell, dist = grid.raycast((5.5, 5.5), math.pi / 4, 10.0)
        self.assertEqual(cell, "WALL")
        expected = math.hypot(2.5, 2.5)  # ≈ 3.5355
        self.assertGreaterEqual(dist, expected - 1e-9)
        self.assertLessEqual(dist, expected + STEP + 1e-9)

    # --- (d) closer food occludes farther wall ----------------------------

    def test_food_detected_before_wall(self):
        grid = _make_empty_grid()
        grid.set(8, 5, CellType.FOOD)
        grid.set(12, 5, CellType.WALL)
        cell, dist = grid.raycast((5.5, 5.5), 0.0, 10.0)
        self.assertEqual(cell, "FOOD")
        self.assertGreaterEqual(dist, 2.5 - 1e-9)
        self.assertLessEqual(dist, 2.5 + STEP + 1e-9)

    # --- (e) max_distance boundary ----------------------------------------

    def test_exact_max_distance_boundary(self):
        grid = _make_empty_grid()
        grid.set(15, 5, CellType.WALL)  # near edge at x=15 → distance 9.5
        # Below the wall's distance: cannot see it.
        cell_short, dist_short = grid.raycast((5.5, 5.5), 0.0, 9.0)
        self.assertEqual(cell_short, "UNKNOWN")
        self.assertAlmostEqual(dist_short, 9.0, places=9)
        # At/past the wall's distance: see it.
        cell_long, dist_long = grid.raycast((5.5, 5.5), 0.0, 10.0)
        self.assertEqual(cell_long, "WALL")
        self.assertGreaterEqual(dist_long, 9.5 - 1e-9)
        self.assertLessEqual(dist_long, 9.5 + STEP + 1e-9)

    # --- (f) origin cell is not detected ----------------------------------

    def test_origin_cell_not_detected(self):
        grid = _make_empty_grid()
        grid.set(5, 5, CellType.FOOD)  # origin sits inside a FOOD cell
        # Shooting east from inside (5,5) with a short max → no other cell hit.
        cell, dist = grid.raycast((5.5, 5.5), 0.0, 3.0)
        self.assertEqual(cell, "UNKNOWN")
        self.assertAlmostEqual(dist, 3.0, places=9)


if __name__ == "__main__":
    unittest.main()
