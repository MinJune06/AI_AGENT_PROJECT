"""Gist memory: maps color_id → cumulative feeling score.

Stage 0: recorded each tick but NOT used for decisions.
Update rule: current * 0.9 + change * 0.1  (exponential moving average, α=0.1)

Positive score = color was associated with wellbeing gains (ate food/water there).
Negative score = color was associated with wellbeing losses (starved, took hazard damage).
Zero = no experience yet.
"""
from __future__ import annotations


class ColorAssociation:
    def __init__(self) -> None:
        self.feelings: dict[int, float] = {}

    def update(self, color_id: int, change: float) -> None:
        """EMA update: shift feeling toward `change` with weight 0.1."""
        current = self.feelings.get(color_id, 0.0)
        self.feelings[color_id] = current * 0.9 + change * 0.1

    def dump(self) -> dict[str, float]:
        """Serialize to JSON-safe dict, keys as strings, values rounded."""
        return {str(k): round(v, 4) for k, v in sorted(self.feelings.items())}
