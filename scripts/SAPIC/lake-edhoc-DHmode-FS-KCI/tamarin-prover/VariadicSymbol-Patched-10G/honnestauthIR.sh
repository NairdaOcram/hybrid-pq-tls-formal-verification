#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc-DHmode-FS-KCI"
TAMARIN_TRANSPARENT=func2,func3,func4,func7 timeout 14400 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc-DHmode-FS-KCI/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=honnestauthIR +RTS -M10g -N8 -RTS <<EOF

EOF
date
