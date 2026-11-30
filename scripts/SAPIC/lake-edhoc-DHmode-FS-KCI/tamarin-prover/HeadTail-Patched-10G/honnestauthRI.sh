#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc-DHmode-FS-KCI"
TAMARIN_TRANSPARENT=opair timeout 14400 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc-DHmode-FS-KCI/HeadTail-Marked.spthy" --derivcheck-timeout=0 --prove=honnestauthRI +RTS -M10g -N8 -RTS <<EOF

EOF
date
