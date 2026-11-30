#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS"
TAMARIN_TRANSPARENT_PARTS=N timeout 1800 "${TAMARIN_ABLATION:?set TAMARIN_ABLATION to the tamarin-prover built from patch/ plus patch/ablation/parts.patch}" "${SCRIPT_DIR}/../../../../test/tamarin-prover/HPQTLS/Built-In.spthy" --derivcheck-timeout=0 --prove=ecdh_secrecy_dlp_unsecure +RTS -M6g -N4 -RTS <<EOF

EOF
date
