#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded"
timeout 86400 tamarin-prover "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS-Reencoded/VariadicSymbol.spthy" --derivcheck-timeout=0 --prove=ecdh_secrecy_dlp_unsecure +RTS -M46g -N8 -RTS <<EOF

EOF
date
