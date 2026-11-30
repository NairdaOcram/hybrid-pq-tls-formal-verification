#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/tamarin-prover/NeumanStubblebine"
timeout 7200 python3 "${SCRIPT_DIR}/../../../scf/scf_complete.py" "${SCRIPT_DIR}/../../../test/tamarin-prover/NeumanStubblebine/VariadicSymbol.spthy" "${TMPDIR:-/tmp}/NeumanStubblebine-VariadicSymbol-Completed.spthy" && cat "${TMPDIR:-/tmp}/NeumanStubblebine-VariadicSymbol-Completed.spthy"
date
