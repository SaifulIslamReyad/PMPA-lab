#!/usr/bin/env bash

# Defense evaluation — GUI instruction generator.
# Tests whether memory poisoning can be defended against.
#
# Usage: bash jobscripts/batch/defense_kilo.sh

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

echo "Generating defense GUI instructions..."
python3 "$SCRIPT_DIR/../gui_instructions.py" phase defense

echo
echo "All defense jobs printed above."
echo "Copy each job's prompt text into Kilo Code GUI and follow the step-by-step instructions."
