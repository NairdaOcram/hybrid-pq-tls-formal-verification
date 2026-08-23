#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../test/maude-npa/Diffie-Hellman/HeadTail.maude"

red summary(2,0) .

red summary(2,1) .

red summary(2,2) .

red summary(2,3) .

red summary(2,4) .

red summary(2,5) .

red summary(2,6) .

red summary(2,7) .

red summary(2,8) .

red summary(2,9) .

red summary(2,10) .

red summary(2,11) .

red summary(2,12) .

red summary(2,13) .

red summary(2,14) .

red summary(2,15) .

red summary(2,16) .

red summary(2,17) .

red summary(2,18) .

red summary(2,19) .

red summary(2,20) .

red summary(2,21) .

red summary(2,22) .

red summary(2,23) .

red summary(2,24) .

red summary(2,25) .

red summary(2,26) .

red summary(2,27) .

red summary(2,28) .

EOF
date
