#!/bin/sh
# Runs the experiments and stores what each prints:  scripts/NAME.sh > results/NAME.txt
# Usage: scripts/run_all.sh [NAME ...]        (default: all of them, about 30 minutes)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "${SCRIPT_DIR}/../results"
[ $# -eq 0 ] && set -- selftest soundness npa-sorted census encode-validate sapic-rerun fuzz
for name in "$@"; do
  echo "$(date '+%H:%M:%S')  $name"
  "${SCRIPT_DIR}/$name.sh" > "${SCRIPT_DIR}/../results/$name.txt" 2>&1
  echo "          exit code $?  ->  results/$name.txt"
done
