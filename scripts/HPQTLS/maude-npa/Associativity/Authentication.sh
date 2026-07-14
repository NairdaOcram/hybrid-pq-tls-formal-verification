#!/bin/sh

ulimit -s 262144 2>/dev/null || ulimit -s unlimited 2>/dev/null || ulimit -s 131072
ulimit -t 1005444

date

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../src/HPQTLS-Associativity.maude"

red summary(0,0) .

red summary(0,1) .

red summary(0,2) .

red summary(0,3) .

red summary(0,4) .

red summary(0,5) .

red summary(0,6) .

red summary(0,7) .

red summary(0,8) .

red summary(0,9) .

EOF
date
