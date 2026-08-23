#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

ulimit -t 1271

maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../test/maude-npa/Diffie-Hellman/Associativity-Commutativity.maude"

red summary(1,0) .

red summary(1,1) .

red summary(1,2) .

red summary(1,3) .

red summary(1,4) .

red summary(1,5) .

red summary(1,6) .

EOF
date
