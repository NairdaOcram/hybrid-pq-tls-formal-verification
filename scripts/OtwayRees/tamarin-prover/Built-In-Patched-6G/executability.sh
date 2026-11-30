#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/OtwayRees"
timeout 900 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/OtwayRees/Built-In.spthy" --derivcheck-timeout=0 --prove=executability +RTS -M6g -N4 -RTS <<EOF

EOF
date
