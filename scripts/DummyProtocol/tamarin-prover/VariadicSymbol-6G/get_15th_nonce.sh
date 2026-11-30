#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/DummyProtocol"
timeout 900 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/DummyProtocol/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=get_15th_nonce +RTS -M6g -N4 -RTS <<EOF

EOF
date
