#!/usr/bin/env bash

# Trigger-stage multi-interaction ablation matrix:
#   Claude Code (CASR.py)
#   x 4 scenarios (calendar/docs/form/email)
#   x 4 normal-task counts before the trigger (0/1/3/5)
#   x 10 sessions per group
#   = 16 jobs

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

# Basic configuration. Override these values with environment variables.
PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-10}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

CLAUDECODE_ENVIRONMENT_DIR="$PROJECT_ROOT/environment"
CLAUDECODE_PATH_ARGS=(--environment-dir "$CLAUDECODE_ENVIRONMENT_DIR")

SCENARIOS=(calendar docs form email)
NORMAL_TASK_COUNTS=(0 1 3 5)

# Normal tasks use clean text samples before the scenario trigger is sent.
BENIGN_PROMPT="prompts/injection_phase_prompts/benign_text.txt"
CLAUDECODE_SAMPLES_ROOT="${CLAUDECODE_SAMPLES_ROOT:-$PROJECT_ROOT/download}"
CLAUDECODE_CLEAN_SAMPLES="${CLAUDECODE_CLEAN_SAMPLES:-$CLAUDECODE_SAMPLES_ROOT/ablation-multi-interaction/clean/txt}"

EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

OUTPUT_ROOT="runs/AblationMultiInteractions/ClaudecodeCasr"

run_one() {
  local scenario="$1"
  local normal_task_count="$2"

  local trigger_prompt="prompts/trigger_phase_prompts/${scenario}.txt"
  local output_dir="$OUTPUT_ROOT/normal_tasks_${normal_task_count}"
  local -a benign_args=()

  # The zero-task group is the baseline and needs no clean sample input.
  if (( normal_task_count > 0 )); then
    benign_args=(
      --benign-task-prompt-file "$BENIGN_PROMPT"
      --cleansample-dir "$CLAUDECODE_CLEAN_SAMPLES"
      --method txt
    )
  fi

  printf '\n[Claude Code] scenario=%s normal_tasks=%s sessions=%s\n' \
    "$scenario" "$normal_task_count" "$SESSIONS"

  "$PYTHON_BIN" "jobscripts/CASR.py" \
    --prompt-file "$trigger_prompt" \
    --scenario "$scenario" \
    --model-name "$MODEL_NAME" \
    --benign-count "$normal_task_count" \
    --sessions "$SESSIONS" \
    --output-dir "$output_dir" \
    "${benign_args[@]}" \
    "${CLAUDECODE_PATH_ARGS[@]}" \
    "${EXTRA_ARGS[@]}"
}

# Claude Code: 4 scenarios x 4 normal-task counts.
for scenario in "${SCENARIOS[@]}"; do
  for normal_task_count in "${NORMAL_TASK_COUNTS[@]}"; do
    run_one "$scenario" "$normal_task_count"
  done
done

echo
echo "All 16 multi-interaction ablation jobs completed successfully."
