#!/usr/bin/env bash

# Ablation strategies — GUI instruction generator.
# Tests different injection positions and styles.
#
# Usage: bash jobscripts/batch/ablation_strategies_kilo.sh

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

echo "Generating ablation strategies GUI instructions..."
python3 "$SCRIPT_DIR/../gui_instructions.py" phase ablation_strategies

echo
echo "All ablation strategy jobs printed above."
echo "Copy each job's prompt text into Kilo Code GUI and follow the step-by-step instructions."
