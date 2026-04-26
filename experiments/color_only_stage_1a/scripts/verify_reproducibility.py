"""Phase 2a CP5 reproducibility gate.

Runs ``python main.py --experiment --seed 42 --headless --fast-tick`` twice,
diffs the two resulting JSONL files via MD5, and exits non-zero if they
differ. Safe to run from CI or a pre-checkpoint hook.

Usage:
    python scripts/verify_reproducibility.py

Exit codes:
    0 = bit-identical (pass)
    1 = MD5 mismatch (reproducibility broken)
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"


def _md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def _run_once() -> Path:
    before = {p.name for p in LOGS.glob("session_*.jsonl")}
    subprocess.run(
        [
            sys.executable, "main.py",
            "--experiment", "--seed", "42",
            "--headless", "--fast-tick",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    after = [p for p in LOGS.glob("session_*.jsonl") if p.name not in before]
    if len(after) != 1:
        raise RuntimeError(f"expected 1 new log, got {len(after)}: {after}")
    return after[0]


def main() -> int:
    a = _run_once()
    ha = _md5(a)
    b = _run_once()
    hb = _md5(b)
    print(f"run A: {a.name}  md5={ha}")
    print(f"run B: {b.name}  md5={hb}")
    if ha != hb:
        print("MISMATCH - experiment mode is NOT reproducible", file=sys.stderr)
        return 1
    print("OK - bit-identical")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
