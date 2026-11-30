#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/tamarin-prover/PQ3"
timeout 1800 tamarin-prover "${SCRIPT_DIR}/../../../test/tamarin-prover/PQ3/VariadicSymbol.spthy" --derivcheck-timeout=0 --precompute-only +RTS -M8g -N4 -RTS <<EOF

EOF
date
