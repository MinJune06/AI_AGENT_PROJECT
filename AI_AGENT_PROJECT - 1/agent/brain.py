"""Rule-based brain. Consumes a Perception, returns an (Action, reasoning) pair.

Priorities follow the MD spec:
  1. health LOW on HAZARD      -> escape (releases any committed target)
  2. committed target          -> pursue until reached / blocked / ttl expired
  3. thirst HIGH               -> drink / commit WATER target
  4. hunger HIGH               -> eat / commit FOOD target
  5. health not HIGH, safe     -> REST
  6. glance cooldown elapsed   -> GLANCE_BACK
  7. else                      -> wander
"""
from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

import config
from agent.body import Action, Direction, DIRECTION_DELTA
from agent.senses import Perception, StateLevel


@dataclass(frozen=True)
class DecisionLog:
    tick: int
    action: Action
    reasoning: str
    success: bool


@dataclass
class Target:
    type: str                       # "WATER" | "FOOD"
    position: tuple[int, int]       # absolute world (x, y)
    ttl: int


# Cells the agent can step into during wander/escape/pursue.
_TRAVERSABLE = {"EMPTY", "FOOD", "WATER"}

# Vision grid geometry (must match senses._sample_patch).
_FRONT_DEPTH = 5
_FRONT_SIDE = 2


class Brain:
    def __init__(self, seed: int | None = None, history_size: int | None = None) -> None:
        self._rng = np.random.default_rng(seed)
        self._history: deque[DecisionLog] = deque(
            maxlen=history_size or config.DECISION_HISTORY_SIZE
        )
        self._action_history: deque[Action] = deque(maxlen=config.STUCK_HISTORY_LENGTH)
        self._position_history: deque[tuple[int, int]] = deque(maxlen=config.STUCK_HISTORY_LENGTH)
        self.ticks_since_last_glance = 0
        self.current_target: Target | None = None

    @property
    def history(self) -> Iterable[DecisionLog]:
        return list(self._history)

    def snapshot_state(self) -> dict:
        return {
            "action_history": [a.name for a in self._action_history],
            "position_history": [list(p) for p in self._position_history],
            "ticks_since_last_glance": self.ticks_since_last_glance,
            "current_target": (
                {
                    "type": self.current_target.type,
                    "position": list(self.current_target.position),
                    "ttl": self.current_target.ttl,
                }
                if self.current_target is not None
                else None
            ),
            "decision_log": [
                {"tick": d.tick, "action": d.action.name,
                 "reasoning": d.reasoning, "success": d.success}
                for d in self._history
            ],
            "rng_state": self._rng.bit_generator.state,
        }

    # --- Public API ---

    def decide(
        self, p: Perception, position: tuple[int, int], facing: Direction
    ) -> tuple[Action, str]:
        self.ticks_since_last_glance += 1
        self._position_history.append(position)

        action, reasoning = self._base_decide(p, position, facing)

        if self.is_stuck():
            # Stuck override preempts any target commitment.
            if self.current_target is not None:
                self.current_target = None
                reasoning = "escaping stuck state (target released: stuck)"
            else:
                reasoning = "escaping stuck state"
            action = self._escape_action(p)

        self._action_history.append(action)
        return action, reasoning

    def is_stuck(self) -> bool:
        if len(self._position_history) < config.STUCK_HISTORY_LENGTH:
            return False
        return len(set(self._position_history)) <= config.STUCK_UNIQUE_POSITION_THRESHOLD

    def _escape_action(self, p: Perception) -> Action:
        front = p.vision[4][2]
        if front != "WALL":
            return Action.MOVE_FORWARD
        return Action.TURN_LEFT if self._rng.random() < 0.5 else Action.TURN_RIGHT

    def _base_decide(
        self, p: Perception, position: tuple[int, int], facing: Direction
    ) -> tuple[Action, str]:
        # Priority 1: critical hazard preempts everything (incl. target).
        if p.health is StateLevel.LOW and p.current_cell == "HAZARD":
            if self.current_target is not None:
                self.current_target = None
                return self._escape_with_reason(p, "escape hazard (target released: preempted by hazard)")
            return self._escape(p)

        # Priority 2: already committed — pursue until done.
        if self.current_target is not None:
            return self._pursue_target(p, position, facing)

        # Priority 3/4: urgent need — act on-tile, else commit.
        if p.thirst is StateLevel.HIGH:
            return self._commit_or_act(p, position, facing,
                                       target_type="WATER", use=Action.DRINK, label="water")

        if p.hunger is StateLevel.HIGH:
            return self._commit_or_act(p, position, facing,
                                       target_type="FOOD", use=Action.EAT, label="food")

        if (
            p.health is not StateLevel.HIGH
            and p.hunger is not StateLevel.HIGH
            and p.thirst is not StateLevel.HIGH
        ):
            return (Action.REST, "resting to recover")

        if self.ticks_since_last_glance >= config.GLANCE_BACK_INTERVAL:
            self.ticks_since_last_glance = 0
            return (Action.GLANCE_BACK, "periodic rear check")

        return self._wander(p, "idle exploration")

    def log_decision(
        self, perception: Perception, action: Action, reasoning: str, tick: int
    ) -> None:
        # Called *after* body.step so perception.last_action_success reflects the attempt.
        success = perception.last_action_success
        self._history.appendleft(
            DecisionLog(tick=tick, action=action, reasoning=reasoning, success=success)
        )
        # Release target if EAT/DRINK succeeded on it this tick.
        if (
            self.current_target is not None
            and success
            and (
                (action is Action.DRINK and self.current_target.type == "WATER")
                or (action is Action.EAT and self.current_target.type == "FOOD")
            )
        ):
            self.current_target = None

    # --- Priority handlers ---

    def _escape(self, p: Perception) -> tuple[Action, str]:
        return self._escape_with_reason(p, "escape hazard")

    def _escape_with_reason(self, p: Perception, reason: str) -> tuple[Action, str]:
        front = p.vision[4][2]
        if front in _TRAVERSABLE:
            return (Action.MOVE_FORWARD, reason)
        return (Action.TURN_RIGHT, reason + " (turn)")

    def _commit_or_act(
        self,
        p: Perception,
        position: tuple[int, int],
        facing: Direction,
        *,
        target_type: str,
        use: Action,
        label: str,
    ) -> tuple[Action, str]:
        # Standing on it: act now, no commit needed.
        if p.current_cell == target_type:
            return (use, f"on {label}")

        found = self._find_nearest(p.vision, target_type)
        if found is None:
            return self._wander(p, f"seeking {label}")

        world_xy = self._vision_rc_to_world(found, position, facing)
        self.current_target = Target(
            type=target_type,
            position=world_xy,
            ttl=config.TARGET_COMMITMENT_TTL,
        )
        # Immediately pursue on the same tick so we move, not just commit.
        action, _ = self._pursue_target(p, position, facing)
        return (action, f"target committed: {target_type}")

    def _pursue_target(
        self, p: Perception, position: tuple[int, int], facing: Direction
    ) -> tuple[Action, str]:
        assert self.current_target is not None
        tgt = self.current_target
        bx, by = position
        tx, ty = tgt.position

        # Reached target square: try the use action. Release happens in log_decision on success.
        if bx == tx and by == ty:
            use = Action.DRINK if tgt.type == "WATER" else Action.EAT
            if p.current_cell == tgt.type:
                return (use, f"target released: reached ({tgt.type})")
            # Cell no longer holds the resource (consumed by prior tick) — release.
            self.current_target = None
            return self._wander(p, f"target released: vanished ({tgt.type})")

        dx = tx - bx
        dy = ty - by

        # Pick preferred cardinal axis (deterministic: x-axis wins on tie).
        if abs(dx) >= abs(dy) and dx != 0:
            want = Direction.EAST if dx > 0 else Direction.WEST
        else:
            want = Direction.SOUTH if dy > 0 else Direction.NORTH

        # Decrement TTL each pursuit tick; if this call expires, release and fall back.
        tgt.ttl -= 1
        if tgt.ttl <= 0:
            self.current_target = None
            return self._wander(p, f"target released: ttl expired ({tgt.type})")

        reason = f"pursuing {tgt.type} target (ttl={tgt.ttl})"

        if want == facing:
            if p.vision[4][2] in _TRAVERSABLE:
                return (Action.MOVE_FORWARD, reason)
            # Blocked directly in path — release and fall back to wander.
            self.current_target = None
            return self._wander(p, f"target released: blocked ({tgt.type})")

        # Turn toward want direction; deterministic tie-break for 180° (2 -> right).
        diff = (int(want) - int(facing)) % 4
        if diff == 1 or diff == 2:
            return (Action.TURN_RIGHT, reason)
        return (Action.TURN_LEFT, reason)

    # --- Spatial helpers ---

    @staticmethod
    def _find_nearest(vision: list[list[str]], target: str) -> tuple[int, int] | None:
        # row 4 = nearest to agent, scan rows near-to-far so closer cells win.
        for r in range(4, -1, -1):
            for c in range(5):
                if vision[r][c] == target:
                    return (r, c)
        return None

    @staticmethod
    def _vision_rc_to_world(
        rc: tuple[int, int], position: tuple[int, int], facing: Direction
    ) -> tuple[int, int]:
        row, col = rc
        ax, ay = position
        fx, fy = DIRECTION_DELTA[facing]
        rx, ry = (-fy, fx)               # right vector (90° CW of forward)
        f = _FRONT_DEPTH - row           # depth step
        s = col - _FRONT_SIDE            # sideways step
        return (ax + fx * f + rx * s, ay + fy * f + ry * s)

    def _wander(self, p: Perception, reason: str) -> tuple[Action, str]:
        front = p.vision[4][2]
        if front not in _TRAVERSABLE:
            turn = Action.TURN_LEFT if self._rng.random() < 0.5 else Action.TURN_RIGHT
            return (turn, f"{reason} (blocked)")
        roll = float(self._rng.random())
        forward_p = config.WANDER_FORWARD_PROB
        if roll < forward_p:
            return (Action.MOVE_FORWARD, reason)
        if roll < forward_p + (1 - forward_p) / 2:
            return (Action.TURN_LEFT, reason)
        return (Action.TURN_RIGHT, reason)
