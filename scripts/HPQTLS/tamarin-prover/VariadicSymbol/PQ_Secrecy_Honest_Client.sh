#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=pq_secrecy_honest_client <<EOF

EOF
date
