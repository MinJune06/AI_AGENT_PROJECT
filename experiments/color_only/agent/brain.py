"""Stage 1d brain — color-only, three-branch instinct + visual-attract + touch-passability + dual curiosity.

Decision logic (priority order):
  1. View changed from previous tick  → EAT  (reflex: new cell = try to consume)
  2. View static for _VIEW_STATIC_TICKS consecutive ticks → turn randomly
  3. Otherwise → visual-attract + passability-aware steering:
       left_score  = sum(feelings[ray_color] for left FOV halves)
                    + W_PASS * passability[left-neighbor color]
       right_score = same for right
       |diff| < threshold → MOVE_FORWARD
       diff > 0 → TURN_LEFT, else TURN_RIGHT

Stage 1d: visual curiosity — untrained colors contribute +_CURIOSITY_BONUS_VISUAL
per ray to the left/right visual sum. Breaks Stage 1c's bootstrap trap by
attracting the agent toward unexplored parts of its FOV (e.g. FOOD/WATER rays
that were never registered in `feelings`). Stage 1c's passability curiosity
(`_CURIOSITY_BONUS = 0.2` in agent/passability.py) is retained, so untrained
colors get a curiosity signal on BOTH channels (visual rays + adjacent touch).

Two separate learning signals (gist memory; same EMA shape):
  - feelings   (color → wellbeing-delta on entry)   — Stage 0
  - passability (color → forward-step success)     — Stage 1b

Both reset per life (no cross-life transfer).
"""
from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

import config
from agent.body import Action, Direction
from agent.color_association import ColorAssociation
from agent.passability import Passability
from agent.senses import Perception
from world.entities import CellType


_VIEW_STATIC_TICKS = 5
_LEARNING_SCALE = 0.1   # EAT success → delta≈+30 → update signal≈+3.0
_SCORE_THRESHOLD = 0.3  # |left_score - right_score| above this triggers a turn
_W_PASS = 1.0           # Stage 1b: weight on passability term in left/right score
_CURIOSITY_BONUS_VISUAL = 0.2   # Stage 1d: per-ray bonus for never-learned colors


def _relative_touch(p: Perception, facing: Direction) -> tuple[int, int]:
    """Return (left_neighbor_color, right_neighbor_color) relative to facing.

    Mapping: NORTH → (W, E);  EAST → (N, S);  SOUTH → (E, W);  WEST → (S, N).
    """
    if facing is Direction.NORTH:
        return (p.touch_west, p.touch_east)
    if facing is Direction.EAST:
        return (p.touch_north, p.touch_south)
    if facing is Direction.SOUTH:
        return (p.touch_east, p.touch_west)
    return (p.touch_south, p.touch_north)   # WEST


def _forward_touch(p: Perception, facing: Direction) -> int:
    """Color of the cell directly in front of the agent (used for passability)."""
    if facing is Direction.NORTH:
        return p.touch_north
    if facing is Direction.EAST:
        return p.touch_east
    if facing is Direction.SOUTH:
        return p.touch_south
    return p.touch_west


@dataclass(frozen=True)
class DecisionLog:
    tick: int
    action: Action
    reasoning: str
    success: bool


class Brain:
    def __init__(self, seed: int | None = None,
                 history_size: int | None = None) -> None:
        self._rng = np.random.default_rng(seed)
        self._assoc = ColorAssociation()
        self._passability = Passability()                # Stage 1b
        self._last_intended_color: int = 0               # forward-cell color saved each decide()
        self._prev_rays: tuple | None = None             # last tick's left rays
        self._ray_history: deque = deque(maxlen=_VIEW_STATIC_TICKS)
        self._prev_perception: Perception | None = None  # for learning delta
        self._history: deque[DecisionLog] = deque(
            maxlen=history_size or config.DECISION_HISTORY_SIZE
        )
        # current_target is always None in Stage 0/1 but kept for session_log compat
        # (session_log.py checks brain.current_target before emitting target_debug)
        self.current_target = None

    @property
    def history(self) -> Iterable[DecisionLog]:
        return list(self._history)

    # --- Public API ---

    def decide(
        self, p: Perception, position: tuple[int, int], facing: Direction
    ) -> tuple[Action, str]:
        current_rays = p.left.rays

        # Stage 1b: remember the color of the cell directly in front,
        # so log_decision() can attribute the MOVE_FORWARD outcome to it.
        self._last_intended_color = _forward_touch(p, facing)

        # Branch 1: view changed since last tick → EAT reflex
        view_changed = (self._prev_rays is None or current_rays != self._prev_rays)

        # Update state for next tick BEFORE branching so the saved values
        # are always consistent with the decision made this tick.
        self._ray_history.append(current_rays)
        self._prev_rays = current_rays
        self._prev_perception = p

        if view_changed:
            return (Action.EAT, "view changed: eat")

        # Branch 2: view static for N ticks → turn randomly
        view_static = (
            len(self._ray_history) >= _VIEW_STATIC_TICKS
            and all(r == self._ray_history[0] for r in self._ray_history)
        )
        if view_static:
            turn = Action.TURN_LEFT if self._rng.random() < 0.5 else Action.TURN_RIGHT
            return (turn, "view static: turning")

        # Branch 3: visual-attract + passability-aware steering.
        # Visual: sum feeling scores over left vs right FOV halves (per-eye split,
        # then combined across eyes — see Stage 1a notes).
        # Touch: passability of the neighbor cell that would be entered after
        # the corresponding turn.
        n = len(p.left.rays)
        half = n // 2
        feelings = self._assoc.feelings
        left_visual = sum(
            feelings.get(c, _CURIOSITY_BONUS_VISUAL)   # Stage 1d: untrained → curiosity
            for c, _ in p.left.rays[:half] + p.right.rays[:half]
        )
        right_visual = sum(
            feelings.get(c, _CURIOSITY_BONUS_VISUAL)
            for c, _ in p.left.rays[half:] + p.right.rays[half:]
        )

        left_color, right_color = _relative_touch(p, facing)
        left_pass = self._passability.get(left_color)
        right_pass = self._passability.get(right_color)

        left_score = left_visual + _W_PASS * left_pass
        right_score = right_visual + _W_PASS * right_pass
        diff = left_score - right_score

        if abs(diff) < _SCORE_THRESHOLD:
            return (Action.MOVE_FORWARD, "exploring")
        # reasoning carries vis/pass split so analysis can classify the case.
        detail = (
            f"vis={left_visual:+.2f}/{right_visual:+.2f} "
            f"pass={left_pass:+.2f}/{right_pass:+.2f}"
        )
        if diff > 0:
            return (Action.TURN_LEFT, f"exploring (left attract: {diff:+.2f}; {detail})")
        return (Action.TURN_RIGHT, f"exploring (right attract: {diff:+.2f}; {detail})")

    def log_decision(
        self, perception: Perception, action: Action, reasoning: str, tick: int
    ) -> None:
        """Store decision log + update color association from wellbeing delta."""
        success = perception.last_action_success
        self._history.appendleft(
            DecisionLog(tick=tick, action=action, reasoning=reasoning, success=success)
        )
        if self._prev_perception is not None:
            prev = self._prev_perception
            hunger_delta = prev.hunger_val - perception.hunger_val   # pos = hunger down
            thirst_delta = prev.thirst_val - perception.thirst_val   # pos = thirst down
            health_delta = perception.health_val - prev.health_val   # pos = health up
            total = hunger_delta + thirst_delta + health_delta
            # Attribute to PRE-action color (where the agent was when it acted).
            # Using post-action color would mis-attribute eating food to EMPTY(0)
            # because the cell becomes EMPTY after consumption.
            # Stage 1e-a: skip EMPTY — it is a transparent medium for vision
            # (raycast passes through it), not a "color". Vision system never
            # returns EMPTY rays; learning EMPTY here was a system inconsistency.
            if prev.current_color != CellType.EMPTY.value:
                self._assoc.update(prev.current_color, total * _LEARNING_SCALE)

        # Stage 1b: passability learning on every MOVE_FORWARD attempt.
        # Signal +1.0 if we entered the cell, -1.0 if blocked (WALL).
        if action is Action.MOVE_FORWARD:
            signal = 1.0 if perception.last_action_success else -1.0
            self._passability.update(self._last_intended_color, signal)

    def snapshot_state(self) -> dict:
        return {
            "color_associations": self._assoc.dump(),
            "passability": self._passability.dump(),
            "decision_log": [
                {"tick": d.tick, "action": d.action.name,
                 "reasoning": d.reasoning, "success": d.success}
                for d in self._history
            ],
            "rng_state": self._rng.bit_generator.state,
        }
