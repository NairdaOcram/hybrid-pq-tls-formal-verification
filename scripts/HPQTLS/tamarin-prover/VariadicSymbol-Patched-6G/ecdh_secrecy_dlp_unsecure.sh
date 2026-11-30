#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS"
TAMARIN_TRANSPARENT=clientfinished,clienthello,clientkeyexchange,servercertificate,serverfinished,serverhello,serverkeyexchange timeout 1800 "${TAMARIN_PATCHED:?set TAMARIN_PATCHED to the tamarin-prover built from patch/}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS/VariadicSymbol-Marked.spthy" --derivcheck-timeout=0 --prove=ecdh_secrecy_dlp_unsecure +RTS -M6g -N4 -RTS <<EOF

EOF
date
