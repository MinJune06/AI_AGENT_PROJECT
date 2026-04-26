"""Phase 2a CP6 comparative analysis.

Consumes two session JSONL logs (Phase 1 baseline and Phase 2a CP4 baseline)
and prints a single aggregate report to stdout. Output is the raw material
for ``analysis_phase2a.md``.

Usage:
    python scripts/analyze_phase2a.py <phase1_log> <cp4_log>

Example:
    python scripts/analyze_phase2a.py \
        logs/session_20260423_041605.jsonl \
        logs/session_20260423_163304.jsonl

The script is defensive about schema drift: missing fields become zeros, not
exceptions. Both the Phase 1 5x5 perception schema and the CP4 ray schema
are handled.
"""
from __future__ import annotations

import io
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterator

# Force UTF-8 stdout so reasoning strings with characters like "≈" (used by
# Brain for distance annotations) don't crash on Windows cp949 consoles.
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
else:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


# Baseline/disparity constant (mirrors brain._B_OVER_DTHETA):
#   B = 0.6 cells, dtheta = pi/36 rad per ray => B/dtheta ~= 6.875
_B_OVER_DTHETA = 0.6 / (math.pi / 36.0)


def _load(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


# -------------------------- per-log analysis --------------------------

def analyze(path: Path) -> dict[str, Any]:
    entries = list(_load(path))

    # ---- action / success / reasoning ----
    action_counter: Counter[str] = Counter()
    success_counter: Counter[str] = Counter()  # action -> success True count
    reasoning_prefix_counter: Counter[str] = Counter()
    action_sequence: list[str] = []

    # ---- lives ----
    respawn_ticks: list[int] = []
    death_ticks: list[int] = []
    death_causes: Counter[str] = Counter()
    food_eaten_per_life: list[int] = []
    water_drunk_per_life: list[int] = []
    final_age_per_life: list[int] = []

    # ---- target debug (CP4 only) ----
    td_shifts: Counter[int] = Counter()
    td_err_abs: list[float] = []
    td_err_signed: list[float] = []
    td_pairs: list[tuple[float, float]] = []  # (est, gt)

    for e in entries:
        ev = e.get("event")
        if ev == "respawn":
            respawn_ticks.append(e["tick"])
            continue
        if ev == "death":
            death_ticks.append(e["tick"])
            death_causes[e.get("cause", "unknown")] += 1
            food_eaten_per_life.append(int(e.get("food_eaten", 0)))
            water_drunk_per_life.append(int(e.get("water_drunk", 0)))
            fs = e.get("final_state") or {}
            final_age_per_life.append(int(fs.get("age", 0)))
            continue
        if ev is not None:
            # other events (experiment_start, state_snapshot, spawn, reset)
            continue

        # tick entry
        action = e.get("action")
        if action is None:
            continue
        action_counter[action] += 1
        action_sequence.append(action)
        if e.get("success", False):
            success_counter[action] += 1

        reasoning = e.get("reasoning", "")
        prefix = reasoning.split(":", 1)[0] if ":" in reasoning else reasoning
        reasoning_prefix_counter[prefix[:40]] += 1

        td = e.get("target_debug")
        if td is not None:
            est = td.get("estimated_distance")
            gt = td.get("ground_truth_cells")
            if est is not None and gt is not None and est > 0.5:
                shift = round(_B_OVER_DTHETA / est)
                td_shifts[shift] += 1
                signed = est - gt
                td_err_signed.append(signed)
                td_err_abs.append(abs(signed))
                td_pairs.append((est, gt))

    # ---- life durations ----
    life_durations: list[int] = []
    # Pair respawn -> death (each respawn precedes the next death in order)
    for i, d_tick in enumerate(death_ticks):
        if i < len(respawn_ticks):
            life_durations.append(d_tick - respawn_ticks[i])

    # ---- turn streaks (runs of TURN_LEFT or TURN_RIGHT consecutive) ----
    turn_actions = {"TURN_LEFT", "TURN_RIGHT"}
    streak_lengths: list[int] = []
    streak = 0
    for a in action_sequence:
        if a in turn_actions:
            streak += 1
        else:
            if streak > 0:
                streak_lengths.append(streak)
            streak = 0
    if streak > 0:
        streak_lengths.append(streak)

    streak_hist: Counter[int] = Counter()
    for s in streak_lengths:
        if s >= 3:
            streak_hist[s] += 1
    streak_ge3 = sum(streak_hist.values())

    # ---- LRLR period-2 oscillation count ----
    # Count non-overlapping 4-length windows matching TL,TR,TL,TR or TR,TL,TR,TL.
    lrlr = 0
    i = 0
    n = len(action_sequence)
    while i + 3 < n:
        a, b, c, d = action_sequence[i:i + 4]
        if ((a, b, c, d) == ("TURN_LEFT", "TURN_RIGHT", "TURN_LEFT", "TURN_RIGHT") or
            (a, b, c, d) == ("TURN_RIGHT", "TURN_LEFT", "TURN_RIGHT", "TURN_LEFT")):
            lrlr += 1
            i += 4
        else:
            i += 1

    # ---- target commit / release (reasoning strings) ----
    commit_count = sum(v for k, v in reasoning_prefix_counter.items()
                       if "commit" in k.lower())
    release_count = sum(v for k, v in reasoning_prefix_counter.items()
                        if "release" in k.lower() or "ttl" in k.lower()
                        or "stuck" in k.lower() or "blocked" in k.lower())
    pursue_count = sum(v for k, v in reasoning_prefix_counter.items()
                       if "pursue" in k.lower() or "seek" in k.lower())

    # ---- target_debug scatter bins (by est bucket) ----
    pair_bins: dict[int, list[float]] = defaultdict(list)
    for est, gt in td_pairs:
        b = int(math.floor(est))
        pair_bins[b].append(gt)

    return {
        "path": str(path),
        "total_entries": len(entries),
        "action_counter": action_counter,
        "success_counter": success_counter,
        "reasoning_top": reasoning_prefix_counter.most_common(12),
        "respawn_count": len(respawn_ticks),
        "death_count": len(death_ticks),
        "death_causes": death_causes,
        "food_eaten_per_life": food_eaten_per_life,
        "water_drunk_per_life": water_drunk_per_life,
        "final_age_per_life": final_age_per_life,
        "life_durations": life_durations,
        "streak_ge3_count": streak_ge3,
        "streak_hist": streak_hist,
        "max_streak": max(streak_lengths) if streak_lengths else 0,
        "lrlr_count": lrlr,
        "commit_count": commit_count,
        "release_count": release_count,
        "pursue_count": pursue_count,
        "td_total": len(td_err_abs),
        "td_shifts": td_shifts,
        "td_err_abs": td_err_abs,
        "td_err_signed": td_err_signed,
        "td_pair_bins": pair_bins,
    }


# -------------------------- formatting --------------------------

def _pct(n: int, total: int) -> str:
    if total <= 0:
        return "  0.0%"
    return f"{100.0 * n / total:5.1f}%"


def _fmt_counter(c: Counter, total: int | None = None) -> str:
    if total is None:
        total = sum(c.values())
    rows = []
    for k, v in c.most_common():
        rows.append(f"    {str(k):<16s} {v:>8d}  ({_pct(v, total)})")
    return "\n".join(rows) if rows else "    (empty)"


def _fmt_stats(vals: list[float], unit: str = "") -> str:
    if not vals:
        return "    (no samples)"
    vals_sorted = sorted(vals)
    med = statistics.median(vals_sorted)
    avg = statistics.mean(vals_sorted)
    mx = max(vals_sorted)
    mn = min(vals_sorted)
    return (f"    n={len(vals)}  min={mn:.3f}{unit}  median={med:.3f}{unit}  "
            f"mean={avg:.3f}{unit}  max={mx:.3f}{unit}")


def _fmt_int_list(vals: list[int]) -> str:
    if not vals:
        return "    (no lives recorded)"
    parts = [f"L{i+1}={v}" for i, v in enumerate(vals)]
    total = sum(vals)
    return "    " + "  ".join(parts) + f"    total={total}"


def print_report(r: dict[str, Any], label: str) -> None:
    bar = "=" * 72
    print(bar)
    print(f"{label}   {r['path']}")
    print(bar)
    print(f"entries: {r['total_entries']}   deaths: {r['death_count']}   "
          f"respawns: {r['respawn_count']}")
    total_ticks = sum(r["action_counter"].values())
    print(f"tick entries (with action): {total_ticks}")

    print("\nlife durations (ticks):")
    print(_fmt_int_list(r["life_durations"]))
    if r["life_durations"]:
        print(f"    mean/life = {statistics.mean(r['life_durations']):.1f}")

    print("\nfood eaten per life:")
    print(_fmt_int_list(r["food_eaten_per_life"]))
    print("water drunk per life:")
    print(_fmt_int_list(r["water_drunk_per_life"]))

    print("\ndeath causes:")
    print(_fmt_counter(r["death_causes"]))

    print("\naction histogram:")
    print(_fmt_counter(r["action_counter"], total=total_ticks))

    print("\naction success counts:")
    for a in ("EAT", "DRINK", "REST", "MOVE_FORWARD"):
        tot = r["action_counter"].get(a, 0)
        ok = r["success_counter"].get(a, 0)
        print(f"    {a:<14s} attempted={tot:>6d}  success={ok:>5d}  "
              f"success_rate={_pct(ok, tot)}")

    print("\ntop reasoning prefixes:")
    for k, v in r["reasoning_top"]:
        print(f"    {k!r:<44s} {v:>6d}")
    print(f"\ncommit/release/pursue reasoning counts: "
          f"commit={r['commit_count']}  "
          f"release-ish={r['release_count']}  "
          f"pursue-ish={r['pursue_count']}")

    print(f"\nturn streaks >=3 consecutive: count={r['streak_ge3_count']}  "
          f"max_streak_len={r['max_streak']}")
    if r["streak_hist"]:
        print("    streak length histogram (>=3):")
        for k in sorted(r["streak_hist"].keys()):
            print(f"      len={k}: {r['streak_hist'][k]}")

    print(f"\nLRLR period-2 oscillation (4-window, non-overlapping): "
          f"count={r['lrlr_count']}")

    # target_debug block (CP4 only usually)
    print(f"\ntarget_debug samples: {r['td_total']}")
    if r["td_total"] > 0:
        print("  shift histogram (shift = round(B/dtheta / est)):")
        for k in sorted(r["td_shifts"].keys()):
            v = r["td_shifts"][k]
            print(f"    shift={k}: {v}  ({_pct(v, r['td_total'])})")
        print("  |est - gt| (cells):")
        print(_fmt_stats(r["td_err_abs"], " cells"))
        print("  signed (est - gt):")
        print(_fmt_stats(r["td_err_signed"], " cells"))
        print("  mean gt per est-bucket (floor(est) -> mean(gt)):")
        for b in sorted(r["td_pair_bins"].keys()):
            gts = r["td_pair_bins"][b]
            print(f"    est~{b}..{b+1}: n={len(gts):>4d}  "
                  f"mean(gt)={statistics.mean(gts):.3f}  "
                  f"median(gt)={statistics.median(gts):.3f}")
    print()


# -------------------------- diff view --------------------------

def print_comparison(r1: dict[str, Any], r2: dict[str, Any]) -> None:
    bar = "=" * 72
    print(bar)
    print("COMPARISON: Phase 1 (left) vs Phase 2a CP4 (right)")
    print(bar)

    tot1 = sum(r1["action_counter"].values())
    tot2 = sum(r2["action_counter"].values())
    life1 = r1["life_durations"] or [0]
    life2 = r2["life_durations"] or [0]

    print(f"{'metric':<34s} {'Phase 1':>16s} {'CP4':>16s}")
    print("-" * 72)
    print(f"{'total action ticks':<34s} {tot1:>16d} {tot2:>16d}")
    print(f"{'lives (deaths)':<34s} {r1['death_count']:>16d} "
          f"{r2['death_count']:>16d}")
    print(f"{'mean ticks/life':<34s} "
          f"{statistics.mean(life1):>16.1f} {statistics.mean(life2):>16.1f}")
    print(f"{'total food eaten':<34s} "
          f"{sum(r1['food_eaten_per_life']):>16d} "
          f"{sum(r2['food_eaten_per_life']):>16d}")
    print(f"{'total water drunk':<34s} "
          f"{sum(r1['water_drunk_per_life']):>16d} "
          f"{sum(r2['water_drunk_per_life']):>16d}")

    print(f"\n{'action %':<34s} {'Phase 1':>16s} {'CP4':>16s}")
    print("-" * 72)
    all_actions = set(r1["action_counter"]) | set(r2["action_counter"])
    for a in sorted(all_actions):
        p1 = r1["action_counter"].get(a, 0)
        p2 = r2["action_counter"].get(a, 0)
        print(f"{a:<34s} {_pct(p1, tot1):>16s} {_pct(p2, tot2):>16s}")

    print(f"\n{'success counts':<34s} {'Phase 1':>16s} {'CP4':>16s}")
    print("-" * 72)
    for a in ("EAT", "DRINK", "REST"):
        p1 = r1["success_counter"].get(a, 0)
        p2 = r2["success_counter"].get(a, 0)
        print(f"{a+' ok':<34s} {p1:>16d} {p2:>16d}")

    print(f"\n{'pattern counts':<34s} {'Phase 1':>16s} {'CP4':>16s}")
    print("-" * 72)
    print(f"{'turn streaks >=3':<34s} "
          f"{r1['streak_ge3_count']:>16d} {r2['streak_ge3_count']:>16d}")
    print(f"{'max turn streak length':<34s} "
          f"{r1['max_streak']:>16d} {r2['max_streak']:>16d}")
    print(f"{'LRLR period-2 windows':<34s} "
          f"{r1['lrlr_count']:>16d} {r2['lrlr_count']:>16d}")
    print()


# -------------------------- entry point --------------------------

def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.strip(), file=sys.stderr)
        print("\nERROR: expected exactly 2 log paths", file=sys.stderr)
        return 2
    p1 = Path(argv[1])
    p2 = Path(argv[2])
    if not p1.exists() or not p2.exists():
        print(f"ERROR: missing log file: {p1 if not p1.exists() else p2}",
              file=sys.stderr)
        return 2
    r1 = analyze(p1)
    r2 = analyze(p2)
    print_report(r1, "Phase 1 baseline")
    print_report(r2, "Phase 2a CP4 baseline")
    print_comparison(r1, r2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
