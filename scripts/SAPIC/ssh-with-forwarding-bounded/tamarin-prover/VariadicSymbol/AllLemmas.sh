#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/ssh-with-forwarding-bounded"
timeout 86400 tamarin-prover "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/ssh-with-forwarding-bounded/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove +RTS -M46g -N8 -RTS <<EOF

EOF
date
