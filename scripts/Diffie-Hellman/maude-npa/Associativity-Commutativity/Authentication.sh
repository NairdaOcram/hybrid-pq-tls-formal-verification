#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

ulimit -t 1271

maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../test/maude-npa/Diffie-Hellman/Associativity-Commutativity.maude"

red summary(0,0) .

red summary(0,1) .

red summary(0,2) .

red summary(0,3) .

red summary(0,4) .

red summary(0,5) .

red summary(0,6) .

red summary(0,7) .

EOF
date
