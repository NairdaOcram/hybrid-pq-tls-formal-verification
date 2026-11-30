#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/nsl-no_as-untagged"
TAMARIN_TRANSPARENT=func2,func3 timeout 900 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/nsl-no_as-untagged/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove +RTS -M6g -N4 -RTS <<EOF

EOF
date
