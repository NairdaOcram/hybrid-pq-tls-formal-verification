#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/5G-AKA-BindingChannel/Heuristics/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=executability_keyConf_honest <<EOF

EOF
date
