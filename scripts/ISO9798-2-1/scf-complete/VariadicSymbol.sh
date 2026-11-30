#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/tamarin-prover/ISO9798-2-1"
timeout 7200 python3 "${SCRIPT_DIR}/../../../scf/scf_complete.py" "${SCRIPT_DIR}/../../../test/tamarin-prover/ISO9798-2-1/VariadicSymbol.spthy" "${TMPDIR:-/tmp}/ISO9798-2-1-VariadicSymbol-Completed.spthy" && cat "${TMPDIR:-/tmp}/ISO9798-2-1-VariadicSymbol-Completed.spthy"
date
