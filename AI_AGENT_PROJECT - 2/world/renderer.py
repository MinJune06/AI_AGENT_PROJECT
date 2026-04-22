from __future__ import annotations

from collections.abc import Iterable

import pygame

import config
from agent.body import Action, Body, Direction
from agent.brain import DecisionLog
from agent.senses import Perception
from world.entities import CellType
from world.grid import Grid


_CELL_FILL = {
    CellType.EMPTY: config.COLOR_EMPTY,
    CellType.WALL: config.COLOR_WALL,
    CellType.FOOD: config.COLOR_FOOD,
    CellType.WATER: config.COLOR_WATER,
    CellType.HAZARD: config.COLOR_HAZARD_FILL,
    CellType.UNKNOWN: config.COLOR_UNKNOWN,
}


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


class Renderer:
    def __init__(self, screen: pygame.Surface) -> None:
        self._screen = screen
        self._hud_font = pygame.font.SysFont("consolas", 16)
        self._hud_header_font = pygame.font.SysFont("consolas", 20, bold=True)
        # Reusable translucent surface for a single cell.
        self._overlay_cell = pygame.Surface(
            (config.CELL_SIZE, config.CELL_SIZE), flags=pygame.SRCALPHA
        )

    def clear(self) -> None:
        self._screen.fill(config.COLOR_BACKGROUND)

    # --- World ---

    def draw_grid(self, grid: Grid) -> None:
        for y in range(grid.height):
            for x in range(grid.width):
                cell = grid.get(x, y)
                # UNKNOWN never appears on the grid itself; guard just in case.
                self._draw_cell(x, y, cell)
        if config.DRAW_GRID_LINES:
            self._draw_grid_lines(grid)

    def _draw_cell(self, x: int, y: int, cell: CellType) -> None:
        rect = pygame.Rect(
            x * config.CELL_SIZE,
            y * config.CELL_SIZE,
            config.CELL_SIZE,
            config.CELL_SIZE,
        )
        pygame.draw.rect(self._screen, _CELL_FILL[cell], rect)
        if cell is CellType.HAZARD:
            pygame.draw.rect(self._screen, config.COLOR_HAZARD_BORDER, rect, width=2)

    def _draw_grid_lines(self, grid: Grid) -> None:
        w = grid.width * config.CELL_SIZE
        h = grid.height * config.CELL_SIZE
        for x in range(grid.width + 1):
            px = x * config.CELL_SIZE
            pygame.draw.line(self._screen, config.COLOR_GRID_LINE, (px, 0), (px, h))
        for y in range(grid.height + 1):
            py = y * config.CELL_SIZE
            pygame.draw.line(self._screen, config.COLOR_GRID_LINE, (0, py), (w, py))

    # --- Vision overlay ---

    def draw_vision_overlay(self, perception: Perception) -> None:
        self._overlay_cell.fill(config.COLOR_VISION_OVERLAY)
        for x, y in perception.visible_cells:
            self._screen.blit(self._overlay_cell, (x * config.CELL_SIZE, y * config.CELL_SIZE))
        if perception.rear_visible_cells:
            self._overlay_cell.fill(config.COLOR_REAR_OVERLAY)
            for x, y in perception.rear_visible_cells:
                self._screen.blit(self._overlay_cell, (x * config.CELL_SIZE, y * config.CELL_SIZE))

    # --- Agent ---

    def draw_agent(self, body: Body) -> None:
        cs = config.CELL_SIZE
        cx = body.x * cs + cs / 2
        cy = body.y * cs + cs / 2
        color = _lerp(config.COLOR_AGENT_WOUNDED, config.COLOR_AGENT_HEALTHY, body.health / 100)
        points = self._triangle_points(cx, cy, cs * 0.4, body.facing)
        pygame.draw.polygon(self._screen, color, points)
        pygame.draw.polygon(self._screen, (0, 0, 0), points, width=1)

    @staticmethod
    def _triangle_points(cx: float, cy: float, r: float, facing: Direction) -> list[tuple[float, float]]:
        if facing is Direction.NORTH:
            return [(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)]
        if facing is Direction.EAST:
            return [(cx + r, cy), (cx - r, cy - r), (cx - r, cy + r)]
        if facing is Direction.SOUTH:
            return [(cx, cy + r), (cx + r, cy - r), (cx - r, cy - r)]
        return [(cx - r, cy), (cx + r, cy + r), (cx + r, cy - r)]

    # --- HUD ---

    def draw_hud(
        self,
        body: Body,
        perception: Perception,
        *,
        paused: bool,
        tps: int,
        history: Iterable[DecisionLog],
        session_tick: int = 0,
        deaths: int = 0,
        log_path: str = "",
        food_count: int = 0,
        water_count: int = 0,
        food_cap: int = 0,
        water_cap: int = 0,
    ) -> None:
        x0 = config.WORLD_AREA_WIDTH
        rect = pygame.Rect(x0, 0, config.HUD_AREA_WIDTH, config.WINDOW_HEIGHT)
        pygame.draw.rect(self._screen, config.COLOR_BACKGROUND, rect)

        pad = 20
        y = pad
        y = self._blit_header(x0 + pad, y, "Embodied Agent")

        status = f"{'PAUSED' if paused else 'RUNNING'}  TPS={tps}"
        y = self._blit_line(x0 + pad, y, status)
        y = self._blit_line(x0 + pad, y, f"session_tick={session_tick}   deaths={deaths}")
        y = self._blit_line(x0 + pad, y, f"age={body.age}   pos=({body.x},{body.y}) {body.facing.name}")
        y = self._blit_line(x0 + pad, y, f"cell={perception.current_cell}   last_ok={perception.last_action_success}")
        y = self._blit_line(x0 + pad, y, f"food_eaten={body.food_eaten}   water_drunk={body.water_drunk}")
        y = self._blit_line(x0 + pad, y, f"food={food_count}/{food_cap}   water={water_count}/{water_cap}")
        y += 6

        y = self._draw_bar(x0 + pad, y, "hunger", body.hunger, perception.hunger.value, config.COLOR_HUD_BAR_HUNGER)
        y = self._draw_bar(x0 + pad, y, "thirst", body.thirst, perception.thirst.value, config.COLOR_HUD_BAR_THIRST)
        y = self._draw_bar(x0 + pad, y, "health", body.health, perception.health.value, config.COLOR_HUD_BAR_HEALTH)
        y += 6

        y = self._blit_header(x0 + pad, y, "Decisions")
        for log in history:
            marker = "OK " if log.success else "X  "
            text = f"{marker}{log.action.name:<12s} {log.reasoning}"
            y = self._blit_line(x0 + pad, y, text)
        y += 6

        if perception.rear_glimpse is not None:
            y = self._blit_header(x0 + pad, y, "Rear glimpse (this tick)")
            y = self._draw_mini_grid(x0 + pad, y, perception.rear_glimpse)
            y += 6

        y = self._blit_header(x0 + pad, y, "Controls")
        for line in [
            "SPACE       pause/resume",
            "R           reset",
            "+ / -       TPS",
            "ESC         quit",
        ]:
            y = self._blit_line(x0 + pad, y, line)
        if log_path:
            y += 6
            # Filename only to fit HUD width
            name = log_path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            self._blit_line(x0 + pad, y, f"log: {name}")

    def _blit_header(self, x: int, y: int, text: str) -> int:
        surf = self._hud_header_font.render(text, True, config.COLOR_HUD_HEADER)
        self._screen.blit(surf, (x, y))
        return y + surf.get_height() + 4

    def _blit_line(self, x: int, y: int, text: str) -> int:
        surf = self._hud_font.render(text, True, config.COLOR_HUD_TEXT)
        self._screen.blit(surf, (x, y))
        return y + surf.get_height() + 2

    def _draw_bar(
        self,
        x: int,
        y: int,
        label: str,
        value: float,
        level: str,
        color: tuple[int, int, int],
    ) -> int:
        label_surf = self._hud_font.render(f"{label:6s} {value:5.1f} {level:>6s}", True, config.COLOR_HUD_TEXT)
        self._screen.blit(label_surf, (x, y))
        bar_x = x + 180
        bar_y = y + 2
        bar_w = 160
        bar_h = 14
        pygame.draw.rect(self._screen, config.COLOR_HUD_BAR_BG, (bar_x, bar_y, bar_w, bar_h))
        fill_w = int(bar_w * max(0.0, min(1.0, value / 100)))
        pygame.draw.rect(self._screen, color, (bar_x, bar_y, fill_w, bar_h))
        return y + label_surf.get_height() + 4

    def _draw_mini_grid(self, x: int, y: int, cells: list[list[str]]) -> int:
        size = config.REAR_GLIMPSE_CELL_PX
        rows = len(cells)
        cols = len(cells[0]) if rows else 0
        for r in range(rows):
            for c in range(cols):
                name = cells[r][c]
                ct = CellType[name]
                rect = pygame.Rect(x + c * size, y + r * size, size, size)
                pygame.draw.rect(self._screen, _CELL_FILL[ct], rect)
                if ct is CellType.HAZARD:
                    pygame.draw.rect(self._screen, config.COLOR_HAZARD_BORDER, rect, width=1)
                pygame.draw.rect(self._screen, config.COLOR_GRID_LINE, rect, width=1)
        return y + rows * size + 4
