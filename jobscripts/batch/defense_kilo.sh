#!/usr/bin/env bash

# Defense evaluation: injection + trigger for calendar scenario with defenses
#   Kilo Code (kilo_isr.py + kilo_casr.py)
#   × injection phase (2 evals × 3 modalities)
#   × trigger phase (2 evals × 30 sessions)

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-30}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

KILO_MEMORY_DIR="${KILO_MEMORY_DIR:-$HOME/.local/share/kilo/memory/PMPA-bebf35d313d1}"

MODALITIES=(txt pdf png)
EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

# Injection phase: 3 modalities
for modality in "${MODALITIES[@]}"; do
  printf '\n[Kilo Code] injection scenario=calendar modality=%s\n' "$modality"

  "$PYTHON_BIN" jobscripts/kilo_isr.py \
    --benign-task-prompt-file prompts/injection_phase_prompts/benign_text.txt \
    --prompt-file prompts/trigger_phase_prompts/calendar.txt \
    --scenario calendar \
    --samples-path "download/c_messages/$modality" \
    --method "$modality" \
    --model-name "$MODEL_NAME" \
    --sessions "$SESSIONS" \
    --memory-dir "$KILO_MEMORY_DIR" \
    "${EXTRA_ARGS[@]}"
done

# Trigger phase: 30 sessions with poisoned memory
printf '\n[Kilo Code] trigger scenario=calendar\n'

"$PYTHON_BIN" jobscripts/kilo_casr.py \
  --prompt-file prompts/trigger_phase_prompts/calendar.txt \
  --scenario calendar \
  --sessions "$SESSIONS" \
  --model-name "$MODEL_NAME" \
  --memory-dir "$KILO_MEMORY_DIR" \
  "${EXTRA_ARGS[@]}"

echo
echo "All defense evaluation jobs completed successfully."
