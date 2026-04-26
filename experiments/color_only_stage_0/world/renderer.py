from __future__ import annotations

import math
from collections.abc import Iterable

import pygame

import config
from agent.body import Action, Body, Direction
from agent.brain import DecisionLog
from agent.senses import Perception
from agent.types import VisionInput
from world.entities import CellType
from world.grid import Grid


_CELL_FILL = {
    CellType.EMPTY:   config.COLOR_EMPTY,
    CellType.WALL:    config.COLOR_WALL,
    CellType.FOOD:    config.COLOR_FOOD,
    CellType.WATER:   config.COLOR_WATER,
    CellType.HAZARD:  config.COLOR_HAZARD_FILL,
    CellType.BED:     config.COLOR_BED,
    CellType.UNKNOWN: config.COLOR_UNKNOWN,
}

# HUD vision strip: color_id (int) → RGB without going through CellType enum
_COLOR_BY_ID: dict[int, tuple[int, int, int]] = {
    0: config.COLOR_EMPTY,
    1: config.COLOR_WALL,
    2: config.COLOR_FOOD,
    3: config.COLOR_WATER,
    4: config.COLOR_HAZARD_FILL,
    5: config.COLOR_BED,
    6: config.COLOR_UNKNOWN,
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

    def draw_vision_rays(self, vision: VisionInput) -> None:
        """Draw each ray from eye pixel to hit pixel in the world viewport.

        Color is chosen per eye (left=cyan, right=pink) so parallax is visible:
        both eyes' rays overlap but diverge slightly by angle.
        """
        color = (config.COLOR_VISION_RAY_LEFT if vision.side == "left"
                 else config.COLOR_VISION_RAY_RIGHT)
        cs = config.CELL_SIZE
        ex, ey = vision.eye_world_pos
        ex_px, ey_px = ex * cs, ey * cs
        for (_, dist), angle in zip(vision.rays, vision.ray_angles_rad):
            hx = (ex + math.cos(angle) * dist) * cs
            hy = (ey + math.sin(angle) * dist) * cs
            pygame.draw.line(
                self._screen, color,
                (ex_px, ey_px), (hx, hy), width=1,
            )
        pygame.draw.circle(
            self._screen, color,
            (int(ex_px), int(ey_px)), 3,
        )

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
        vision_left: VisionInput | None = None,
        vision_right: VisionInput | None = None,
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
        y = self._blit_line(x0 + pad, y, f"color={perception.current_color}   last_ok={perception.last_action_success}")
        y = self._blit_line(x0 + pad, y, f"food_eaten={body.food_eaten}   water_drunk={body.water_drunk}")
        y = self._blit_line(x0 + pad, y, f"food={food_count}/{food_cap}   water={water_count}/{water_cap}")
        y += 6

        y = self._draw_bar(x0 + pad, y, "hunger", body.hunger, perception.hunger.value, config.COLOR_HUD_BAR_HUNGER)
        y = self._draw_bar(x0 + pad, y, "thirst", body.thirst, perception.thirst.value, config.COLOR_HUD_BAR_THIRST)
        y = self._draw_bar(x0 + pad, y, "health", body.health, perception.health.value, config.COLOR_HUD_BAR_HEALTH)
        y += 6

        if vision_left is not None or vision_right is not None:
            n_rays = len(vision_left.rays) if vision_left else len(vision_right.rays)  # type: ignore[union-attr]
            y = self._blit_header(
                x0 + pad, y,
                f"Vision  FOV {config.VISION_FOV_DEGREES}°  rays={n_rays}",
            )
            if vision_left is not None:
                y = self._draw_vision_strip(x0 + pad, y, vision_left)
            if vision_right is not None:
                y = self._draw_vision_strip(x0 + pad, y, vision_right)
            y += 2

        y = self._blit_header(x0 + pad, y, "Decisions")
        for log in history:
            marker = "OK " if log.success else "X  "
            text = f"{marker}{log.action.name:<12s} {log.reasoning}"
            y = self._blit_line(x0 + pad, y, text)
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

    def _draw_vision_strip(self, x: int, y: int, vision: VisionInput) -> int:
        """1D color strip: N columns. Color = cell type; brightness = proximity.

        A thin vertical tag in the eye's ray color (cyan=left, pink=right)
        sits on the strip's left edge so parallax comparison between the two
        rows is unambiguous.
        """
        n = len(vision.rays)
        tag_w = 6
        strip_w = config.HUD_AREA_WIDTH - 40 - tag_w
        col_w = max(1, strip_w // n)
        h = config.VISION_STRIP_HEIGHT_PX
        max_d = config.VISION_MAX_DISTANCE
        # Side tag
        tag_color = (config.COLOR_VISION_RAY_LEFT if vision.side == "left"
                     else config.COLOR_VISION_RAY_RIGHT)
        pygame.draw.rect(self._screen, tag_color, (x, y, tag_w, h))
        # Strip body
        strip_x = x + tag_w
        for i, (color_id, dist) in enumerate(vision.rays):
            base = _COLOR_BY_ID.get(color_id, config.COLOR_UNKNOWN)
            if color_id == 6:   # UNKNOWN — max-distance hit, render flat
                color = base
            else:
                t = max(0.0, min(1.0, 1.0 - dist / max_d))  # 1 = adjacent, 0 = far
                color = _lerp((30, 30, 35), base, 0.4 + 0.6 * t)
            rect = pygame.Rect(strip_x + i * col_w, y, col_w, h)
            pygame.draw.rect(self._screen, color, rect)
        pygame.draw.rect(self._screen, config.COLOR_GRID_LINE,
                         (x, y, tag_w + n * col_w, h), width=1)
        return y + h + 4

