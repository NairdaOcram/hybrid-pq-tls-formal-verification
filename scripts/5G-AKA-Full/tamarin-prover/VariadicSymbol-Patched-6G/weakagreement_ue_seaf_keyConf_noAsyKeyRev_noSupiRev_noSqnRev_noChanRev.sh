#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-Full"
TAMARIN_TRANSPARENT=func2,func3,func4 timeout 3600 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-Full/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=weakagreement_ue_seaf_keyConf_noAsyKeyRev_noSupiRev_noSqnRev_noChanRev +RTS -M6g -N4 -RTS <<EOF

EOF
date
