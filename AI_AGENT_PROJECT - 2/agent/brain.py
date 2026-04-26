"""Rule-based brain — CP4 binocular edition.

Consumes a CP4 Perception (two VisionInput arrays + categorical state
levels) and returns an (Action, reasoning) pair. There is no more 5×5
grid: targets are expressed as (bearing_rad, distance) estimated from
left/right ray disparity.

Priorities (skeleton unchanged from Phase 1):
  1. health LOW on HAZARD      -> escape (releases any committed target)
  2. committed target          -> re-localize + pursue
  3. thirst HIGH               -> drink / commit WATER
  4. hunger HIGH               -> eat / commit FOOD
  5. health not HIGH, safe     -> REST
  6. else                      -> wander

GLANCE_BACK is no longer emitted by the brain (binocular FOV is forward
only). The enum value and Body handler are kept for future manual use.
"""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

import config
from agent.body import Action, DIRECTION_DELTA, Direction
from agent.memory import Memory, MemoryStore
from agent.senses import Perception, StateLevel
from agent.types import Target, VisionInput, _FACING_TO_ANGLE


# --- Disparity → distance constants (CP4) ---
# d ≈ B / (shift · Δθ_ray). With FOV=120°, N=24 → Δθ = π/36.
# B = 0.6 cells (eye offsets ±0.3 lateral).
_BASELINE_CELLS = 0.6
_DTHETA_RAD = math.radians(config.VISION_FOV_DEGREES) / config.VISION_RAYS_PER_EYE
_B_OVER_DTHETA = _BASELINE_CELLS / _DTHETA_RAD   # ≈ 6.875 cells


@dataclass(frozen=True)
class DecisionLog:
    tick: int
    action: Action
    reasoning: str
    success: bool


# --- Ray-array helpers ---

def _runs_of(
    rays: tuple[tuple[str, float], ...],
    target_type: str,
) -> list[tuple[int, int]]:
    """Return inclusive (start, end) index ranges where rays[i][0] == target_type."""
    runs: list[tuple[int, int]] = []
    i = 0
    n = len(rays)
    while i < n:
        if rays[i][0] == target_type:
            j = i
            while j + 1 < n and rays[j + 1][0] == target_type:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    return runs


def _find_closest_disparity(
    left: VisionInput,
    right: VisionInput,
    target_type: str,
) -> tuple[float, float, float, int] | None:
    """Match the center-most left & right runs of `target_type` and return
    (bearing_rad, distance_cells, avg_ray_distance_left, shift).

    None if either eye has no run, or if the shift (L_center - R_center)
    is non-positive (indicates the runs don't correspond to the same
    physical object).
    """
    n = len(left.rays)
    center = (n - 1) / 2.0
    L = _runs_of(left.rays, target_type)
    R = _runs_of(right.rays, target_type)
    if not L or not R:
        return None
    pick = lambda runs: min(runs, key=lambda r: abs(((r[0] + r[1]) / 2.0) - center))
    lS, lE = pick(L)
    rS, rE = pick(R)
    cL = (lS + lE) / 2.0
    cR = (rS + rE) / 2.0
    shift = cL - cR
    if shift <= 0:
        return None
    distance = _B_OVER_DTHETA / shift
    bearing = left.ray_angles_rad[int(round(cL))]
    gt_sample = sum(d for _, d in left.rays[lS:lE + 1]) / (lE - lS + 1)
    # shift is a half-integer in general; quantize to int for log readability.
    return bearing, distance, gt_sample, int(round(shift))


def _front_blocked(p: Perception, threshold: float = 1.2) -> bool:
    """True if either eye's 3 center rays hit something non-EMPTY within `threshold` cells."""
    n = len(p.left.rays)
    c = n // 2
    candidates = [
        p.left.rays[c - 1], p.left.rays[c], p.left.rays[c + 1],
        p.right.rays[c - 1], p.right.rays[c], p.right.rays[c + 1],
    ]
    non_empty = [(name, d) for name, d in candidates if name != "EMPTY"]
    if not non_empty:
        return False
    return min(d for _, d in non_empty) < threshold


def _norm_angle(a: float) -> float:
    """Wrap to (-π, π]."""
    return (a + math.pi) % (2 * math.pi) - math.pi


# --- Brain ---


class Brain:
    def __init__(self, seed: int | None = None, history_size: int | None = None) -> None:
        self._rng = np.random.default_rng(seed)
        self._history: deque[DecisionLog] = deque(
            maxlen=history_size or config.DECISION_HISTORY_SIZE
        )
        self._action_history: deque[Action] = deque(maxlen=config.STUCK_HISTORY_LENGTH)
        self._position_history: deque[tuple[int, int]] = deque(maxlen=config.STUCK_HISTORY_LENGTH)
        self.current_target: Target | None = None
        self._memory = MemoryStore()
        # Cached at top of decide() so _pursue_target / _wander can check
        # memory-gated forward moves without plumbing position through every
        # helper. Reset on each decide call.
        self._last_position: tuple[int, int] = (0, 0)
        self._last_facing: Direction = Direction.NORTH

    @property
    def history(self) -> Iterable[DecisionLog]:
        return list(self._history)

    def snapshot_state(self) -> dict:
        return {
            "action_history": [a.name for a in self._action_history],
            "position_history": [list(p) for p in self._position_history],
            "current_target": (
                {
                    "type": self.current_target.type,
                    "bearing_rad": self.current_target.bearing_rad,
                    "distance": self.current_target.distance,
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
            "memory": self._memory.dump(),
            "rng_state": self._rng.bit_generator.state,
        }

    # --- Public API ---

    def decide(
        self, p: Perception, position: tuple[int, int], facing: Direction
    ) -> tuple[Action, str]:
        self._position_history.append(position)
        self._last_position = position
        self._last_facing = facing

        action, reasoning = self._base_decide(p, facing)

        if self.is_stuck():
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

    def remember(
        self,
        action: Action,
        success: bool,
        position: tuple[int, int],
        current_cell: str,
        tick: int,
    ) -> None:
        """Record memory entries for noteworthy outcomes of the just-executed tick.

        Called from ``main.py`` after ``body.step`` and ``log_decision``, so
        ``position`` and ``current_cell`` reflect post-action state. HAZARD
        recording is independent of the chosen action -- passive HAZARD
        damage (standing on a hazard without moving) must also be learned.
        """
        if action is Action.EAT and success:
            self._memory.add(Memory(position, tick, "ate"))
        elif action is Action.DRINK and success:
            self._memory.add(Memory(position, tick, "drank"))
        elif action is Action.MOVE_FORWARD and not success:
            self._memory.add(Memory(position, tick, "move_blocked"))
        if current_cell == "HAZARD":
            self._memory.add(Memory(position, tick, "hazard_hit"))

    def _memory_blocks_forward(
        self, position: tuple[int, int], facing: Direction
    ) -> bool:
        """True if the cell one step ahead of ``position`` in ``facing`` has a
        recent ``hazard_hit`` memory within Manhattan radius 2."""
        dx, dy = DIRECTION_DELTA[facing]
        forward = (position[0] + dx, position[1] + dy)
        return self._memory.has_hazard_near(forward, radius=2)

    # --- Core decision logic ---

    def _base_decide(
        self, p: Perception, facing: Direction
    ) -> tuple[Action, str]:
        # Priority 1: critical hazard preempts everything.
        if p.health is StateLevel.LOW and p.current_cell == "HAZARD":
            if self.current_target is not None:
                self.current_target = None
                return self._escape_with_reason(p, "escape hazard (target released: preempted by hazard)")
            return self._escape_with_reason(p, "escape hazard")

        # Priority 2: committed target — re-localize and pursue.
        if self.current_target is not None:
            # Try to refresh bearing/distance from current vision.
            obs = _find_closest_disparity(p.left, p.right, self.current_target.type)
            if obs is not None:
                bearing, distance, _gt, _shift = obs
                self.current_target.bearing_rad = bearing
                self.current_target.distance = distance
                self.current_target.ttl = config.TARGET_COMMITMENT_TTL
            return self._pursue_target(p, facing)

        # Priority 3/4: urgent need — act on-tile, else commit.
        if p.thirst is StateLevel.HIGH:
            return self._commit_or_act(p, facing,
                                       target_type="WATER", use=Action.DRINK, label="water")

        if p.hunger is StateLevel.HIGH:
            return self._commit_or_act(p, facing,
                                       target_type="FOOD", use=Action.EAT, label="food")

        if (
            p.health is not StateLevel.HIGH
            and p.hunger is not StateLevel.HIGH
            and p.thirst is not StateLevel.HIGH
        ):
            return (Action.REST, "resting to recover")

        return self._wander(p, "idle exploration")

    def _escape_action(self, p: Perception) -> Action:
        if _front_blocked(p):
            return Action.TURN_LEFT if self._rng.random() < 0.5 else Action.TURN_RIGHT
        return Action.MOVE_FORWARD

    def _escape_with_reason(self, p: Perception, reason: str) -> tuple[Action, str]:
        if not _front_blocked(p):
            return (Action.MOVE_FORWARD, reason)
        return (Action.TURN_RIGHT, reason + " (turn)")

    def _commit_or_act(
        self,
        p: Perception,
        facing: Direction,
        *,
        target_type: str,
        use: Action,
        label: str,
    ) -> tuple[Action, str]:
        # Standing on it: act now.
        if p.current_cell == target_type:
            return (use, f"on {label}")

        obs = _find_closest_disparity(p.left, p.right, target_type)
        if obs is None:
            return self._wander(p, f"seeking {label}")

        bearing, distance, _gt, shift = obs
        self.current_target = Target(
            type=target_type,
            bearing_rad=bearing,
            distance=distance,
            ttl=config.TARGET_COMMITMENT_TTL,
        )
        action, _ = self._pursue_target(p, facing)
        return (action, f"target committed: {target_type} (d≈{distance:.1f}, shift={shift})")

    def _pursue_target(
        self, p: Perception, facing: Direction
    ) -> tuple[Action, str]:
        assert self.current_target is not None
        tgt = self.current_target

        # Arrived: use the resource.
        if p.current_cell == tgt.type:
            use = Action.DRINK if tgt.type == "WATER" else Action.EAT
            return (use, f"target released: reached ({tgt.type})")

        tgt.ttl -= 1
        if tgt.ttl <= 0:
            self.current_target = None
            return self._wander(p, f"target released: ttl expired ({tgt.type})")

        facing_angle = _FACING_TO_ANGLE[facing]
        rel = _norm_angle(tgt.bearing_rad - facing_angle)

        reason = f"pursuing {tgt.type} (d≈{tgt.distance:.1f}, ttl={tgt.ttl})"

        # Within ±45° of facing: advance if clear, else release.
        if abs(rel) < math.radians(45):
            if _front_blocked(p):
                self.current_target = None
                return self._wander(p, f"target released: blocked ({tgt.type})")
            if self._memory_blocks_forward(self._last_position, self._last_facing):
                # Keep the target committed: next tick re-localizes bearing.
                turn = Action.TURN_RIGHT if rel >= 0 else Action.TURN_LEFT
                return (turn, f"pursuing {tgt.type} (hazard_memory: turn to avoid)")
            return (Action.MOVE_FORWARD, reason)

        # Otherwise turn toward the target.
        turn = Action.TURN_RIGHT if rel > 0 else Action.TURN_LEFT
        return (turn, reason)

    def _wander(self, p: Perception, reason: str) -> tuple[Action, str]:
        if _front_blocked(p):
            turn = Action.TURN_LEFT if self._rng.random() < 0.5 else Action.TURN_RIGHT
            return (turn, f"{reason} (blocked)")
        if self._memory_blocks_forward(self._last_position, self._last_facing):
            turn = Action.TURN_LEFT if self._rng.random() < 0.5 else Action.TURN_RIGHT
            return (turn, f"{reason} (hazard_memory)")
        roll = float(self._rng.random())
        forward_p = config.WANDER_FORWARD_PROB
        if roll < forward_p:
            return (Action.MOVE_FORWARD, reason)
        if roll < forward_p + (1 - forward_p) / 2:
            return (Action.TURN_LEFT, reason)
        return (Action.TURN_RIGHT, reason)
