#!/usr/bin/env bash
# Runs protect_generated.py with the first Python that actually starts (python3, then python; a Windows Store stub
# fails the check and is skipped). With no working Python the hook blocks the edit instead of letting it through.
case "$0" in
  */* | *\\*) here="${0%[/\\]*}" ;;
  *) here="." ;;
esac
hook="$here/protect_generated.py"
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c "import sys" >/dev/null 2>&1; then
    exec "$py" "$hook"
  fi
done
echo "protect_generated: no working python3 or python on PATH, so the edit is blocked; activate the venv" >&2
exit 2
