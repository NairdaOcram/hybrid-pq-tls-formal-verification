#!/bin/sh
# The SCF check (flow engine) on every flat model of src/ and test/, about 3 minutes.
# Writes results/census.tsv (one line per model) and results/scf-check/ (the complete output of
# every run, with the list of confusions); prints one line per model.
# Needs: python3, tamarin-prover (parse only).

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1

python3 "${SCRIPT_DIR}/../scf_census.py" "${SCRIPT_DIR}/../results/census.tsv" "${SCRIPT_DIR}/../results/scf-check"
rc=$?

echo
date
exit $rc
