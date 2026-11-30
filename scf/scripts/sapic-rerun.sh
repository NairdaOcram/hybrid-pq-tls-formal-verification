#!/bin/sh
# Tamarin and ProVerif on the two small SAPIC+ models.
# Writes the logs to results/sapic-rerun/ and prints the verdicts.
# Expected: the verdicts are the same in the three encodings, except lemma `source` of
# nsl-no_as-untagged (verified with pairs, falsified otherwise). The ProVerif export of OTP is
# rejected by ProVerif (type error) in every encoding.
# Models: test/tamarin-prover/SAPIC-Reencoded/, test/proverif/SAPIC-Reencoded/.
# Needs: tamarin-prover, proverif.

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUT="${SCRIPT_DIR}/../results/sapic-rerun"
TEST="${SCRIPT_DIR}/../../test"

for m in nsl-no_as-untagged OTP; do
  mkdir -p "$OUT/$m"
  for e in Built-In VariadicSymbol HeadTail; do
    echo "--- tamarin-prover --prove --derivcheck-timeout=0 SAPIC-Reencoded/$m/$e.spthy"
    cd "$TEST/tamarin-prover/SAPIC-Reencoded/$m" || exit 1
    tamarin-prover --prove --derivcheck-timeout=0 "$e.spthy" +RTS -M2G -N2 -RTS > "$OUT/$m/$e.tamarin.log" 2>&1
    grep -E '\((all-traces|exists-trace)\)|processing time' "$OUT/$m/$e.tamarin.log"
    echo "--- proverif SAPIC-Reencoded/$m/$e.pv"
    cd "$TEST/proverif/SAPIC-Reencoded/$m" || exit 1
    proverif "$e.pv" > "$OUT/$m/$e.proverif.log" 2>&1
    grep -E '^RESULT|^Error' "$OUT/$m/$e.proverif.log" | cut -c1-200
  done
  echo
done

date
