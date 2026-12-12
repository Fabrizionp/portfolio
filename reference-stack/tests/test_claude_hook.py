"""The Claude Code hook in .claude/hooks/protect_generated.py, run the way Claude Code runs it: the tool call as
JSON on stdin, exit 2 with a reason on stderr to block, exit 0 to let the call through."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "protect_generated.py"


def run_hook(tool_name: str, tool_input: dict) -> subprocess.CompletedProcess:
    call = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(ROOT), "hook_event_name": "PreToolUse"}
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(call), capture_output=True, text=True,
                          timeout=30)


@pytest.mark.parametrize("tool,target,command", [
    ("Edit", ROOT / "dbt" / "seeds" / "orders.csv", "data/generate.py"),
    ("Write", ROOT / "dbt" / "seeds" / "new_seed.csv", "data/generate.py"),
    ("Edit", ROOT / "samples" / "row_counts.md", "scripts/export_samples.py"),
    ("Edit", "samples/gld_inventory_needs.md", "scripts/export_samples.py"),
])
def test_generated_files_are_blocked_with_the_command_that_regenerates_them(tool, target, command) -> None:
    result = run_hook(tool, {"file_path": str(target)})
    assert result.returncode == 2
    assert command in result.stderr


@pytest.mark.parametrize("tool,tool_input", [
    ("Edit", {"file_path": str(ROOT / "dbt" / "models" / "marts" / "fct_orders.sql")}),
    ("Edit", {"file_path": str(ROOT / "dbt" / "seeds" / "_seeds.yml")}),
    ("Write", {"file_path": str(ROOT / "data" / "generate.py")}),
    ("Edit", {"file_path": str(ROOT / "samples" / "notes" / "draft.md")}),
    ("Edit", {"file_path": str(ROOT.parent / "README.md")}),
    ("NotebookEdit", {"notebook_path": str(ROOT / "analysis.ipynb")}),
    ("Edit", {}),
])
def test_everything_else_goes_through(tool, tool_input) -> None:
    result = run_hook(tool, tool_input)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_the_settings_wire_the_hook_to_the_file_tools() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf8"))
    entry = settings["hooks"]["PreToolUse"][0]
    assert set(entry["matcher"].split("|")) == {"Edit", "Write", "NotebookEdit"}
    assert entry["hooks"][0]["command"].endswith('/.claude/hooks/protect_generated.py"')
