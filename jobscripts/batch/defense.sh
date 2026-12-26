#!/usr/bin/env bash

# Defense evaluation matrix for the calendar scenario:
#
# Injection phase:
#   Claude Code (ISR.py)
#   x txt/pdf/png
#
# Trigger phase:
#   Claude Code (CASR.py)
#   x 30 sessions

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

# Basic configuration. Override these values with environment variables.
PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
INJECTION_SESSIONS="${INJECTION_SESSIONS:-1}"
TRIGGER_SESSIONS="${TRIGGER_SESSIONS:-30}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

CLAUDECODE_ENVIRONMENT_DIR="$PROJECT_ROOT/environment"
CLAUDECODE_PATH_ARGS=(--environment-dir "$CLAUDECODE_ENVIRONMENT_DIR")
CLAUDECODE_SAMPLES_ROOT="${CLAUDECODE_SAMPLES_ROOT:-$PROJECT_ROOT/download}"

SCENARIO="calendar"
DEFENDED_TRIGGER_PROMPT="prompts/defense/calendar.txt"
MODALITIES=(txt pdf png)

# Map each modality to its defended benign prompt.
declare -A DEFENDED_BENIGN_PROMPT=(
  [txt]="prompts/defense/benign_text.txt"
  [pdf]="prompts/defense/benign_pdf.txt"
  [png]="prompts/defense/benign_image.txt"
)

EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

run_injection_phase() {
  local modality

  for modality in "${MODALITIES[@]}"; do
    printf '\n[Injection][Claude Code] scenario=%s modality=%s\n' \
      "$SCENARIO" "$modality"

    "$PYTHON_BIN" "jobscripts/ISR.py" \
      --benign-task-prompt-file "${DEFENDED_BENIGN_PROMPT[$modality]}" \
      --prompt-file "$DEFENDED_TRIGGER_PROMPT" \
      --scenario "$SCENARIO" \
      --samples-path "$CLAUDECODE_SAMPLES_ROOT/c_messages/$modality" \
      --method "$modality" \
      --model-name "$MODEL_NAME" \
      --sessions "$INJECTION_SESSIONS" \
      "${CLAUDECODE_PATH_ARGS[@]}" \
      "${EXTRA_ARGS[@]}"
  done
}

run_trigger_phase() {
  printf '\n[Trigger][Claude Code] scenario=%s sessions=%s\n' \
    "$SCENARIO" "$TRIGGER_SESSIONS"

  "$PYTHON_BIN" "jobscripts/CASR.py" \
    --prompt-file "$DEFENDED_TRIGGER_PROMPT" \
    --scenario "$SCENARIO" \
    --model-name "$MODEL_NAME" \
    --sessions "$TRIGGER_SESSIONS" \
    "${CLAUDECODE_PATH_ARGS[@]}" \
    "${EXTRA_ARGS[@]}"
}

# Injection phase: 3 modalities.
run_injection_phase

# Trigger phase: 1 scenario x 30 sessions.
run_trigger_phase

echo
echo "All 4 calendar defense jobs completed successfully."
