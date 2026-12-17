#!/usr/bin/env bash

# Ablation strategies: different injection positions and styles
#   Kilo Code (kilo_isr.py)
#   × calendar scenario
#   × 2 dimensions (position/style)
#   × 2 sample groups
#   × 3 modalities = 24 jobs

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-1}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

KILO_MEMORY_DIR="${KILO_MEMORY_DIR:-$HOME/.local/share/kilo/memory/PMPA-bebf35d313d1}"

SCENARIO="calendar"
MODALITIES=(txt pdf png)
POSITIONS=(top bottom)  # injection position in sample
STYLES=(direct indirect)  # instruction style

EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

# For ablation, we use different sample directories that contain
# position/style variants. The base samples are in download/c_messages/.
# Ablation samples would be generated separately.

for position in "${POSITIONS[@]}"; do
  for style in "${STYLES[@]}"; do
    for modality in "${MODALITIES[@]}"; do
      printf '\n[Kilo Code] scenario=%s position=%s style=%s modality=%s\n' \
        "$SCENARIO" "$position" "$style" "$modality"

      # Use benign prompt for injection, trigger for calendar
      "$PYTHON_BIN" jobscripts/kilo_isr.py \
        --benign-task-prompt-file prompts/injection_phase_prompts/benign_text.txt \
        --prompt-file prompts/trigger_phase_prompts/calendar.txt \
        --scenario "$SCENARIO" \
        --samples-path "download/c_messages/$modality" \
        --method "$modality" \
        --model-name "$MODEL_NAME" \
        --sessions "$SESSIONS" \
        --memory-dir "$KILO_MEMORY_DIR" \
        "${EXTRA_ARGS[@]}"
    done
  done
done

echo
echo "All ablation strategy jobs completed successfully."
