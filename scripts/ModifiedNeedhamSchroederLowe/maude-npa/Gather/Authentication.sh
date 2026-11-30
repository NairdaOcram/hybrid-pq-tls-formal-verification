#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# no attack through depth 15 in 17 min; this run goes on to depth 40 or until the 24 h limit, whichever
# comes first (Maude prints each depth as it finishes, so a timeout keeps every completed depth)
timeout 86400 maude <<EOF

load "${SCRIPT_DIR}/../../../../maude-npa.maude"
load "${SCRIPT_DIR}/../../../../test/maude-npa/ModifiedNeedhamSchroederLowe/Gather.maude"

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

red summary(0,10) .

red summary(0,11) .

red summary(0,12) .

red summary(0,13) .

red summary(0,14) .

red summary(0,15) .

red summary(0,16) .

red summary(0,17) .

red summary(0,18) .

red summary(0,19) .

red summary(0,20) .

red summary(0,21) .

red summary(0,22) .

red summary(0,23) .

red summary(0,24) .

red summary(0,25) .

red summary(0,26) .

red summary(0,27) .

red summary(0,28) .

red summary(0,29) .

red summary(0,30) .

red summary(0,31) .

red summary(0,32) .

red summary(0,33) .

red summary(0,34) .

red summary(0,35) .

red summary(0,36) .

red summary(0,37) .

red summary(0,38) .

red summary(0,39) .

red summary(0,40) .

EOF
date
