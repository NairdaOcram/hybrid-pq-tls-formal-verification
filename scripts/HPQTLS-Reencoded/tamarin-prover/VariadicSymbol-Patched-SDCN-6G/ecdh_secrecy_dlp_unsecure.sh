#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded"
TAMARIN_TRANSPARENT=func10,func2,func3,func4,func5,func9 TAMARIN_TRANSPARENT_PARTS=SDCN timeout 1800 "${TAMARIN_ABLATION:?set TAMARIN_ABLATION to the tamarin-prover built from patch/ plus patch/ablation/parts.patch}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=ecdh_secrecy_dlp_unsecure +RTS -M6g -N4 -RTS <<EOF

EOF
date
