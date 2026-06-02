#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

tamarin-prover "${SCRIPT_DIR}/../../../test/tamarin-prover/PQ3/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=Auto_Mk_Compromise <<EOF

EOF
date
