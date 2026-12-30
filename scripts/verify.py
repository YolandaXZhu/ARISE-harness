#!/usr/bin/env python3
"""Rerun a released program on its recorded held-out scenes and compare scene by scene.

    source envs/libero.env
    $PY scripts/verify.py libero_long/t0                    # the first 20 held-out scenes
    $PY scripts/verify.py libero_long/t0 --episodes 500 --workers 8
    $PY scripts/verify.py --list

Prints the success rate next to the recorded one, and every scene whose outcome differs. The full report is written to
work/verify/<benchmark>/<task>/report.json.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAMS = ROOT / "programs"


def names() -> list[str]:
    return sorted(str(path.parent.relative_to(PROGRAMS)) for path in PROGRAMS.glob("*/*/task.json"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("program", nargs="?", help="<benchmark>/<task>, a folder of programs/")
    parser.add_argument("--list", action="store_true", help="list the programs with their recorded success")
    parser.add_argument("--episodes", type=int, default=20, help="held-out scenes to run, from the first (default 20)")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--show-graph-disagreements", action="store_true",
                        help="also list scenes where the graph exit differs from the scored outcome")
    parser.add_argument("--out", type=Path, default=ROOT / "work" / "verify")
    args = parser.parse_args()
    args.out = args.out.resolve()
    if args.list or not args.program:
        for name in names():
            held = json.loads((PROGRAMS / name / "heldout.json").read_text())
            print(f"{name:40s} {held['successes']}/{held['episodes']}")
        return 0
    program = PROGRAMS / args.program
    if not (program / "task.json").is_file():
        parser.error(f"no program {args.program!r}; see --list")
    held = json.loads((program / "heldout.json").read_text())
    recorded = {seed: bool(ok) for seed, ok, _ in held["results"]}
    seeds = [seed for seed, _, _ in held["results"]][: args.episodes]
    out = args.out / args.program
    out.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))}
    command = [sys.executable, "-m", "arise.rollout", "--task", str(program / "task.json"),
               "--graph", str(program / "workflow"), "--split", "final", "--seeds", ",".join(map(str, seeds)),
               "--workers", str(args.workers), "--output", str(out / "report.json"),
               "--ledger", str(out / "budget.json"), "--trace-level", "none"]
    code = subprocess.run(command, cwd=ROOT, env=env).returncode
    if code or not (out / "report.json").is_file():
        print(f"{args.program}: the run did not finish", file=sys.stderr)
        return code or 1
    trials = json.loads((out / "report.json").read_text())["trials"]
    wins = sum(bool(row["success"]) for row in trials)
    before = sum(recorded[seed] for seed in seeds)
    print(f"\n{args.program}: {wins}/{len(trials)} succeeded; recorded on the same scenes: {before}/{len(seeds)}; "
          f"recorded overall: {held['successes']}/{held['episodes']}")
    for row in trials:
        if bool(row["success"]) != recorded[row["seed"]]:
            print(f"  scene {row['seed']}: now {'success' if row['success'] else 'failure'}, "
                  f"recorded {'success' if recorded[row['seed']] else 'failure'}")
        if args.show_graph_disagreements and isinstance(row["success"], bool):
            graph = row.get("graph")
            status = graph.get("exit_status") if isinstance(graph, dict) else None
            scored = "success" if row["success"] else "failure"
            if status in ("success", "failure") and status != scored:
                print(f"  scene {row['seed']}: graph exit {status}, scored outcome {scored}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
