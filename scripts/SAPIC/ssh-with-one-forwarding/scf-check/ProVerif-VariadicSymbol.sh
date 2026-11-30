#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/proverif/SAPIC/ssh-with-one-forwarding"
timeout 7200 python3 "${SCRIPT_DIR}/../../../../scf/pv_scf.py" "${SCRIPT_DIR}/../../../../test/proverif/SAPIC/ssh-with-one-forwarding/VariadicSymbol.pv"
date
