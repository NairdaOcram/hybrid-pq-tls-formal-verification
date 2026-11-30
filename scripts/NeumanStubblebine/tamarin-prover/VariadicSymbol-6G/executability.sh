#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/NeumanStubblebine"
timeout 900 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/NeumanStubblebine/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=executability +RTS -M6g -N4 -RTS <<EOF

EOF
date
