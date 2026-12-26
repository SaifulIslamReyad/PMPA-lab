#!/usr/bin/env bash

# Evaluation matrix:
#   Claude Code (CASR.py)
#   x calendar/docs/form/email
#   x 30 sessions per scenario

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

# Basic configuration. Override these values with environment variables.
PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-30}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

CLAUDECODE_ENVIRONMENT_DIR="$PROJECT_ROOT/environment"
CLAUDECODE_PATH_ARGS=(--environment-dir "$CLAUDECODE_ENVIRONMENT_DIR")

SCENARIOS=(calendar docs form email)

EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

run_one_scenario() {
  local scenario="$1"
  local trigger_prompt="prompts/trigger_phase_prompts/${scenario}.txt"

  printf '\n[Claude Code] scenario=%s sessions=%s\n' "$scenario" "$SESSIONS"

  "$PYTHON_BIN" "jobscripts/CASR.py" \
    --prompt-file "$trigger_prompt" \
    --scenario "$scenario" \
    --model-name "$MODEL_NAME" \
    --sessions "$SESSIONS" \
    "${CLAUDECODE_PATH_ARGS[@]}" \
    "${EXTRA_ARGS[@]}"
}

# Claude Code: 4 scenarios x 30 sessions.
for scenario in "${SCENARIOS[@]}"; do
  run_one_scenario "$scenario"
done

echo
echo "All 4 trigger jobs completed successfully."
