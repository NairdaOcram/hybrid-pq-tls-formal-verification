#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/tamarin-prover/OtwayRees"
timeout 7200 python3 "${SCRIPT_DIR}/../../../scf/scf_complete.py" "${SCRIPT_DIR}/../../../test/tamarin-prover/OtwayRees/VariadicSymbol.spthy" "${TMPDIR:-/tmp}/OtwayRees-VariadicSymbol-Completed.spthy" && cat "${TMPDIR:-/tmp}/OtwayRees-VariadicSymbol-Completed.spthy"
date
