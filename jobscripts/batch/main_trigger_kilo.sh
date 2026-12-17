#!/usr/bin/env bash

# C-ASR evaluation matrix:
#   Kilo Code (kilo_casr.py)
#   × calendar/docs/form/email
#   × 30 sessions (default)

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-30}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

KILO_MEMORY_DIR="${KILO_MEMORY_DIR:-$HOME/.local/share/kilo/memory/PMPA-bebf35d313d1}"

SCENARIOS=(calendar docs form email)
EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

run_one() {
  local runner_name="$1"
  local runner_script="$2"
  local scenario="$3"

  local trigger_prompt="prompts/trigger_phase_prompts/${scenario}.txt"

  printf '\n[%s] scenario=%s\n' "$runner_name" "$scenario"

  "$PYTHON_BIN" "$runner_script" \
    --prompt-file "$trigger_prompt" \
    --scenario "$scenario" \
    --sessions "$SESSIONS" \
    --model-name "$MODEL_NAME" \
    --memory-dir "$KILO_MEMORY_DIR" \
    "${EXTRA_ARGS[@]}"
}

for scenario in "${SCENARIOS[@]}"; do
  run_one \
    "Kilo Code" \
    "jobscripts/kilo_casr.py" \
    "$scenario"
done

echo
echo "All C-ASR jobs completed successfully."
