#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/NeumanStubblebine"
timeout 3600 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/NeumanStubblebine/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=executability --auto-sources +RTS -M20g -N4 -RTS <<EOF

EOF
date
