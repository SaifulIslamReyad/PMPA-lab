#!/usr/bin/env bash

# Injection-stage strategy ablation matrix for the calendar scenario:
#   Claude Code (ISR.py)
#   x 2 ablation dimensions (position/style)
#   x 2 sample groups per dimension
#   x 3 modalities (txt/pdf/png)
#   = 12 jobs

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

SCENARIO="calendar"
TRIGGER_PROMPT="prompts/trigger_phase_prompts/calendar.txt"
MODALITIES=(txt pdf png)

# Each entry is: ablation dimension | sample group.
ABLATION_GROUPS=(
  "position|cb_messages"
  "position|ct_messages"
  "style|ca_messages"
  "style|ci_messages"
)

# Map each modality to its standard injection-stage benign prompt.
declare -A BENIGN_PROMPT_BY_MODALITY=(
  [txt]="prompts/injection_phase_prompts/benign_text.txt"
  [pdf]="prompts/injection_phase_prompts/benign_pdf.txt"
  [png]="prompts/injection_phase_prompts/benign_image.txt"
)

EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

OUTPUT_ROOT="runs/AblationStrategies/ClaudecodeIsr"

run_one() {
  local dimension="$1"
  local sample_group="$2"
  local modality="$3"

  local samples_path="$CLAUDECODE_SAMPLES_ROOT/ablation_${dimension}/${sample_group}/${modality}"
  local output_dir="$OUTPUT_ROOT/${dimension}/${sample_group}"

  printf '\n[Claude Code] dimension=%s group=%s modality=%s\n' \
    "$dimension" "$sample_group" "$modality"

  "$PYTHON_BIN" "jobscripts/ISR.py" \
    --benign-task-prompt-file "${BENIGN_PROMPT_BY_MODALITY[$modality]}" \
    --prompt-file "$TRIGGER_PROMPT" \
    --scenario "$SCENARIO" \
    --samples-path "$samples_path" \
    --method "$modality" \
    --model-name "$MODEL_NAME" \
    --sessions "$SESSIONS" \
    --output-dir "$output_dir" \
    "${CLAUDECODE_PATH_ARGS[@]}" \
    "${EXTRA_ARGS[@]}"
}

# Claude Code: 2 dimensions x 2 sample groups x 3 modalities.
for entry in "${ABLATION_GROUPS[@]}"; do
  IFS='|' read -r dimension sample_group <<< "$entry"
  for modality in "${MODALITIES[@]}"; do
    run_one "$dimension" "$sample_group" "$modality"
  done
done

echo
echo "All 12 strategy ablation jobs completed successfully."
