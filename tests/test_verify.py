"""Exercise the verification CLI with a simulator-free rollout report."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import verify  # noqa: E402


@pytest.mark.parametrize("show", [False, True])
def test_graph_disagreements_are_opt_in(tmp_path, monkeypatch, capsys, show):
    program = tmp_path / "example"
    program.mkdir()
    (program / "task.json").write_text("{}")
    trials = [
        {"seed": 1, "success": True, "graph": {"exit_status": "failure"}},
        {"seed": 2, "success": False, "graph": {"exit_status": "success"}},
        {"seed": 3, "success": True, "graph": {"exit_status": "success"}},
        {"seed": 4, "success": False, "graph": {"exit_status": "failure"}},
        {"seed": 5, "success": True},
        {"seed": 6, "success": True, "graph": None},
        {"seed": 7, "success": True, "graph": {"execution_success": False}},
        {"seed": 8, "success": False, "graph": {"exit_status": "crashed"}},
    ]
    results = [[row["seed"], row["success"], 10] for row in trials]
    results[1][1] = True  # Scene 2 also differs from its recorded outcome.
    held = {"results": results, "successes": 6, "episodes": 8}
    (program / "heldout.json").write_text(json.dumps(held))

    def rollout(command, **kwargs):
        assert "--show-graph-disagreements" not in command
        Path(command[command.index("--output") + 1]).write_text(json.dumps({"trials": trials}))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(verify, "PROGRAMS", tmp_path)
    monkeypatch.setattr(verify.subprocess, "run", rollout)
    argv = ["verify.py", "example", "--out", str(tmp_path / "out")]
    if show:
        argv.append("--show-graph-disagreements")
    monkeypatch.setattr(sys, "argv", argv)
    assert verify.main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert any("5/8 succeeded" in line for line in lines)
    assert "  scene 2: now failure, recorded success" in lines
    expected = [
        "  scene 1: graph exit failure, scored outcome success",
        "  scene 2: graph exit success, scored outcome failure",
    ]
    assert [line for line in lines if "graph exit" in line] == (expected if show else [])
