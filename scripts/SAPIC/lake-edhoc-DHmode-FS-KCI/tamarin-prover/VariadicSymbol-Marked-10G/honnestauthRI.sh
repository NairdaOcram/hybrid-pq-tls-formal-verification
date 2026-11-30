#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc-DHmode-FS-KCI"
timeout 3600 tamarin-prover "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc-DHmode-FS-KCI/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=honnestauthRI +RTS -M10g -N8 -RTS <<EOF

EOF
date
