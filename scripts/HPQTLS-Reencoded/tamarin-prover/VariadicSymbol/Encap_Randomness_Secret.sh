#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded"
timeout 86400 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=encap_randomness_secret +RTS -M46g -N8 -RTS <<EOF

EOF
date
