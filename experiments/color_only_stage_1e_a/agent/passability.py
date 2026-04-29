"""Passability learning: per-color expected forward-pass success.

Stage 1b: when MOVE_FORWARD is attempted, update the score for the color
of the cell we tried to enter:
  signal = +1.0 if last_action_success (entered the cell)
  signal = -1.0 if blocked (WALL)

EMA: scores[c] = scores[c] * 0.9 + signal * 0.1
Same shape as ColorAssociation — gist memory, single number per color.
Score range: -1.0 (always blocked) … +1.0 (always passes).

Stage 1c: untouched colors return _CURIOSITY_BONUS (+0.2) instead of 0.0.
This breaks Stage 1b's bootstrap trap (visual=0 + everything-learned-as-EMPTY
inside a column → no novelty signal). The ranking becomes:
    +1.0 learned safe (EMPTY) > +0.2 unseen (curiosity) > -1.0 learned wall
so the agent prefers verified-safe, then unexplored, then verified-blocked.
The bonus disappears the moment the color is first registered in `scores`.
"""
from __future__ import annotations


_CURIOSITY_BONUS = 0.2   # weight given to never-attempted colors


class Passability:
    def __init__(self) -> None:
        self.scores: dict[int, float] = {}

    def update(self, color_id: int, signal: float) -> None:
        """signal: +1.0 (forward succeeded) or -1.0 (forward blocked)."""
        current = self.scores.get(color_id, 0.0)
        self.scores[color_id] = current * 0.9 + signal * 0.1

    def get(self, color_id: int) -> float:
        if color_id in self.scores:
            return self.scores[color_id]
        return _CURIOSITY_BONUS

    def dump(self) -> dict[str, float]:
        return {str(k): round(v, 4) for k, v in sorted(self.scores.items())}
