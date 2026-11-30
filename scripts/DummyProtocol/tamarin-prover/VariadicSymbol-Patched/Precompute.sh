#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/DummyProtocol"
TAMARIN_TRANSPARENT=f timeout 1800 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/DummyProtocol/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --precompute-only +RTS -M8g -N4 -RTS <<EOF

EOF
date
