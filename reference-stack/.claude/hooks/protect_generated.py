"""Claude Code PreToolUse hook: generated files are regenerated, never edited by hand.

Claude Code sends the tool call as JSON on stdin. When an Edit, Write or NotebookEdit targets a seed CSV
(dbt/seeds/*.csv, written by data/generate.py) or a sample (samples/*.md, written by scripts/export_samples.py),
the hook exits 2: the edit is blocked and the message on stderr tells the agent which command regenerates the
file. It also exits 2 when it cannot read the call (malformed JSON, no target path): a guard that cannot see
what it guards blocks. Every other call exits 0 and goes through the normal permission flow. CI's --check steps
are the backstop for anything that reaches the files another way.

protect_generated.sh starts this file with python3 or python, whichever works.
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


FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


class Malformed(Exception):
    pass


def verdict(call: object) -> str | None:
    """The reason to block this tool call, or None to let it through. Raises Malformed when it cannot tell."""
    if not isinstance(call, dict) or not isinstance(call.get("tool_name"), str):
        raise Malformed("the hook input is not a tool call")
    if call["tool_name"] not in FILE_TOOLS:
        return None
    tool_input = call.get("tool_input")
    if not isinstance(tool_input, dict):
        raise Malformed("the tool call has no tool_input")
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(target, str) or not target:
        raise Malformed(f"{call['tool_name']} has no file path")
    if "\x00" in target:
        raise Malformed("the file path contains a NUL character")
    cwd = call.get("cwd")
    if cwd is not None and not isinstance(cwd, str):
        raise Malformed("cwd is not a string")
    path = Path(target)
    if not path.is_absolute():
        path = Path(cwd or Path.cwd()) / path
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
        reason = verdict(json.loads(sys.stdin.buffer.read().decode("utf-8")))   # UTF-8 whatever the locale
    except (json.JSONDecodeError, UnicodeDecodeError, Malformed) as err:
        print(f"protect_generated: cannot read the tool call ({err}), so the edit is blocked", file=sys.stderr)
        return 2
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
