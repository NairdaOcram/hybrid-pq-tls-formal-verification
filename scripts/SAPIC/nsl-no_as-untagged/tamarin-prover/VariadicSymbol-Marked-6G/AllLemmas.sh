#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/nsl-no_as-untagged"
timeout 900 tamarin-prover "${SCRIPT_DIR}/../../../../../test/tamarin-prover/SAPIC/nsl-no_as-untagged/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove +RTS -M6g -N4 -RTS <<EOF

EOF
date
