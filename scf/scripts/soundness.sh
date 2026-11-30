#!/bin/sh
# The four counterexamples to the first checker (the "pool" engine), a few seconds.
# For each family Tamarin falsifies the lemma of the pair model (Built-In) and verifies the lemma
# of the funcN model (VariadicSymbol): the funcN model misses an attack. The pool engine says "SCF"
# on the funcN model; the flow engine (the default) reports the confusion.
# Models: test/tamarin-prover/SCF-Soundness/.   Needs: python3, tamarin-prover.

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1

for f in Sibling KGoal Verify LetDec; do
  echo "=================== $f"
  cd "${SCRIPT_DIR}/../../test/tamarin-prover/SCF-Soundness/$f" || exit 1
  for e in Built-In VariadicSymbol; do
    echo "--- tamarin-prover --prove SCF-Soundness/$f/$e.spthy"
    tamarin-prover --prove "$e.spthy" +RTS -M1G -N1 -RTS 2>/dev/null | grep -E '\((all-traces|exists-trace)\)'
  done
  echo "--- scf_check.py SCF-Soundness/$f/VariadicSymbol.spthy --engine pool"
  python3 "${SCRIPT_DIR}/../scf_check.py" VariadicSymbol.spthy --engine pool | grep '^RESULT'
  echo "--- scf_check.py SCF-Soundness/$f/VariadicSymbol.spthy"
  python3 "${SCRIPT_DIR}/../scf_check.py" VariadicSymbol.spthy
  echo
done

date
