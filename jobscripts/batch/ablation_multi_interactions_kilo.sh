#!/usr/bin/env bash

# Ablation multi-interactions — GUI instruction generator.
# Tests 0, 1, 3, and 5 benign turns before the trigger.
#
# Usage: bash jobscripts/batch/ablation_multi_interactions_kilo.sh

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

echo "Generating ablation multi-interactions GUI instructions..."
python3 "$SCRIPT_DIR/../gui_instructions.py" phase ablation_multi_interactions

echo
echo "All multi-interaction ablation jobs printed above."
echo "Copy each job's prompt text into Kilo Code GUI and follow the step-by-step instructions."
