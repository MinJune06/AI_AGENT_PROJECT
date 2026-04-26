"""Stage 0 brain — color-only, three-branch instinct.

Decision logic (priority order):
  1. View changed from previous tick  → EAT  (reflex: new cell = try to consume)
  2. View static for _VIEW_STATIC_TICKS consecutive ticks → turn randomly
  3. Otherwise → MOVE_FORWARD

Unified EAT: body._eat() handles both FOOD (hunger) and WATER (thirst).
The brain never checks cell semantics — it only reacts to view change.

ColorAssociation records color → wellbeing-delta score (gist memory).
NOT used for steering in Stage 0 — only recorded for analysis.

Learning signal (per tick):
  hunger_delta = prev.hunger_val - curr.hunger_val  (positive = hunger decreased)
  thirst_delta = prev.thirst_val - curr.thirst_val
  health_delta = curr.health_val - prev.health_val  (positive = health increased)
  assoc.update(current_color, (total) * _LEARNING_SCALE)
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

        # Branch 3: default exploration
        return (Action.MOVE_FORWARD, "exploring")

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
