from __future__ import annotations

import argparse
import os
import random
import sys

import numpy as np
import pygame

import config
from agent.body import Body, Direction
from agent.brain import Brain
from agent.senses import Senses, VisionSystem
from agent.session_log import SessionLog, infer_death_cause
from world.entities import CellType
from world.grid import Grid
from world.renderer import Renderer


def build_world() -> Grid:
    grid = Grid(config.GRID_WIDTH, config.GRID_HEIGHT, seed=config.RANDOM_SEED)
    grid.populate(
        num_inner_walls=config.NUM_INNER_WALLS,
        num_food=config.NUM_FOOD,
        num_water=config.NUM_WATER,
        num_hazards=config.NUM_HAZARDS,
        num_bed=config.NUM_BED,
    )
    return grid


def spawn_body(grid: Grid) -> Body:
    if config.EXPERIMENT_MODE:
        x, y = config.EXPERIMENT_FIXED_RESPAWN_POS
        facing = Direction[config.EXPERIMENT_FIXED_RESPAWN_FACING]
        return Body(x, y, facing=facing)
    x, y = grid.random_empty_cell()
    return Body(x, y, facing=Direction.NORTH)


def _parse_cli_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", action="store_true",
                        help="Run in reproducible experiment mode")
    parser.add_argument("--seed", type=int, default=None,
                        help="Override experiment random seed")
    parser.add_argument("--headless", action="store_true",
                        help="Skip pygame display, rendering, and input polling. "
                             "Requires --experiment (no way to terminate otherwise).")
    parser.add_argument("--fast-tick", dest="fast_tick", action="store_true",
                        help="Skip clock.tick() throttling; run as fast as possible.")
    args = parser.parse_args()
    if args.experiment:
        config.EXPERIMENT_MODE = True
    if args.seed is not None:
        config.EXPERIMENT_RANDOM_SEED = args.seed
    if args.headless and not config.EXPERIMENT_MODE:
        parser.error("--headless requires --experiment (no way to terminate otherwise)")
    return args


def _seed_globals() -> None:
    random.seed(config.EXPERIMENT_RANDOM_SEED)
    np.random.seed(config.EXPERIMENT_RANDOM_SEED)


def _dump_life_snapshot(session, grid, body, brain, session_tick, life_num) -> None:
    if not (config.EXPERIMENT_MODE and config.EXPERIMENT_DUMP_STATE_SNAPSHOTS):
        return
    session.log_event(
        "state_snapshot",
        session_tick,
        snapshot_label=f"life_{life_num}_start",
        world=grid.snapshot_full_state(),
        brain=brain.snapshot_state(),
        agent={
            "position": [body.x, body.y],
            "facing": body.facing.name,
            "hunger": body.hunger,
            "thirst": body.thirst,
            "health": body.health,
            "age": body.age,
            "food_eaten": body.food_eaten,
            "water_drunk": body.water_drunk,
            "last_action": body.last_action.name,
            "last_action_success": body.last_action_success,
        },
    )


def run() -> None:
    args = _parse_cli_args()
    if config.EXPERIMENT_MODE:
        _seed_globals()

    # Headless: use SDL dummy driver so pygame.init() doesn't open a window.
    # Must be set BEFORE pygame.init().
    if args.headless:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

    pygame.init()
    screen: pygame.Surface | None = None
    renderer: Renderer | None = None
    if not args.headless:
        screen = pygame.display.set_mode((config.WINDOW_WIDTH, config.WINDOW_HEIGHT))
        pygame.display.set_caption("Embodied AI — Phase 2a / Checkpoint 4")
        renderer = Renderer(screen)
    clock = pygame.time.Clock() if not args.fast_tick else None

    grid = build_world()
    body = spawn_body(grid)
    vision_system = VisionSystem(
        fov_degrees=config.VISION_FOV_DEGREES,
        rays_per_eye=config.VISION_RAYS_PER_EYE,
        max_distance=config.VISION_MAX_DISTANCE,
        step_size=config.VISION_RAY_STEP,
        left_offset=config.LEFT_EYE_OFFSET_LOCAL,
        right_offset=config.RIGHT_EYE_OFFSET_LOCAL,
    )
    senses = Senses(vision_system)
    brain = Brain(seed=config.BRAIN_SEED)
    perception = senses.perceive(body, grid)

    session_tick = 0           # monotonic across lives
    life_tick = 0              # resets each life (experiment timing parity)
    deaths = 0
    tps = config.TPS_DEFAULT
    paused = False
    tick_accum_ms = 0.0

    with SessionLog() as session:
        if config.EXPERIMENT_MODE:
            session.log_event(
                "experiment_start",
                session_tick,
                seed=config.EXPERIMENT_RANDOM_SEED,
                fixed_respawn_pos=list(config.EXPERIMENT_FIXED_RESPAWN_POS),
                fixed_respawn_facing=config.EXPERIMENT_FIXED_RESPAWN_FACING,
                world_reset_on_respawn=config.EXPERIMENT_RESET_WORLD_ON_RESPAWN,
                max_lives=config.EXPERIMENT_MAX_LIVES,
            )
        session.log_respawn(session_tick, body)
        _dump_life_snapshot(session, grid, body, brain, session_tick, life_num=1)

        running = True
        while running:
            # --- Input polling (rendered mode only) ---
            if not args.headless:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE:
                            running = False
                        elif event.key == pygame.K_SPACE:
                            paused = not paused
                        elif event.key == pygame.K_r:
                            session.log_event("reset", session_tick, reason="user")
                            if config.EXPERIMENT_MODE:
                                _seed_globals()
                            grid = build_world()
                            body = spawn_body(grid)
                            brain = Brain(seed=config.BRAIN_SEED)
                            tick_accum_ms = 0.0
                            perception = senses.perceive(body, grid)
                            deaths = 0
                            life_tick = 0
                            session.log_respawn(session_tick, body)
                        elif event.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                            tps = min(config.TPS_MAX, tps + config.TPS_STEP)
                        elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                            tps = max(config.TPS_MIN, tps - config.TPS_STEP)

            # --- Tick pacing ---
            # fast-tick: fire exactly one tick per loop iteration (no throttle).
            # otherwise: dt-accumulator drives tick cadence at `tps` ticks/sec.
            if args.fast_tick:
                ticks_to_run = 0 if paused else 1
            else:
                dt = clock.tick(config.FPS)
                ticks_to_run = 0
                if not paused:
                    tick_accum_ms += dt
                    interval = 1000.0 / tps
                    while tick_accum_ms >= interval:
                        tick_accum_ms -= interval
                        ticks_to_run += 1

            for _ in range(ticks_to_run):
                session_tick += 1
                life_tick += 1

                respawn_tick = life_tick if config.EXPERIMENT_MODE else session_tick
                spawned = grid.maybe_respawn(
                    respawn_tick,
                    food_interval=config.FOOD_RESPAWN_INTERVAL,
                    food_cap=config.NUM_FOOD,
                    water_interval=config.WATER_RESPAWN_INTERVAL,
                    water_cap=config.NUM_WATER,
                )
                for cell_type, sx, sy in spawned:
                    extra = {"type": cell_type.name, "pos": [sx, sy]}
                    if config.EXPERIMENT_MODE:
                        extra["life_tick"] = life_tick
                    session.log_event("spawn", session_tick, **extra)

                action, reasoning = brain.decide(perception, (body.x, body.y), body.facing)
                body.step(grid, action)
                perception = senses.perceive(body, grid)
                brain.log_decision(perception, action, reasoning, body.age)
                session.log_tick(
                    session_tick, perception, action, reasoning, body,
                    brain=brain, grid=grid,
                )

                if body.is_dead:
                    cause = infer_death_cause(body, perception.current_color)
                    # Dump brain associations before the brain is discarded on respawn.
                    if config.EXPERIMENT_MODE and config.EXPERIMENT_DUMP_STATE_SNAPSHOTS:
                        session.log_event(
                            "state_snapshot", session_tick,
                            snapshot_label=f"life_{deaths + 1}_end",
                            brain=brain.snapshot_state(),
                        )
                    session.log_death(session_tick, body, cause)
                    deaths += 1

                    if config.EXPERIMENT_MODE and deaths >= config.EXPERIMENT_MAX_LIVES:
                        session.log_event(
                            "experiment_complete",
                            session_tick,
                            deaths=deaths,
                        )
                        running = False
                        break

                    if config.EXPERIMENT_MODE and config.EXPERIMENT_RESET_WORLD_ON_RESPAWN:
                        _seed_globals()
                        grid = build_world()
                    body = spawn_body(grid)
                    brain = Brain(seed=config.BRAIN_SEED)
                    perception = senses.perceive(body, grid)
                    life_tick = 0
                    session.log_respawn(session_tick, body)
                    if deaths <= 2:
                        _dump_life_snapshot(session, grid, body, brain,
                                            session_tick, life_num=deaths + 1)

            # --- Render (rendered mode only) ---
            if args.headless or not running:
                continue

            renderer.clear()
            renderer.draw_grid(grid)
            renderer.draw_vision_rays(perception.left)
            renderer.draw_vision_rays(perception.right)
            renderer.draw_agent(body)
            renderer.draw_hud(
                body, perception,
                paused=paused, tps=tps,
                history=brain.history,
                session_tick=session_tick, deaths=deaths,
                log_path=str(session.path),
                food_count=grid.count(CellType.FOOD),
                water_count=grid.count(CellType.WATER),
                food_cap=config.NUM_FOOD,
                water_cap=config.NUM_WATER,
                vision_left=perception.left,
                vision_right=perception.right,
            )
            pygame.display.flip()

    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    run()
