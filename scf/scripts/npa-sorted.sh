#!/bin/sh
# The two mechanical checks behind the theorem on fully sorted protocols (Maude-NPA), seconds:
# 1. sortedness of the Gather specification (can a variable of a protocol strand be a concatenation?);
# 2. the typed-format specification is the Gather specification under the format map.
# Expected: HPQTLS, Diffie-Hellman and DummyProtocol are deeply sorted; AmendedNeedhamSchroeder is
# not fully sorted; the four typed specifications equal their Gather specification under the map.
# Models: src/HPQTLS-*.maude, test/maude-npa/; format maps: format-maps/ of this folder.
# Needs: python3.

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1

SCF="$(basename "$(cd "${SCRIPT_DIR}/.." && pwd)")"      # the name of this folder, "scf"
cd "${SCRIPT_DIR}/../.." || exit 1                        # the repository root
check() { # name gather typed
  echo "=================== $1"
  echo "--- npa_sorted.py $2"
  python3 "$SCF/npa_sorted.py" "$2"
  echo "--- npa_sorted.py $3 --maps-to $2 --rules $SCF/format-maps/$1.map"
  python3 "$SCF/npa_sorted.py" "$3" --maps-to "$2" --rules "$SCF/format-maps/$1.map"
  echo
}
check HPQTLS src/HPQTLS-Gather.maude src/HPQTLS-VariadicSymbol.maude
for p in Diffie-Hellman DummyProtocol AmendedNeedhamSchroeder; do
  check $p test/maude-npa/$p/Gather.maude test/maude-npa/$p/VariadicSymbol.maude
done

date
