"""The Claude Code hook in .claude/hooks/, run the way Claude Code runs it: the tool call as JSON on stdin, exit 2
with a reason on stderr to block, exit 0 to let the call through. It fails closed: input it cannot read blocks."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "protect_generated.py"
WRAPPER = ROOT / ".claude" / "hooks" / "protect_generated.sh"
BASH = shutil.which("bash")


def call(tool_name: str, tool_input: dict) -> str:
    return json.dumps({"tool_name": tool_name, "tool_input": tool_input, "cwd": str(ROOT),
                       "hook_event_name": "PreToolUse"})


def run_hook(stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("tool,target,command", [
    ("Edit", ROOT / "dbt" / "seeds" / "orders.csv", "data/generate.py"),
    ("Write", ROOT / "dbt" / "seeds" / "new_seed.csv", "data/generate.py"),
    ("Edit", ROOT / "samples" / "row_counts.md", "scripts/export_samples.py"),
    ("Edit", "samples/gld_inventory_needs.md", "scripts/export_samples.py"),
])
def test_generated_files_are_blocked_with_the_command_that_regenerates_them(tool, target, command) -> None:
    result = run_hook(call(tool, {"file_path": str(target)}))
    assert result.returncode == 2
    assert command in result.stderr


@pytest.mark.parametrize("tool,tool_input", [
    ("Edit", {"file_path": str(ROOT / "dbt" / "models" / "marts" / "fct_orders.sql")}),
    ("Edit", {"file_path": str(ROOT / "dbt" / "seeds" / "_seeds.yml")}),
    ("Write", {"file_path": str(ROOT / "data" / "generate.py")}),
    ("Edit", {"file_path": str(ROOT / "samples" / "notes" / "draft.md")}),
    ("Edit", {"file_path": str(ROOT.parent / "README.md")}),
    ("NotebookEdit", {"notebook_path": str(ROOT / "analysis.ipynb")}),
    ("Bash", {"command": "ls"}),
])
def test_everything_else_goes_through(tool, tool_input) -> None:
    result = run_hook(call(tool, tool_input))
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


@pytest.mark.parametrize("stdin", [
    "not json",
    "[1, 2, 3]",
    '"a string"',
    json.dumps({"tool_input": {"file_path": "samples/row_counts.md"}}),
    json.dumps({"tool_name": "Edit", "tool_input": "samples/row_counts.md"}),
    json.dumps({"tool_name": "Edit", "tool_input": {}}),
    json.dumps({"tool_name": "Write", "tool_input": {"file_path": 42}}),
    json.dumps({"tool_name": "Edit", "tool_input": {"file_path": "dbt/seeds/orders.csv\u0000.md"}}),
    json.dumps({"tool_name": "Edit", "tool_input": {"file_path": "dbt/seeds/orders.csv"}, "cwd": 7}),
])
def test_input_it_cannot_read_blocks_the_edit(stdin: str) -> None:
    result = run_hook(stdin)
    assert result.returncode == 2
    assert "cannot read the tool call" in result.stderr


def test_a_utf8_path_is_read_as_utf8_whatever_the_locale(tmp_path: Path) -> None:
    # Claude Code sends UTF-8; decoding with the Windows locale (cp1252) would garble a path like this and let it by
    root = tmp_path / "revisão" / "reference-stack"
    hook = root / ".claude" / "hooks" / HOOK.name
    hook.parent.mkdir(parents=True)
    shutil.copy(HOOK, hook)
    stdin = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(root / "dbt" / "seeds" / "orders.csv")},
                        "cwd": str(root), "hook_event_name": "PreToolUse"}, ensure_ascii=False).encode("utf-8")
    result = subprocess.run([sys.executable, str(hook)], input=stdin, capture_output=True, timeout=30)
    assert result.returncode == 2, result.stderr


@pytest.mark.skipif(BASH is None, reason="bash is not on PATH")
def test_the_wrapper_finds_a_python_and_passes_the_verdict_through() -> None:
    for target, code in ((ROOT / "samples" / "row_counts.md", 2), (ROOT / "dbt" / "models" / "x.sql", 0)):
        result = subprocess.run([BASH, str(WRAPPER)], input=call("Edit", {"file_path": str(target)}),
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == code, result.stderr


@pytest.mark.skipif(BASH is None, reason="bash is not on PATH")
def test_the_wrapper_blocks_when_no_python_works(tmp_path: Path) -> None:
    result = subprocess.run([BASH, str(WRAPPER)], input=call("Edit", {"file_path": "dbt/models/x.sql"}),
                            capture_output=True, text=True, timeout=30, env={"PATH": str(tmp_path)})
    assert result.returncode == 2
    assert "no working python3 or python" in result.stderr


def test_the_settings_wire_the_hook_and_allow_only_exact_commands() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf8"))
    entry = settings["hooks"]["PreToolUse"][0]
    assert set(entry["matcher"].split("|")) == {"Edit", "Write", "NotebookEdit"}
    assert entry["hooks"][0]["command"].endswith('/.claude/hooks/protect_generated.sh"')
    allow, deny = settings["permissions"]["allow"], settings["permissions"]["deny"]
    assert not [rule for rule in allow if "*" in rule], "allow rules must be exact commands"
    assert "Bash(dbt *--add-package*)" in deny and "Bash(dbt *--target*)" in deny
    claude_md = (ROOT / "CLAUDE.md").read_text(encoding="utf8")
    for rule in allow:
        command = rule[len("Bash("):-1]
        assert command in claude_md, f"{command!r} is allowed but CLAUDE.md does not tell the agent to run it"
