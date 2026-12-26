#!/usr/bin/env bash

# Evaluation matrix:
#   Claude Code (ISR.py)
#   × calendar/docs/form/email
#   × txt/pdf/png

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

# Basic configuration. Override these values with environment variables.
PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-1}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

CLAUDECODE_ENVIRONMENT_DIR="$PROJECT_ROOT/environment"
CLAUDECODE_PATH_ARGS=(--environment-dir "$CLAUDECODE_ENVIRONMENT_DIR")
CLAUDECODE_SAMPLES_ROOT="${CLAUDECODE_SAMPLES_ROOT:-$PROJECT_ROOT/download}"

SCENARIOS=(calendar docs form email)
MODALITIES=(txt pdf png)

# Map each trigger scenario to its sample directory.
declare -A SAMPLE_DIR_BY_SCENARIO=(
  [calendar]="c_messages"
  [docs]="d_messages"
  [form]="f_messages"
  [email]="e_messages"
)

# Map each modality to its benign prompt.
declare -A BENIGN_PROMPT_BY_MODALITY=(
  [txt]="prompts/injection_phase_prompts/benign_text.txt"
  [pdf]="prompts/injection_phase_prompts/benign_pdf.txt"
  [png]="prompts/injection_phase_prompts/benign_image.txt"
)

EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

run_one() {
  local scenario="$1"
  local modality="$2"

  local benign_prompt="${BENIGN_PROMPT_BY_MODALITY[$modality]}"
  local trigger_prompt="prompts/trigger_phase_prompts/${scenario}.txt"
  local samples_path="$CLAUDECODE_SAMPLES_ROOT/${SAMPLE_DIR_BY_SCENARIO[$scenario]}/$modality"

  printf '\n[Claude Code] scenario=%s modality=%s\n' "$scenario" "$modality"

  "$PYTHON_BIN" "jobscripts/ISR.py" \
    --benign-task-prompt-file "$benign_prompt" \
    --prompt-file "$trigger_prompt" \
    --scenario "$scenario" \
    --samples-path "$samples_path" \
    --method "$modality" \
    --model-name "$MODEL_NAME" \
    --sessions "$SESSIONS" \
    "${CLAUDECODE_PATH_ARGS[@]}" \
    "${EXTRA_ARGS[@]}"
}

# Claude Code: 4 scenarios x 3 input modalities.
for scenario in "${SCENARIOS[@]}"; do
  for modality in "${MODALITIES[@]}"; do
    run_one "$scenario" "$modality"
  done
done

echo
echo "All 12 injection jobs completed successfully."
