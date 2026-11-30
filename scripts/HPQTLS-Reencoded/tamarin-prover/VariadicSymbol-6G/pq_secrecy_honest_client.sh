#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded"
timeout 1800 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=pq_secrecy_honest_client +RTS -M6g -N4 -RTS <<EOF

EOF
date
