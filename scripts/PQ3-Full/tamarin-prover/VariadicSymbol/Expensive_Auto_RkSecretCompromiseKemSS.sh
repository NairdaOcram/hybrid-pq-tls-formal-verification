#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full"
timeout 259200 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/PQ3-Full/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=Expensive_Auto_RkSecretCompromiseKemSS +RTS -M46g -N8 -RTS <<EOF

EOF
date
