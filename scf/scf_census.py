#!/usr/bin/env python3
"""Run the SCF check (flow engine) on every flat model of the repository and write one line per model.

The models are read from src/ and test/ of the repository that contains this folder.

Usage: scf_census.py OUT.tsv [OUTDIR]      (about 3 minutes; Tamarin is only used to parse)
Columns of OUT.tsv: tool, model, arguments, exit code (0 SCF, 1 confusions, 2 not certified,
3 SCF only up to completion), seconds, statistics, RESULT line.
With OUTDIR, the complete output of every run (the list of confusions) is written to
OUTDIR/<model>.txt, e.g. OUTDIR/test/tamarin-prover/SAPIC/kemtls/VariadicSymbol.spthy.txt.
"""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)            # the repository root: this folder sits next to src/ and test/
T = 'test/tamarin-prover'
SAPIC = ['kemtls', 'kemtls-clientauth', 'kemtls-noaead', 'lake-edhoc', 'lake-edhoc-DHmode-FS-KCI',
         'ssh-without-forwarding', 'ssh-with-one-forwarding', 'ssh-with-forwarding-bounded', 'privacypass',
         'toy-example', 'ex1', 'AKE', 'nsl-no_as-untagged', 'OTP', '5G_AKA']
REENCODED = {'nsl-no_as-untagged', 'OTP', '5G_AKA'}


def sapic(m, tool_dir, ext):
    return f"test/{tool_dir}/{'SAPIC-Reencoded' if m in REENCODED else 'SAPIC'}/{m}/VariadicSymbol.{ext}"


CASES = (
    [('scf_check.py', f'{T}/HPQTLS-Reencoded/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/HPQTLS/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/5G-AKA-Full/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/5G-AKA-Full/VariadicSymbol.spthy', ['--theory', 'conservative']),
     ('scf_check.py', f'{T}/PQ3-Full/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/PQ3-Full/VariadicSymbol.spthy', ['--theory', 'conservative']),
     ('scf_check.py', f'{T}/DummyProtocol/VariadicSymbol.spthy', ['--conc', '^f$']),
     ('scf_check.py', f'{T}/OtwayRees/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/OtwayRees/VariadicSymbol-Completed.spthy', []),
     ('scf_check.py', f'{T}/ISO9798-2-1/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/ISO9798-2-1/VariadicSymbol-Completed.spthy', []),
     ('scf_check.py', f'{T}/NeumanStubblebine/VariadicSymbol.spthy', []),
     ('scf_check.py', f'{T}/NeumanStubblebine/VariadicSymbol-Completed.spthy', [])]
    + [('scf_check.py', sapic(m, 'tamarin-prover', 'spthy'), []) for m in SAPIC]
    + [('npa_scf.py', 'src/HPQTLS-VariadicUntyped.maude', [])]
    + [('npa_scf.py', f'test/maude-npa/{p}/VariadicUntyped.maude', [])
       for p in ('AmendedNeedhamSchroeder', 'Diffie-Hellman', 'DummyProtocol')]
    + [('npa_scf.py', 'test/maude-npa/OtwayRees/VariadicUntyped.maude', []),
       ('pv_scf.py', 'test/proverif/OtwayRees/VariadicSymbol.pv', [])]
    + [('pv_scf.py', sapic(m, 'proverif', 'pv'), []) for m in SAPIC]
)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    tsv = os.path.abspath(sys.argv[1])
    outdir = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else None
    out = open(tsv, 'w', encoding='utf-8')
    out.write("tool\tmodel\targs\trc\tseconds\tstatistics\tresult\n")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    for tool, model, extra in CASES:
        path = os.path.join(ROOT, model)
        if not os.path.exists(path):
            out.write(f"{tool}\t{model}\t{' '.join(extra)}\t-\t-\t-\tmissing\n")
            print(f"-\t        \t{model}\tmissing", flush=True)
            continue
        t = time.time()
        try:
            p = subprocess.run([sys.executable, os.path.join(HERE, tool), os.path.basename(path)] + extra,
                               cwd=os.path.dirname(path), capture_output=True, text=True, env=env, timeout=1800)
            rc, txt = p.returncode, p.stdout + p.stderr
        except subprocess.TimeoutExpired:
            rc, txt = 'timeout', ''
        dt = time.time() - t
        if outdir:
            tag = re.sub(r'[^A-Za-z0-9]+', '-', ' '.join(extra)).strip('-')
            f = os.path.join(outdir, model + ('.' + tag if tag else '') + '.txt')
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, 'w', encoding='utf-8') as fh:
                fh.write(f"$ {tool} {os.path.basename(path)} {' '.join(extra)}".rstrip()
                         + f"      (in {os.path.dirname(model)}; exit code {rc})\n\n{txt}")
        m = re.search(r'^RESULT: (.*)$', txt, re.M)
        res = m.group(1) if m else ([x for x in txt.strip().splitlines() if 'rror' in x] or ['(no result)'])[-1]
        st = re.search(r'^(?:rules parsed|strands|process paths): .*$', txt, re.M)
        out.write(f"{tool}\t{model}\t{' '.join(extra)}\t{rc}\t{dt:.1f}\t{st.group(0) if st else ''}\t{res}\n")
        out.flush()
        print(f"{rc}\t{dt:6.1f}s\t{model} {' '.join(extra)}\t{res[:80]}", flush=True)


if __name__ == '__main__':
    main()
