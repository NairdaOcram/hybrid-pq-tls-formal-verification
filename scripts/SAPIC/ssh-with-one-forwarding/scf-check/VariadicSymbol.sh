#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/SAPIC/ssh-with-one-forwarding"
timeout 7200 python3 "${SCRIPT_DIR}/../../../../scf/scf_check.py" "${SCRIPT_DIR}/../../../../test/tamarin-prover/SAPIC/ssh-with-one-forwarding/VariadicSymbol.spthy"
date
