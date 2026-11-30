#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-Full"
timeout 7200 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-Full/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=injectiveagreement_ue_seaf_kseaf_keyConf_noKeyRev_noChanRev --auto-sources +RTS -M46g -N8 -RTS <<EOF

EOF
date
