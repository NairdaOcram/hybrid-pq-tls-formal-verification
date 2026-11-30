#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-Full"
TAMARIN_TRANSPARENT=func2,func3,func4 TAMARIN_TRANSPARENT_PARTS=SDCH timeout 900 "${TAMARIN_ABLATION:?set TAMARIN_ABLATION to the tamarin-prover built from patch/ plus patch/ablation/parts.patch}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-Full/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=weakagreement_seaf_ue_KeyConf_noChanRev_noAsyKeyRev_noSupiRev_noSqnRev +RTS -M6g -N4 -RTS <<EOF

EOF
date
