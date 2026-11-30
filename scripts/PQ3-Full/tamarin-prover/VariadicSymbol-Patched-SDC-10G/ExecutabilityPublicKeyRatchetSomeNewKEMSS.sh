#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full"
TAMARIN_TRANSPARENT=Just,func10,func2,func3,func4,func9 TAMARIN_TRANSPARENT_PARTS=SDC timeout 14400 "${TAMARIN_ABLATION:?set TAMARIN_ABLATION to the tamarin-prover built from patch/ plus patch/ablation/parts.patch}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=ExecutabilityPublicKeyRatchetSomeNewKEMSS +RTS -M10g -N8 -RTS <<EOF

EOF
date
