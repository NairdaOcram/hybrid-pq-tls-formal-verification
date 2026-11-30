#!/usr/bin/env python3
"""Regression test of the SCF checkers.

Runs the three front ends on the counterexamples of test/tamarin-prover/SCF-Soundness/, on the
confusion benchmark and on the case studies, and compares the verdict with the expected one. The four
"VariadicSymbol" counterexamples are models whose pair version has an attack that the funcN version
provably lacks (Tamarin falsifies the lemma with pairs and verifies it with funcN, see
results/soundness.txt).

The models are read from src/ and test/ of the repository that contains this folder.

Usage: scf_selftest.py            (from anywhere; exit code 0 if every expectation holds)
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)            # the repository root: this folder sits next to src/ and test/
T = 'test/tamarin-prover'
SND = f'{T}/SCF-Soundness'
NPA = 'test/maude-npa'

# (front end, model, extra arguments, expected exit code, expected text in the RESULT line)
CASES = [
    # --- soundness: models where the flat encoding misses an attack must be flagged ---
    ('scf_check.py', f'{SND}/Sibling/VariadicSymbol.spthy', [], 1, '1 uncovered'),
    ('scf_check.py', f'{SND}/KGoal/VariadicSymbol.spthy', [], 1, '1 uncovered'),
    ('scf_check.py', f'{SND}/Verify/VariadicSymbol.spthy', [], 1, '1 uncovered'),
    ('scf_check.py', f'{SND}/LetDec/VariadicSymbol.spthy', [], 1, '1 uncovered'),
    ('scf_check.py', f'{SND}/Sibling/Built-In.spthy', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{SND}/KGoal/Built-In.spthy', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{SND}/Verify/Built-In.spthy', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{SND}/LetDec/Built-In.spthy', [], 0, 'structure-confusion free'),
    # --- the confusion benchmark keeps its root confusions ---
    ('scf_check.py', f'{T}/OtwayRees/VariadicSymbol.spthy', [], 1, '2 uncovered'),
    ('scf_check.py', f'{T}/OtwayRees/VariadicSymbol-Completed.spthy', [], 3, 'SCF up to completion'),
    ('scf_check.py', f'{T}/OtwayRees/Built-In.spthy', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{T}/ISO9798-2-1/VariadicSymbol.spthy', [], 1, '1 uncovered'),
    ('scf_check.py', f'{T}/NeumanStubblebine/VariadicSymbol.spthy', [], 1, '3 uncovered'),
    ('scf_check.py', f'{T}/KU-Conclusion/VariadicSymbol.spthy', [], 0, 'structure-confusion free'),
    ('pv_scf.py', 'test/proverif/OtwayRees/VariadicSymbol.pv', [], 1, '2 uncovered'),
    ('pv_scf.py', 'test/proverif/OtwayRees/Built-In.pv', [], 0, 'structure-confusion free'),
    ('npa_scf.py', f'{NPA}/OtwayRees/VariadicUntyped.maude', [], 1, '3 uncovered'),
    ('npa_scf.py', f'{NPA}/OtwayRees/Gather.maude', [], 0, 'structure-confusion free'),
    # --- the case studies ---
    ('npa_scf.py', 'src/HPQTLS-VariadicUntyped.maude', [], 0, 'structure-confusion free'),
    ('npa_scf.py', f'{NPA}/AmendedNeedhamSchroeder/VariadicUntyped.maude', [], 0, 'structure-confusion free'),
    ('npa_scf.py', f'{NPA}/Diffie-Hellman/VariadicUntyped.maude', [], 0, 'structure-confusion free'),
    ('npa_scf.py', f'{NPA}/DummyProtocol/VariadicUntyped.maude', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{T}/HPQTLS-Reencoded/VariadicSymbol.spthy', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{T}/HPQTLS-Reencoded/VariadicSymbol.spthy', ['--no-shapes'], 1, '1 uncovered'),
    ('scf_check.py', f'{T}/5G-AKA-Full/VariadicSymbol.spthy', [], 0, 'structure-confusion free'),
    ('scf_check.py', f'{T}/5G-AKA-Full/VariadicSymbol.spthy', ['--conc', r'^(func|f|fmt)\d+$'], 2, ''),
    ('scf_check.py', f'{T}/PQ3-Full/VariadicSymbol.spthy', [], 0, 'structure-confusion free'),
    # --- the pool engine certifies the four counterexamples: its verdict is not a certificate ---
    ('scf_check.py', f'{SND}/Sibling/VariadicSymbol.spthy', ['--engine', 'pool'], 0, 'structure-confusion free'),
    ('scf_check.py', f'{SND}/KGoal/VariadicSymbol.spthy', ['--engine', 'pool'], 0, 'structure-confusion free'),
    ('scf_check.py', f'{SND}/Verify/VariadicSymbol.spthy', ['--engine', 'pool'], 0, 'structure-confusion free'),
    ('scf_check.py', f'{SND}/LetDec/VariadicSymbol.spthy', ['--engine', 'pool'], 0, 'structure-confusion free'),
]


def main():
    bad = 0
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    for tool, model, extra, want_rc, want_txt in CASES:
        path = os.path.join(ROOT, model)
        if not os.path.exists(path):
            print(f"MISSING  {model}")
            bad += 1
            continue
        p = subprocess.run([sys.executable, os.path.join(HERE, tool), os.path.basename(path)] + extra,
                           cwd=os.path.dirname(path), capture_output=True, text=True, env=env)
        m = re.search(r'^RESULT: (.*)$', p.stdout, re.M)
        res = m.group(1) if m else (p.stderr.strip().splitlines() or ['(no output)'])[-1]
        ok = p.returncode == want_rc and want_txt in res
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {tool:12s} {model:66s} {' '.join(extra):18s} "
              f"rc={p.returncode}  {res[:70]}")
    print(f"{len(CASES) - bad} of {len(CASES)} expectations hold")
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
