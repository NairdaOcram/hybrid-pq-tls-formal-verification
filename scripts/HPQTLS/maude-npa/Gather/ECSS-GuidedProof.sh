#!/bin/sh

date

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../src/HPQTLS-Gather.maude"

red initials[1 . 2 . 1 . 9 . 10 . 10 . 11 . 9 . 5 . 11{1} . 8{1} . 2{1} . 2 . 2 . 2 . 1](1, 15) .

EOF
date
