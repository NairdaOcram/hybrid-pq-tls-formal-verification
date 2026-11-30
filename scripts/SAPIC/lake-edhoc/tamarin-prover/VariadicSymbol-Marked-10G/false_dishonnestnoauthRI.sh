#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc"
timeout 3600 tamarin-prover "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/lake-edhoc/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=false_dishonnestnoauthRI +RTS -M10g -N8 -RTS <<EOF

EOF
date
