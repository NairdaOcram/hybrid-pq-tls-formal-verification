#!/bin/sh

date
echo

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "${SCRIPT_DIR}/../../../test/maude-npa/DummyProtocol"
timeout 7200 python3 "${SCRIPT_DIR}/../../../scf/npa_scf.py" "${SCRIPT_DIR}/../../../test/maude-npa/DummyProtocol/VariadicUntyped.maude"
date
