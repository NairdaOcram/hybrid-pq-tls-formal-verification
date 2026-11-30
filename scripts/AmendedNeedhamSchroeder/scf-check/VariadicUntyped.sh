#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/maude-npa/AmendedNeedhamSchroeder"
timeout 7200 python3 "${SCRIPT_DIR}/../../../scf/npa_scf.py" "${SCRIPT_DIR}/../../../test/maude-npa/AmendedNeedhamSchroeder/VariadicUntyped.maude"
date
