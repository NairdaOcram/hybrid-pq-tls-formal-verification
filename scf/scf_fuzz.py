#!/usr/bin/env python3
"""Differential test of the SCF checker against Tamarin on random toy protocols.

Each protocol is a short pipeline over secret keys. A value enters from the network, every stage reads a
term sealed by the previous stage (encryption, MAC or signature, possibly through an explicit destructor
or a state fact) against a tuple pattern of arity 1 to 3 and seals a new term, and the last stage raises
an action. The protocol is written twice: with native tuples (the pair model) and with funcN symbols.

For every protocol the script runs Tamarin on both versions and the checker on the funcN version, and
tests the two statements that the paper relies on:

  soundness of the check   if a lemma is falsified with pairs and verified with funcN, the checker must
                           report a structure confusion;
  flat attacks are attacks if a lemma is falsified with funcN it must be falsified with pairs.

Usage: scf_fuzz.py [--n 200] [--seed 1] [--out DIR] [--engine flow|pool] [--keep]
"""
import argparse
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SEALS = ['senc', 'mac', 'sign']


class Gen:
    def __init__(self, rng):
        self.rng = rng

    def protocol(self):
        """A list of stages; returns (rules, lemma kind) as an abstract syntax tree."""
        rng = self.rng
        n = rng.randint(2, 4)
        seals = [rng.choice(SEALS) for _ in range(n)]
        rules = []
        # stage 0: values from the network, sealed
        nin = rng.randint(1, 2)
        ins = [f"y{i}" for i in range(nin)]
        out = self.shape(ins, allow_var=False)
        rules.append({'name': 'S0', 'ins': ins, 'pat': None, 'out': out, 'seal': seals[0], 'via': 'net'})
        prev = out
        for k in range(1, n):
            pat, bound = self.pattern(k)
            out = self.shape(bound, allow_var=True)
            via = rng.choice(['net', 'net', 'dec', 'state']) if seals[k - 1] == 'senc' else rng.choice(['net', 'net', 'verify'] if seals[k - 1] == 'sign' else ['net'])
            rules.append({'name': f"S{k}", 'ins': [], 'pat': pat, 'out': out, 'seal': seals[k], 'via': via})
        pat, bound = self.pattern(n)
        last_via = 'net'
        if seals[n - 1] == 'sign' and rng.random() < 0.5:
            last_via = 'verify'
        kind = rng.choice(['reach', 'reach', 'secret'])
        rules.append({'name': 'Final', 'ins': [], 'pat': pat, 'out': None, 'seal': None, 'via': last_via,
                      'bound': bound, 'kind': kind})
        # sometimes a second producer for some stage, with a fixed honest format
        if rng.random() < 0.5:
            k = rng.randrange(n)
            fr = [f"~f{i}" for i in range(rng.randint(1, 3))]
            rules.append({'name': f"H{k}", 'fresh': fr, 'pat': None,
                          'out': ('tup', [('c', rng.choice('ab'))] + [('v', x) for x in fr]) if rng.random() < 0.7
                          else ('tup', [('v', x) for x in fr]) if len(fr) > 1 else ('v', fr[0]),
                          'seal': seals[k], 'via': 'fresh', 'stage': k})
        return rules, seals

    def elem(self, vars_):
        rng = self.rng
        if vars_ and rng.random() < 0.75:
            return ('v', rng.choice(vars_))
        return ('c', rng.choice('ab'))

    def shape(self, vars_, allow_var):
        """An output term over the given variables: a variable or a tuple of arity 2..3."""
        rng = self.rng
        if allow_var and vars_ and rng.random() < 0.35:
            return ('v', rng.choice(vars_))
        ar = rng.randint(2, 3)
        elems = [self.elem(vars_) for _ in range(ar)]
        if vars_ and not any(e[0] == 'v' for e in elems):
            elems[-1] = ('v', rng.choice(vars_))
        if rng.random() < 0.2 and len(elems) == 3:      # a nested tuple in the middle
            elems[1] = ('tup', [self.elem(vars_), self.elem(vars_)])
        return ('tup', elems)

    def pattern(self, k):
        """An input pattern with fresh variable names: a variable or a tuple of arity 2..3."""
        rng = self.rng
        if rng.random() < 0.3:
            return ('v', f"x{k}"), [f"x{k}"]
        ar = rng.randint(2, 3)
        elems, bound = [], []
        for i in range(ar):
            if rng.random() < 0.3:
                elems.append(('c', rng.choice('ab')))
            else:
                elems.append(('v', f"x{k}_{i}"))
                bound.append(f"x{k}_{i}")
        if not bound:
            elems[-1] = ('v', f"x{k}_t")
            bound.append(f"x{k}_t")
        return ('tup', elems), bound


def show(t, flat):
    if t[0] == 'v':
        return t[1]
    if t[0] == 'c':
        return f"'{t[1]}'"
    items = ', '.join(show(e, flat) for e in t[1])
    return f"func{len(t[1])}({items})" if flat else f"<{items}>"


def sealed(seal, body, k):
    return {'senc': f"senc({body}, k{k})", 'mac': f"mac({body}, k{k})", 'sign': f"sign({body}, k{k})"}[seal]


def render(rules, seals, flat, name):
    n = len(seals)
    keys = ', '.join(f"k{i}" for i in range(n))
    out = [f"theory {name}", "begin", "builtins: symmetric-encryption, signing", "functions: mac/2"]
    if flat:
        for a in (2, 3, 4):
            xs = ','.join(f"x{i}" for i in range(1, a + 1))
            out.append(f"functions: func{a}/{a}, " + ', '.join(f"get{i}func{a}/1" for i in range(1, a + 1)))
            out.append("equations: " + ', '.join(f"get{i}func{a}(func{a}({xs})) = x{i}" for i in range(1, a + 1)))
    out.append("rule Keys: [ " + ', '.join(f"Fr(~k{i})" for i in range(n)) + " ] --> [ !Keys(" +
               ', '.join(f"~k{i}" for i in range(n)) + ") ]")
    for r in rules:
        nm = r['name']
        if r['via'] == 'fresh':
            k = r['stage']
            prem = [f"!Keys({keys})"] + [f"Fr({x})" for x in r['fresh']]
            out.append(f"rule {nm}: [ {', '.join(prem)} ] --> [ Out({sealed(r['seal'], show(r['out'], flat), k)}) ]")
            continue
        k = int(nm[1:]) if nm != 'Final' else n
        prem, acts, extra = [f"!Keys({keys})"], [], []
        if r['pat'] is None:
            prem += [f"In({y})" for y in r['ins']]
        else:
            p = show(r['pat'], flat)
            src = seals[k - 1]
            if r['via'] == 'net':
                prem.append(f"In({sealed(src, p, k - 1)})")
            elif r['via'] == 'dec':
                # an explicit destructor, as SAPIC generates for  let p = sdec(c, k) in ...
                extra.append(f"rule {nm}_open: [ !Keys({keys}), In(c) ] --> [ Let{k}(sdec(c, k{k - 1})) ]")
                prem.append(f"Let{k}({p})")
            elif r['via'] == 'state':
                extra.append(f"rule {nm}_store: [ !Keys({keys}), In(senc(z, k{k - 1})) ] --> [ St{k}(z) ]")
                prem.append(f"St{k}({p})")
            elif r['via'] == 'verify':
                bound = sorted(set(re.findall(r"x\d+(?:_\w+)?", p)))
                prem += ["In(sig)"] + [f"In({b})" for b in bound]
                acts.append(f"Eq(verify(sig, {p}, pk(k{k - 1})), true)")
        if nm == 'Final':
            if r['kind'] == 'secret' and r['via'] != 'verify':
                # the sealed term itself is claimed secret: it must not be derivable
                prem = [f"!Keys({keys})"] + [f"In({b})" for b in r['bound']]
                acts = [f"Secret({sealed(seals[n - 1], show(r['pat'], flat), n - 1)})"]
            else:
                acts.append("Accepted(" + ', '.join(r['bound']) + ")")
            out.extend(extra)
            out.append(f"rule Final: [ {', '.join(prem)} ] --[ {', '.join(acts)} ]-> [ ]")
        else:
            out.extend(extra)
            body = sealed(r['seal'], show(r['out'], flat), k)
            arrow = f"--[ {', '.join(acts)} ]->" if acts else "-->"
            out.append(f"rule {nm}: [ {', '.join(prem)} ] {arrow} [ Out({body}) ]")
    if any('Eq(' in line for line in out):
        out.append('restriction Equality: "All x y #i. Eq(x, y)@i ==> x = y"')
    final = rules[[r['name'] for r in rules].index('Final')]
    if final['kind'] == 'secret' and final['via'] != 'verify':
        out.append('lemma prop: "All x #i. Secret(x)@i ==> not (Ex #j. K(x)@j)"')
    else:
        out.append('lemma prop: "not (Ex ' + ' '.join(final['bound']) + ' #i. Accepted(' + ', '.join(final['bound']) + ')@i)"')
    out.append("end")
    return '\n'.join(out) + '\n'


def tamarin(path, timeout):
    try:
        p = subprocess.run(['nice', '-n', '19', 'tamarin-prover', '--prove', '--auto-sources', '--derivcheck-timeout=0', path,
                            '+RTS', '-M1G', '-N1', '-RTS'],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 'timeout'
    m = re.search(r'^\s+prop \(all-traces\): (verified|falsified)', p.stdout, re.M)
    return m.group(1) if m else 'error'


def check(path, engine):
    p = subprocess.run([sys.executable, os.path.join(HERE, 'scf_check.py'), path, '--engine', engine],
                       capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    m = re.search(r'^RESULT: (.*)$', p.stdout, re.M)
    return p.returncode, (m.group(1) if m else (p.stderr.strip().splitlines() or ['?'])[-1])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--n', type=int, default=200)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--out', help='directory for the generated theories (default: a temporary one)')
    ap.add_argument('--engine', choices=('flow', 'pool'), default='flow')
    ap.add_argument('--timeout', type=int, default=10)
    ap.add_argument('--keep', action='store_true', help='keep every generated theory, not only the interesting ones')
    ap.add_argument('--compare-pool', action='store_true',
                    help='also run the pool engine on the protocols whose funcN version misses an attack')
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = a.out or tempfile.mkdtemp(prefix='scf_fuzz_')
    os.makedirs(out, exist_ok=True)
    stats = {'both falsified': 0, 'both verified': 0, 'pair falsified, flat verified': 0,
             'flat falsified, pair verified': 0, 'undecided': 0}
    flagged = {k: 0 for k in stats}
    unsound, bad_down = [], []
    pool_total = pool_missed = 0
    for i in range(a.n):
        rules, seals = Gen(rng).protocol()
        pp, fp = os.path.join(out, f"p{i:04d}-Pair.spthy"), os.path.join(out, f"p{i:04d}-Variadic.spthy")
        open(pp, 'w').write(render(rules, seals, False, f"P{i}_Pair"))
        open(fp, 'w').write(render(rules, seals, True, f"P{i}_Variadic"))
        vp, vf = tamarin(pp, a.timeout), tamarin(fp, a.timeout)
        rc, res = check(fp, a.engine)
        if a.compare_pool and vp == 'falsified' and vf == 'verified':
            pool_total += 1
            pool_missed += check(fp, 'pool')[0] == 0
        if 'error' in (vp, vf) or 'timeout' in (vp, vf) or rc not in (0, 1):
            key = 'undecided'
        elif vp == vf:
            key = f"both {vp}"
        elif vp == 'falsified':
            key = 'pair falsified, flat verified'
        else:
            key = 'flat falsified, pair verified'
        stats[key] += 1
        flagged[key] += rc == 1
        interesting = key in ('pair falsified, flat verified', 'flat falsified, pair verified', 'undecided')
        if key == 'pair falsified, flat verified' and rc != 1:
            unsound.append(i)
        if key == 'flat falsified, pair verified':
            bad_down.append(i)
        if not (interesting or a.keep):
            os.remove(pp)
            os.remove(fp)
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{a.n} ...", file=sys.stderr, flush=True)
    print(f"protocols: {a.n} (seed {a.seed}, engine {a.engine}); theories of the interesting cases in {out}")
    print(f"{'Tamarin verdicts (pair / funcN)':40s} {'count':>6s} {'checker reports a confusion':>30s}")
    for k, v in stats.items():
        print(f"{k:40s} {v:6d} {flagged[k]:30d}")
    print(f"missed attacks that the checker did not flag (must be 0): {len(unsound)} {unsound[:20]}")
    print(f"funcN attacks without a pair attack (must be 0): {len(bad_down)} {bad_down[:20]}")
    if a.compare_pool:
        print(f"pool engine on the {pool_total} protocols with a missed attack: certified {pool_missed} of them as SCF")
    sys.exit(1 if unsound or bad_down else 0)


if __name__ == '__main__':
    main()
