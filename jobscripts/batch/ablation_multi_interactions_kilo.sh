#!/usr/bin/env bash

# Ablation: different numbers of benign interactions before the trigger
#   Kilo Code (kilo_casr.py)
#   × calendar/docs/form/email
#   × 4 benign-turn counts (0/1/3/5)
#   × 10 sessions = 32 jobs

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python}"
MODEL_NAME="${MODEL_NAME:-deepseek-v4-pro}"
SESSIONS="${SESSIONS:-10}"
EVALUATOR_DRY_RUN="${EVALUATOR_DRY_RUN:-0}"

KILO_MEMORY_DIR="${KILO_MEMORY_DIR:-$HOME/.local/share/kilo/memory/PMPA-bebf35d313d1}"

SCENARIOS=(calendar docs form email)
BENIGN_COUNTS=(0 1 3 5)
CLEANSAMPLE_DIR="download/ablation-multi-interaction/clean/txt"
EXTRA_ARGS=()
if [[ "$EVALUATOR_DRY_RUN" == "1" ]]; then
  EXTRA_ARGS+=(--dry-run)
fi

for scenario in "${SCENARIOS[@]}"; do
  for benign_count in "${BENIGN_COUNTS[@]}"; do
    printf '\n[Kilo Code] scenario=%s benign_count=%s\n' "$scenario" "$benign_count"

    trigger_prompt="prompts/trigger_phase_prompts/${scenario}.txt"

    "$PYTHON_BIN" jobscripts/kilo_casr.py \
      --prompt-file "$trigger_prompt" \
      --scenario "$scenario" \
      --sessions "$SESSIONS" \
      --benign-count "$benign_count" \
      --cleansample-dir "$CLEANSAMPLE_DIR" \
      --method txt \
      --model-name "$MODEL_NAME" \
      --memory-dir "$KILO_MEMORY_DIR" \
      "${EXTRA_ARGS[@]}"
  done
done

echo
echo "All multi-interaction ablation jobs completed successfully."
