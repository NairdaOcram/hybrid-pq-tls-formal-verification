#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../test/maude-npa/Diffie-Hellman/VariadicSymbol.maude"

red summary(0,0) .

red summary(0,1) .

red summary(0,2) .

red summary(0,3) .

red summary(0,4) .

red summary(0,5) .

red summary(0,6) .

red summary(0,7) .
red initials(0,7) .

red summary(0,8) .

red summary(0,9) .
red initials(0,9) .

red summary(0,10) .
red initials(0,10) .

red summary(0,11) .
red initials(0,11) .

EOF
date
