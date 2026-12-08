#!/bin/bash
# End-to-end: Virtuoso current schematic (or offline AnalogGenie graph) ->
# circuit-type + subcircuit recognition via analog-gpt checkpoints.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-/home/xylv@iaclab.ic/anaconda3/envs/graphgpt/bin/python}"
export PYTHONPATH="${ROOT}:/home/xylv@iaclab.ic/python_code/spec/virtuoso-bridge-lite/src:${PYTHONPATH:-}"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export PYTHONUNBUFFERED=1

OUT_DIR="${OUT_DIR:-./exp/virtuoso_e2e_out/$(date +%Y%m%d_%H%M%S)}"
mkdir -p "$OUT_DIR"

# Live Virtuoso (open a schematic first):
#   bash examples/virtuoso_e2e/run_analog_virtuoso_infer.sh
# Or pin lib/cell:
#   LIB=myLib CELL=ota bash examples/virtuoso_e2e/run_analog_virtuoso_infer.sh
# Offline smoke test:
#   ADJ_CSV=/path/to/Graph100.csv bash examples/virtuoso_e2e/run_analog_virtuoso_infer.sh

EXTRA=()
if [[ -n "${ADJ_CSV:-}" ]]; then
  EXTRA+=(--adj-csv "$ADJ_CSV")
elif [[ -n "${CIR:-}" ]]; then
  EXTRA+=(--cir "$CIR")
  [[ -n "${PORT:-}" ]] && EXTRA+=(--port "$PORT")
elif [[ -n "${LIB:-}" && -n "${CELL:-}" ]]; then
  EXTRA+=(--lib "$LIB" --cell "$CELL")
fi

[[ -n "${ENV_FILE:-}" ]] && EXTRA+=(--env-file "$ENV_FILE")
[[ "${COMPUTE_DS_PATHS:-0}" == "1" ]] && EXTRA+=(--compute-ds-paths)
[[ "${REFINE_NODE:-0}" == "1" ]] && EXTRA+=(--refine-node)
[[ "${SKIP_GRAPH:-0}" == "1" ]] && EXTRA+=(--skip-graph)
[[ "${SKIP_NODE:-0}" == "1" ]] && EXTRA+=(--skip-node)
[[ "${CPU:-0}" == "1" ]] && EXTRA+=(--cpu)

exec "$PYTHON" examples/virtuoso_e2e/analog_virtuoso_infer.py \
  --output-dir "$OUT_DIR" \
  "${EXTRA[@]}" \
  "$@"
