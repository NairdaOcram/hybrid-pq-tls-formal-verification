#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/tamarin-prover/NeumanStubblebine"
timeout 7200 python3 "${SCRIPT_DIR}/../../../scf/scf_complete.py" "${SCRIPT_DIR}/../../../test/tamarin-prover/NeumanStubblebine/Formats.spthy" "${TMPDIR:-/tmp}/NeumanStubblebine-Formats-Completed.spthy" --conc '^(func[0-9]+|enc2|tkt)$' && cat "${TMPDIR:-/tmp}/NeumanStubblebine-Formats-Completed.spthy"
date
