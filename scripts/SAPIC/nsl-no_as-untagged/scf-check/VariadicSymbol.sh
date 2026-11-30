#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/SAPIC/nsl-no_as-untagged"
timeout 7200 python3 "${SCRIPT_DIR}/../../../../scf/scf_check.py" "${SCRIPT_DIR}/../../../../test/tamarin-prover/SAPIC/nsl-no_as-untagged/VariadicSymbol.spthy"
date
