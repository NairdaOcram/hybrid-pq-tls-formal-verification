#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full"
TAMARIN_TRANSPARENT=Just,func10,func2,func3,func4,func9 timeout 259200 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=Expensive_Auto_RkSecretCompromiseKemSS +RTS -M46g -N8 -RTS <<EOF

EOF
date
