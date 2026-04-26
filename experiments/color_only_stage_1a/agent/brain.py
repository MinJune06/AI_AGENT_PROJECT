"""Stage 1a brain — color-only, three-branch instinct + color-score steering.

Decision logic (priority order):
  1. View changed from previous tick  → EAT  (reflex: new cell = try to consume)
  2. View static for _VIEW_STATIC_TICKS consecutive ticks → turn randomly
  3. Otherwise → color-score-biased exploration:
       compare summed feeling scores of left vs right FOV halves;
       turn toward the side whose total exceeds the threshold,
       else MOVE_FORWARD.

Stage 1a change: Branch 3 was a flat MOVE_FORWARD in Stage 0. Now the
learned color associations bias the turn decision when a side has
markedly higher total feeling score. Branches 1 and 2 are unchanged.

Unified EAT: body._eat() handles both FOOD (hunger) and WATER (thirst).
The brain never checks cell semantics — it only reacts to view change
and aggregates per-color learned scores.

Learning signal (per tick):
  hunger_delta = prev.hunger_val - curr.hunger_val  (positive = hunger decreased)
  thirst_delta = prev.thirst_val - curr.thirst_val
  health_delta = curr.health_val - prev.health_val  (positive = health increased)
  assoc.update(prev.current_color, total * _LEARNING_SCALE)
"""
from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

import config
from agent.body import Action, Direction
from agent.color_association import ColorAssociation
from agent.senses import Perception


_VIEW_STATIC_TICKS = 5
_LEARNING_SCALE = 0.1   # EAT success → delta≈+30 → update signal≈+3.0
_SCORE_THRESHOLD = 0.3  # Stage 1a: |left_score - right_score| above this triggers a turn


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
        self._prev_rays: tuple | None = None             # last tick's left rays
        self._ray_history: deque = deque(maxlen=_VIEW_STATIC_TICKS)
        self._prev_perception: Perception | None = None  # for learning delta
        self._history: deque[DecisionLog] = deque(
            maxlen=history_size or config.DECISION_HISTORY_SIZE
        )
        # current_target is always None in Stage 0 but kept for session_log compat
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

        # Branch 3: color-score-biased exploration.
        # Sum learned feeling scores over left vs right FOV halves.
        # Splitting per-eye is necessary because the lateral eye offset alone
        # (±0.3 cells) is too small to give meaningful left/right asymmetry —
        # we need to compare the leftward vs rightward HALVES of each eye's FOV.
        n = len(p.left.rays)
        half = n // 2
        feelings = self._assoc.feelings
        left_score = sum(
            feelings.get(c, 0.0)
            for c, _ in p.left.rays[:half] + p.right.rays[:half]
        )
        right_score = sum(
            feelings.get(c, 0.0)
            for c, _ in p.left.rays[half:] + p.right.rays[half:]
        )
        diff = left_score - right_score

        if abs(diff) < _SCORE_THRESHOLD:
            return (Action.MOVE_FORWARD, "exploring")
        if diff > 0:
            return (Action.TURN_LEFT, f"exploring (left attract: {diff:+.2f})")
        return (Action.TURN_RIGHT, f"exploring (right attract: {diff:+.2f})")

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
            self._assoc.update(prev.current_color, total * _LEARNING_SCALE)

    def snapshot_state(self) -> dict:
        return {
            "color_associations": self._assoc.dump(),
            "decision_log": [
                {"tick": d.tick, "action": d.action.name,
                 "reasoning": d.reasoning, "success": d.success}
                for d in self._history
            ],
            "rng_state": self._rng.bit_generator.state,
        }
