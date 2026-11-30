#!/usr/bin/env python3
"""Confusion completion for flat Tamarin encodings (Theorem "Completion").

For every structure confusion reported by scf_check.py, the rule containing the
confused tail variable x receives a *confusion instance*: x is instantiated by a
flat tuple funck(z1,...,zk) (k given by the pair-model witness), the confused
opaque subterm is re-flattened so that it matches the longer chain, and every
other occurrence of x carries funck(z1,...,zk). Each instance maps under unflat to
an instance of the original pair rule, so the completed theory has the same pair
semantics; the process is iterated until the checker reports no confusion.

Usage: scf_complete.py FLAT.spthy OUT.spthy [--conc REGEX] [--func-prefix func]
                                             [--max-iter N]
"""

import argparse
import re
import subprocess
import sys
import tempfile

import scf_check as S


# ---------------------------------------------------------------------------
# Printing back to Tamarin syntax
# ---------------------------------------------------------------------------

def tam(t):
    if isinstance(t, S.Var):
        p = {'fresh': '~', 'pub': '$', 'nat': '%'}.get(t.sort, '')
        return p + t.name.replace('.', '_')
    if isinstance(t, S.Name):
        return f"'{t.value}'"
    if t.f == 'pair':
        items, u = [], t
        while isinstance(u, S.App) and u.f == 'pair':
            items.append(u.args[0])
            u = u.args[1]
        items.append(u)
        return '<' + ', '.join(tam(x) for x in items) + '>'
    infix = {'xor': '⊕', 'exp': '^', 'mult': '*', 'union': '++'}
    if t.f in infix and len(t.args) == 2:
        return f"({tam(t.args[0])}{infix[t.f]}{tam(t.args[1])})"
    if not t.args:
        return t.f
    return f"{t.f}({', '.join(tam(a) for a in t.args)})"


def tam_fact(f):
    return ('!' if f.persistent else '') + f"{f.name}({', '.join(tam(a) for a in f.args)})"


def tam_rule(name, prem, act, concl):
    p = ', '.join(tam_fact(f) for f in prem)
    a = ', '.join(tam_fact(f) for f in act)
    c = ', '.join(tam_fact(f) for f in concl)
    arrow = f"--[ {a} ]->" if a else "-->"
    return f"rule {name}:\n  [ {p} ]\n  {arrow}\n  [ {c} ]\n"


# ---------------------------------------------------------------------------
# Building confusion instances
# ---------------------------------------------------------------------------

def subst(t, m):
    if isinstance(t, S.Var):
        return m.get(t, t)
    if isinstance(t, S.App):
        return S.App(t.f, tuple(subst(a, m) for a in t.args))
    return t


def chain_len(t):
    n = 1
    while isinstance(t, S.App) and t.f == 'pair':
        n += 1
        t = t.args[1]
    return n


def tail_vars(t, conc_re, acc=None):
    acc = set() if acc is None else acc
    if isinstance(t, S.App):
        if S.is_conc(t.f, conc_re) and t.args and isinstance(t.args[-1], S.Var) \
                and t.args[-1].sort == 'msg':
            acc.add(t.args[-1])
        for a in t.args:
            tail_vars(a, conc_re, acc)
    return acc


def longest_chain_with_tail(t, x, conc_re):
    """Arity of the f_n in t whose last argument is x (0 if none)."""
    best = 0
    if isinstance(t, S.App):
        if S.is_conc(t.f, conc_re) and t.args and t.args[-1] == x:
            best = len(t.args)
        for a in t.args:
            best = max(best, longest_chain_with_tail(a, x, conc_re))
    return best


def reflatten_at(t, x, k, zs, prefix, conc_re):
    """Inside t, replace f_n(..., x) by f_{n+k-1}(..., z1..zk)."""
    if isinstance(t, S.App):
        args = tuple(reflatten_at(a, x, k, zs, prefix, conc_re) for a in t.args)
        if S.is_conc(t.f, conc_re) and t.f != 'pair' and args and args[-1] == x:
            n = len(args)
            return S.App(f"{prefix}{n + k - 1}", args[:-1] + tuple(zs))
        return S.App(t.f, args)
    return t


def replace_subterm(t, old, new):
    if t == old:
        return new
    if isinstance(t, S.App):
        return S.App(t.f, tuple(replace_subterm(a, old, new) for a in t.args))
    return t


def max_arity(rules, conc_re):
    best = 2

    def go(t):
        nonlocal best
        if isinstance(t, S.App):
            if S.is_conc(t.f, conc_re) and t.f != 'pair':
                best = max(best, len(t.args))
            for a in t.args:
                go(a)
    for r in rules:
        for f in r.prem + r.act + r.concl:
            for a in f.args:
                go(a)
    return best


def confusion_instances(rules, conc_re, prefix, slots=None, start=0, cap=None):
    """Run the check on base patterns only and build one instance per root confusion."""
    by_name = {r.name: r for r in rules}
    counter, unchecked = [0], []
    base = []
    for r in rules:
        for kind, t in S.rule_opaque_terms(r, conc_re, counter, unchecked, slots):
            base.append((r.name, kind, t))
    if slots is not None:
        for slot, terms in slots.lemma_terms.items():
            for t in terms:
                base.append(('lemma', 'act', S.App(S.slot_head(slots, *slot), (t,))))
    out, seen = [], set()
    for (r1, k1, s) in base:
        if r1 == 'lemma':
            continue
        for (r2, k2, t) in base:
            if not S.relevant(k1, k2):
                continue
            s1, t1 = S.rename(s, '_a'), S.rename(t, '_b')
            if S.check_pair(s1, t1, conc_re) is None:
                continue
            sp = S.unify(S.unflat(s1, conc_re), S.unflat(t1, conc_re))
            # (1) format/tag confusion: same-arity concatenation symbols with
            #     different names at the same position -> swap the symbol in s
            swapped = swap_tags(s, t, conc_re)
            if swapped is not None and swapped != s:
                key = (r1, repr(s), 'tag', repr(swapped))
                if key not in seen:
                    seen.add(key)
                    rule = by_name[r1]

                    def trs(term, s=s, swapped=swapped):
                        return replace_subterm(term, s, swapped)

                    def trsf(facts, trs=trs):
                        return [S.Fact(f.name, tuple(trs(a) for a in f.args), f.persistent) for f in facts]
                    out.append((f"{r1}_conf{start + len(out) + 1}", trsf(rule.prem), trsf(rule.act),
                                trsf(rule.concl), f"{r1}: format of {s!r} read as {swapped!r}"))
            # (2) tail confusion: which tail variables of s are bound to chains in the pair witness?
            for x in tail_vars(s, conc_re):
                val = S.resolve(S.Var(x.name + '_a', x.sort), sp)
                if not (isinstance(val, S.App) and val.f == 'pair'):
                    continue
                k = chain_len(val)
                # a confusion instance never needs a chain longer than the longest
                # consumed pattern (bound L = maximal arity of the original theory)
                if cap is not None and longest_chain_with_tail(s, x, conc_re) - 1 + k > cap:
                    continue
                key = (r1, repr(s), x.name, k)
                if key in seen:
                    continue
                seen.add(key)
                zs = [S.Var(f"{x.name}_z{i}", 'msg') for i in range(1, k + 1)]
                fk = S.App(f"{prefix}{k}", tuple(zs))
                rule = by_name[r1]
                new_s = reflatten_at(s, x, k, zs, prefix, conc_re)

                def tr(term):
                    # re-flatten only inside the confused opaque subterm s
                    return subst(replace_subterm(term, s, new_s), {x: fk})

                def trf(facts):
                    return [S.Fact(f.name, tuple(tr(a) for a in f.args), f.persistent) for f in facts]
                out.append((f"{r1}_conf{start + len(out) + 1}", trf(rule.prem), trf(rule.act),
                            trf(rule.concl), f"{r1}: {x.name} := {prefix}{k}(...) inside {s!r}"))
    return out


def swap_tags(s, t, conc_re):
    """Walk s and t in parallel; where both have concatenation symbols of equal arity
    but different names, use t's symbol. Returns None if the shapes diverge elsewhere."""
    if isinstance(s, S.App) and isinstance(t, S.App):
        if len(s.args) != len(t.args):
            return s if not (S.is_conc(s.f, conc_re) and S.is_conc(t.f, conc_re)) else None
        f = s.f
        if s.f != t.f:
            if S.is_conc(s.f, conc_re) and S.is_conc(t.f, conc_re) and s.f != 'pair' and t.f != 'pair':
                f = t.f
            else:
                return None
        args = []
        for a, b in zip(s.args, t.args):
            r = swap_tags(a, b, conc_re)
            if r is None:
                return None
            args.append(r)
        return S.App(f, tuple(args))
    return s


def needed_arities(text, prefix):
    return {int(m) for m in re.findall(rf'\b{prefix}(\d+)\s*\(', text)}


def declared_arities(text, prefix):
    return {int(m) for m in re.findall(rf'\b{prefix}(\d+)/\d+', text)}


def decl(prefix, n):
    xs = [f"x{i}" for i in range(1, n + 1)]
    gets = ', '.join(f"get{i}{prefix}{n}/1" for i in range(1, n + 1))
    eqs = ',\n           '.join(f"get{i}{prefix}{n}({prefix}{n}({', '.join(xs)})) = x{i}"
                                for i in range(1, n + 1))
    return f"functions: {prefix}{n}/{n}, {gets}\nequations: {eqs}\n\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('flat')
    ap.add_argument('out')
    ap.add_argument('--conc', default=r'^(func|f|fmt)\d+$')
    ap.add_argument('--func-prefix', default='func')
    ap.add_argument('--max-iter', type=int, default=3)
    a = ap.parse_args()
    conc_re = re.compile(a.conc)
    src = open(a.flat, encoding='utf-8').read()
    added_total = []
    cur = src
    cap = None
    for it in range(a.max_iter):
        with tempfile.NamedTemporaryFile('w', suffix='.spthy', delete=False) as tf:
            tf.write(cur)
        rules, slots = S.load_theory(tf.name, None, conc_re, want_slots=True)
        if not rules:
            sys.exit("could not parse the (intermediate) theory with Tamarin")
        if cap is None:
            cap = max_arity(rules, conc_re)
            print(f"chain bound L = {cap}")
        inst = confusion_instances(rules, conc_re, a.func_prefix, slots, len(added_total), cap)
        known = {n for n, *_ in added_total}
        inst = [i for i in inst if not any(i[4] == j[4] for j in added_total)]
        if not inst:
            break
        added_total.extend(inst)
        block = "\n// ---- confusion completion (scripts/revision/scf_complete.py) ----\n"
        for name, p, ac, c, why in inst:
            block += f"// {why}\n" + tam_rule(name, p, ac, c) + "\n"
        # declare missing arities before the first rule
        need = needed_arities(block, a.func_prefix) - declared_arities(cur, a.func_prefix)
        decls = ''.join(decl(a.func_prefix, n) for n in sorted(need) if n >= 2)
        first_rule = re.search(r'^\s*rule\s', cur, re.M).start()
        cur = cur[:first_rule] + decls + cur[first_rule:]
        idx = re.search(r'^\s*lemma\s', cur, re.M)
        pos = idx.start() if idx else cur.rindex('end')
        cur = cur[:pos] + block + "\n" + cur[pos:]
    cur = re.sub(r'^theory (\S+)', r'theory \1_Completed', cur, count=1, flags=re.M)
    open(a.out, 'w', encoding='utf-8').write(cur)
    print(f"added {len(added_total)} confusion instance(s):")
    for name, *_, why in added_total:
        print(f"  {name}: {why}")


if __name__ == '__main__':
    main()
