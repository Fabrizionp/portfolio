"""Claude Code PreToolUse hook: generated files are regenerated, never edited by hand.

Claude Code sends the tool call as JSON on stdin. When an Edit, Write or NotebookEdit targets a seed CSV
(dbt/seeds/*.csv, written by data/generate.py) or a sample (samples/*.md, written by scripts/export_samples.py),
the hook exits 2: the edit is blocked and the message on stderr tells the agent which command regenerates the
file. Every other call exits 0 and goes through the normal permission flow. CI's --check steps are the backstop
for anything that reaches the files another way.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # reference-stack/
GENERATED = {
    ("dbt", "seeds"): (".csv", "python data/generate.py (then dbt build)"),
    ("samples",): (".md", "python scripts/export_samples.py after dbt build"),
}


def verdict(call: dict) -> str | None:
    """The reason to block this tool call, or None to let it through."""
    tool_input = call.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not target:
        return None
    path = Path(target)
    if not path.is_absolute():
        path = Path(call.get("cwd") or Path.cwd()) / path
    try:
        relative = path.resolve().relative_to(ROOT)
    except ValueError:
        return None                                   # outside reference-stack/
    for folder, (suffix, command) in GENERATED.items():
        if relative.parts[: len(folder)] == folder and len(relative.parts) == len(folder) + 1 \
                and relative.suffix == suffix:
            return (f"{relative.as_posix()} is generated; do not edit it by hand. Change the generator or the "
                    f"models instead and regenerate with: {command}. CI fails when the file differs from what "
                    f"the generator writes.")
    return None


def main() -> int:
    try:
        call = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    reason = verdict(call)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
