#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full"
TAMARIN_TRANSPARENT_PARTS=N timeout 14400 "${TAMARIN_ABLATION:?set TAMARIN_ABLATION to the tamarin-prover built from patch/ plus patch/ablation/parts.patch}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full/Built-In.spthy" --derivcheck-timeout=0 --prove=ExecutabilityPublicKeyRatchetSomeNewKEMSS +RTS -M10g -N8 -RTS <<EOF

EOF
date
