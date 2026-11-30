#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/DummyProtocol"
timeout 1800 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/DummyProtocol/VariadicSymbol.spthy" --derivcheck-timeout=0 --precompute-only +RTS -M8g -N4 -RTS <<EOF

EOF
date
