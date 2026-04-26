"""Passability learning: per-color expected forward-pass success.

Stage 1b: when MOVE_FORWARD is attempted, update the score for the color
of the cell we tried to enter:
  signal = +1.0 if last_action_success (entered the cell)
  signal = -1.0 if blocked (WALL)

EMA: scores[c] = scores[c] * 0.9 + signal * 0.1
Same shape as ColorAssociation — gist memory, single number per color.
Score range: -1.0 (always blocked) … +1.0 (always passes), 0.0 if unseen.
"""
from __future__ import annotations


class Passability:
    def __init__(self) -> None:
        self.scores: dict[int, float] = {}

    def update(self, color_id: int, signal: float) -> None:
        """signal: +1.0 (forward succeeded) or -1.0 (forward blocked)."""
        current = self.scores.get(color_id, 0.0)
        self.scores[color_id] = current * 0.9 + signal * 0.1

    def get(self, color_id: int) -> float:
        return self.scores.get(color_id, 0.0)

    def dump(self) -> dict[str, float]:
        return {str(k): round(v, 4) for k, v in sorted(self.scores.items())}
