#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/ISO9798-2-1"
timeout 900 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/ISO9798-2-1/VariadicSymbol-Completed.spthy" --derivcheck-timeout=0 --prove=text_integrity +RTS -M6g -N4 -RTS <<EOF

EOF
date
