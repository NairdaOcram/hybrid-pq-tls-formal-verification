#!/bin/sh
# Differential test of the checker against Tamarin on random toy protocols, about 25 minutes
# (one thread, 1 GB heap per Tamarin run). N and SEED can be set in the environment.
# Must hold: no protocol with an attack only in the pair model is left unflagged, and no protocol
# has an attack only in the funcN model.
# Needs: python3, tamarin-prover.

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1

TMP="$(mktemp -d)"
echo "scf_fuzz.py --n ${N:-400} --seed ${SEED:-2026} --timeout 8 --compare-pool"
nice python3 "${SCRIPT_DIR}/../scf_fuzz.py" --n "${N:-400}" --seed "${SEED:-2026}" --timeout 8 --compare-pool \
     --out "$TMP" > "$TMP/report.txt"
rc=$?
sed "s|$TMP|a temporary directory (removed; pass --out DIR to scf_fuzz.py to keep them)|" "$TMP/report.txt"
rm -rf "$TMP"
echo "exit code: $rc"

echo
date
exit $rc
