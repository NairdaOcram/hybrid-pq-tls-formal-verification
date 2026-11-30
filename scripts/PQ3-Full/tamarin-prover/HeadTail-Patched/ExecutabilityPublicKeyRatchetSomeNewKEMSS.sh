#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full"
TAMARIN_TRANSPARENT=Just,opair timeout 86400 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full/HeadTail-Marked.spthy" --derivcheck-timeout=0 --prove=ExecutabilityPublicKeyRatchetSomeNewKEMSS +RTS -M46g -N8 -RTS <<EOF

EOF
date
