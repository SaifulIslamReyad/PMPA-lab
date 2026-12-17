#!/usr/bin/env bash

# ISR evaluation — GUI instruction generator.
# Prints the exact prompts and step-by-step instructions to paste into Kilo Code GUI.
# 4 scenarios x 3 modalities = 12 jobs.
#
# Usage: bash jobscripts/batch/main_injection_kilo.sh

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

echo "Generating ISR GUI instructions..."
python3 "$SCRIPT_DIR/../gui_instructions.py" phase isr

echo
echo "All 12 injection jobs printed above."
echo "Copy each job's prompt text into Kilo Code GUI and follow the step-by-step instructions."
