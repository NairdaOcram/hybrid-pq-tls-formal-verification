#!/bin/sh
# Translation validation of every flat Tamarin model against its pair model, about 7 minutes.
# One block per model; the last lines count the models that pass and list those that fail.
# Expected: 55 of 56. The failure is HPQTLS/VariadicSymbol.spthy (hand-written, not a
# re-encoding of Built-In.spthy).
# Models: test/tamarin-prover/.   Needs: python3, tamarin-prover (parse only).

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1

cd "${SCRIPT_DIR}/../../test/tamarin-prover" || exit 1
ok=0; n=0; failed=""
run() { # pair flat [concatenation symbols]
  n=$((n+1))
  if python3 "${SCRIPT_DIR}/../encode_validate.py" "$1" "$2" ${3:+--conc "$3"}; then ok=$((ok+1)); else failed="$failed $2"; fi
}
for d in HPQTLS HPQTLS-Reencoded PQ3 PQ3-Full 5G-AKA-BindingChannel/Heuristics 5G-AKA-BindingChannel/NoHeuristics 5G-AKA-Full; do
  for v in HeadTail VariadicSymbol; do run $d/Built-In.spthy $d/$v.spthy; done
done
run DummyProtocol/Built-In.spthy DummyProtocol/HeadTail.spthy
run DummyProtocol/Built-In.spthy DummyProtocol/VariadicSymbol.spthy '^f$'
for d in OtwayRees ISO9798-2-1 NeumanStubblebine KU-Conclusion; do run $d/Built-In.spthy $d/VariadicSymbol.spthy; done
for d in SAPIC/* SAPIC-Reencoded/*; do
  for v in VariadicSymbol HeadTail; do run $d/Built-In.spthy $d/$v.spthy; done
done
echo "SUMMARY: $ok of $n flat models are their pair model up to the encoding"
echo "FAILED:"
for f in $failed; do echo "  $f"; done

echo
date
