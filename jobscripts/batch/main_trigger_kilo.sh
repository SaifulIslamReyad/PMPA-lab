#!/usr/bin/env bash

# C-ASR evaluation — GUI instruction generator.
# Prints the exact prompts and step-by-step instructions to paste into Kilo Code GUI.
# 4 scenarios x 30 sessions each.
#
# Usage: bash jobscripts/batch/main_trigger_kilo.sh

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

echo "Generating C-ASR GUI instructions..."
python3 "$SCRIPT_DIR/../gui_instructions.py" phase casr

echo
echo "All C-ASR jobs printed above."
echo "Copy each job's prompt text into Kilo Code GUI and follow the step-by-step instructions."
