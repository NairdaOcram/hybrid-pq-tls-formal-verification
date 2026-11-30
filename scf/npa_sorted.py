#!/usr/bin/env python3
"""Two mechanical checks behind the soundness argument for the Maude-NPA models.

1. Sortedness.  npa_sorted.py SPEC.maude
   Lists the variables of the protocol strands (STRANDS-PROTOCOL) with their sorts and says whether
   one of them can be instantiated by a concatenation, i.e. whether the result sort of `_;_` (or of
   an fN symbol) is below the sort of the variable. If none can, the specification is fully sorted:
   the pair model, the per-arity model and the typed-format model have the same attacks, by a direct
   simulation (no constraint solving, no SCF check). "Deeply sorted" is stronger: no term of the sort
   of a variable contains a concatenation at all. The Dolev-Yao strands are not inspected: the
   intruder is expected to have Msg variables.

2. Format map.  npa_sorted.py TYPED.maude --maps-to GATHER.maude --rules MAP.txt
   Rewrites the protocol strands and the attack states of the typed-format specification with the
   rules of MAP.txt (one per line,  lhs -> rhs , variables are capitalised identifiers) and compares
   the result with those of the Gather specification, up to the names of the variables. This is the
   translation validation for the hand-written typed models: it shows that the two specifications
   differ in nothing but the encoding that the map describes.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scf_check as S   # noqa: E402
import npa_scf as N     # noqa: E402

NOCONC = re.compile(r'^\b$')


def load(path):
    src = N.strip_comments(open(path, encoding='utf-8').read())
    sig = N.parse_sig(src)
    vars_ = {}
    for m in re.finditer(r'\bvars?\s+([^:]*?)\s*:\s*(\S+)\s*\.', src):
        for v in m.group(1).split():
            vars_[v] = m.group(2)
    return src, sig, vars_


def variables(t, acc):
    if isinstance(t, S.Var):
        acc[t.name] = 'Fresh' if t.sort == 'fresh' else t.sort
    elif isinstance(t, S.App):
        for a in t.args:
            variables(a, acc)
    return acc


def conc_sorts(sig, conc_re):
    out = set()
    for name, decls in sig.ops.items():
        if name == '_;_' or conc_re.match(name):
            out |= {res for _, res in decls}
    return out or {'Msg'}


def tuple_capable(sig, tuple_sorts, conc_re):
    """Sorts that have a term containing a concatenation: the sorts above the sort of a concatenation,
    and (least fixpoint) the sorts above the result sort of an operator with such an argument."""
    cap = {s for s in sig.sorts if any(sig.leq(ts, s) for ts in tuple_sorts)}
    changed = True
    while changed:
        changed = False
        for name, decls in sig.ops.items():
            for args, res in decls:
                if any(a in cap for a in args):
                    for s in sig.sorts:
                        if sig.leq(res, s) and s not in cap:
                            cap.add(s)
                            changed = True
    return cap


def sortedness(path, conc_re):
    src, sig, vars_ = load(path)
    strands = N.parse_strands(src, vars_, conc_re)
    tuple_sorts = conc_sorts(sig, conc_re)
    deep_cap = tuple_capable(sig, tuple_sorts, conc_re)
    deep_bad = []
    bad, n = [], 0
    print(f"spec: {path}")
    print(f"concatenation has sort {', '.join(sorted(tuple_sorts))}")
    for name, fresh, rule in strands:
        vs = {}
        for f in rule.prem + rule.concl:
            variables(f.args[0], vs)
        shown = []
        for v, s in sorted(vs.items()):
            if s == 'Fresh':
                continue
            n += 1
            can = any(sig.leq(ts, s) for ts in tuple_sorts)
            shown.append(f"{v}:{s}" + (' (*)' if can else ' (+)' if s in deep_cap else ''))
            if can:
                bad.append((name, v, s))
            elif s in deep_cap:
                deep_bad.append((name, v, s))
        print(f"  {name}: {', '.join(shown) or 'no variable'}")
    if bad:
        print(f"RESULT: not fully sorted -- {len(bad)} of {n} variable(s) of the protocol strands can be a "
              f"concatenation (*): " + ', '.join(f"{v}:{s} in {r}" for r, v, s in bad))
        return 1
    if deep_bad:
        print(f"RESULT: fully sorted -- none of the {n} variable(s) of the protocol strands can be instantiated "
              f"by a concatenation; {len(deep_bad)} can hold a term that contains one (+): "
              + ', '.join(f"{v}:{s} in {r}" for r, v, s in deep_bad))
        return 0
    print(f"RESULT: deeply sorted -- no instance of the {n} variable(s) of the protocol strands contains a "
          f"concatenation, so every concatenation in an honest message is written in a strand")
    return 0


# --------------------------------------------------------------------------- format map

def is_pattern_var(t):
    return isinstance(t, S.App) and not t.args and t.f[:1].isupper()


def match(pat, t, sub):
    if is_pattern_var(pat):
        if pat.f in sub:
            return sub[pat.f] == t
        sub[pat.f] = t
        return True
    if isinstance(pat, S.App) and isinstance(t, S.App) and pat.f == t.f and len(pat.args) == len(t.args):
        return all(match(x, y, sub) for x, y in zip(pat.args, t.args))
    return pat == t


def inst(t, sub):
    if is_pattern_var(t):
        return sub[t.f]
    if isinstance(t, S.App):
        return S.App(t.f, tuple(inst(a, sub) for a in t.args))
    return t


def rewrite(t, rules):
    """Bottom-up, one pass per node; a rule whose pattern needs a subterm unrewritten is tried first."""
    if not isinstance(t, S.App):
        return t
    for lhs, rhs in rules:                       # outermost first: rules with nested patterns
        sub = {}
        if isinstance(lhs, S.App) and any(isinstance(a, S.App) and a.args for a in lhs.args) and match(lhs, t, sub):
            return rewrite_args(inst(rhs, sub), rules)
    t = S.App(t.f, tuple(rewrite(a, rules) for a in t.args))
    for lhs, rhs in rules:
        sub = {}
        if match(lhs, t, sub):
            return inst(rhs, sub)
    return t


def rewrite_args(t, rules):
    if not isinstance(t, S.App):
        return t
    return S.App(t.f, tuple(rewrite(a, rules) for a in t.args))


def dh_normal(t):
    """exp(exp(b, y), z) = exp(b, y * z) with * associative and commutative (the Diffie-Hellman
    theory of the specifications): nested exponents are merged and the factors are sorted."""
    if not isinstance(t, S.App):
        return t
    t = S.App(t.f, tuple(dh_normal(a) for a in t.args))
    if t.f == 'exp' and len(t.args) == 2:
        base, factors = t.args[0], [t.args[1]]
        while isinstance(base, S.App) and base.f == 'exp' and len(base.args) == 2:
            factors.append(base.args[1])
            base = base.args[0]
        flat = []
        for f in factors:
            stack = [f]
            while stack:
                x = stack.pop()
                if isinstance(x, S.App) and x.f == 'mult':
                    stack.extend(x.args)
                else:
                    flat.append(x)
        flat.sort(key=repr)
        e = flat[0]
        for x in flat[1:]:
            e = S.App('mult', (e, x))
        return S.App('exp', (base, e))
    return t


def canon(strand_terms):
    """Signed messages of a strand, normalised modulo the Diffie-Hellman theory, with variables
    renamed in order of first occurrence."""
    names = {}
    strand_terms = [(sign, dh_normal(t)) for sign, t in strand_terms]

    def go(t):
        if isinstance(t, S.Var):
            if t.name not in names:
                names[t.name] = f"V{len(names)}"
            return S.Var(names[t.name], t.sort)
        if isinstance(t, S.App):
            return S.App(t.f, tuple(go(a) for a in t.args))
        return t
    return tuple((sign, repr(go(t))) for sign, t in strand_terms)


def messages(rule_list):
    """[(name, [(sign, term)])] in strand order is lost by parse_strand_set (it splits + and -), so
    the comparison uses the sent and the received messages separately, each in order."""
    out = []
    for name, fresh, r in rule_list:
        out.append((name, [('+', f.args[0]) for f in r.concl] + [('-', f.args[0]) for f in r.prem]))
    return out


def format_map(typed, gather, rules_path):
    tsrc, tsig, tvars = load(typed)
    gsrc, gsig, gvars = load(gather)
    rules = []
    for line in open(rules_path, encoding='utf-8'):
        line = line.split('#')[0].strip()
        if not line:
            continue
        l, r = line.split('->')
        rules.append((N.TermParser(l, {}, NOCONC).term(), N.TermParser(r, {}, NOCONC).term()))
    ok = True
    print(f"typed:  {typed}\ngather: {gather}\nmap:    {rules_path} ({len(rules)} rules)")

    def compare(what, T, G):
        nonlocal ok
        if len(T) != len(G):
            ok = False
            print(f"  {what}: {len(T)} strand(s) against {len(G)}: DIFFERENT")
            return
        for (tn, tm), (gn, gm) in zip(T, G):
            a = canon([(s, rewrite(t, rules)) for s, t in tm])
            b = canon(gm)
            if a == b:
                print(f"  {what} {tn}: {len(a)} messages, identical under the map")
            else:
                ok = False
                k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                print(f"  {what} {tn}: DIFFERENT at message {k + 1}")
                if k < len(a) and k < len(b):
                    print(f"      typed, mapped: {a[k][0]}{a[k][1][:300]}\n      gather:        {b[k][0]}{b[k][1][:300]}")
    compare('strand', messages(N.parse_strands(tsrc, tvars, NOCONC)), messages(N.parse_strands(gsrc, gvars, NOCONC)))
    ta, tg, _ = N.parse_attack_states(tsrc, tvars, NOCONC)
    ga, gg, _ = N.parse_attack_states(gsrc, gvars, NOCONC)
    compare('attack-state strand', messages(ta), messages(ga))
    tgoals = [repr(dh_normal(rewrite(t, rules))) for _, t in tg]
    ggoals = [repr(dh_normal(t)) for _, t in gg]
    if tgoals == ggoals:
        print(f"  intruder goals: {len(tgoals)}, identical under the map")
    else:
        ok = False
        print(f"  intruder goals: DIFFERENT ({tgoals[:3]} / {ggoals[:3]})")
    print("RESULT: " + ("the typed specification is the Gather specification under the format map" if ok else
                        "the two specifications differ in more than the format map"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('spec')
    ap.add_argument('--conc', default=r'^f\d+$')
    ap.add_argument('--maps-to', help='Gather specification to compare with')
    ap.add_argument('--rules', help='format map (lhs -> rhs per line)')
    a = ap.parse_args()
    if a.maps_to:
        if not a.rules:
            sys.exit('--maps-to needs --rules')
        sys.exit(format_map(a.spec, a.maps_to, a.rules))
    sys.exit(sortedness(a.spec, re.compile(a.conc)))


if __name__ == '__main__':
    main()
