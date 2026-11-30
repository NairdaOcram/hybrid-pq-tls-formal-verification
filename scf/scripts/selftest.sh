#!/bin/sh
# Regression test of the three front ends: 31 expectations, about 1 minute.
# Needs: python3, tamarin-prover (parse only).

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1

python3 "${SCRIPT_DIR}/../scf_selftest.py"
rc=$?

echo
date
exit $rc
