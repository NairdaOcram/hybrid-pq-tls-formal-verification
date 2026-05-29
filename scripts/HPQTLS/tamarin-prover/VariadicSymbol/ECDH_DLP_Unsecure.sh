#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=ecdh_secrecy_dlp_unsecure <<EOF

EOF
date
