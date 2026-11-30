#!/usr/bin/env python3
"""Translation validation for re-encoded Tamarin theories.

"The two models differ in nothing but the concatenation encoding" is a claim about two files. This
script checks it, with three tests that do not share code with spthy_encode.py:

  source   the flat source, with funcN(...) / opair(...) read back as tuples, is the pair source
           token by token (comments, the declarations of the encoding and the theory name aside;
           tuples are compared up to right-nesting, <a,<b,c>> = <a,b,c>);
  left     no native tuple is left in the rules and lemmas of the flat theory, as Tamarin parses it
           (for SAPIC+ models these are the rules of the translated process);
  rules    the rules of the flat theory, mapped back to pairs, are the rules of the pair theory
           (only if both have the same number of rules: SAPIC translates `let` and `in` with a
           tuple pattern differently from those with a function symbol).

Usage: encode_validate.py PAIR.spthy FLAT.spthy [--conc REGEX] [--no-tamarin]
                          [--pair-pp FILE] [--flat-pp FILE]
Exit code 0 if every test that ran passed, 1 otherwise.
"""
import argparse
import collections
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scf_check as S   # noqa: E402
import scf_flow as F    # noqa: E402

TOKEN = re.compile(r"""
      (?P<str>'[^'\n]*'|"[^"\n]*")
    | (?P<op>-->|==>|<=>|<->|--\[|\]->|<<|\+\+|%\+)
    | (?P<id>[~$%\#!=]?[A-Za-z0-9_][A-Za-z0-9_.]*)
    | (?P<p>\S)
    """, re.X)
SECTIONS = ('builtins', 'functions', 'equations')
BODY = {'rule', 'let', 'process', 'lemma', 'restriction', 'predicates', 'predicate', 'macros', 'tactic',
        'heuristic', 'section', 'text', 'export', 'options', 'diffLemma', 'configuration', 'test', 'end'}


def strip_comments(src):
    return re.sub(r'//[^\n]*|/\*.*?\*/', ' ', src, flags=re.S)


def desugar(raw):
    """f{m}k is f(m, k) (Tamarin's notation for encryptions)."""
    out, i = [], 0
    while i < len(raw):
        t = raw[i]
        if t == '{' and out and re.fullmatch(r'[A-Za-z_]\w*', out[-1]) and out[-1] not in ('text', 'section', 'subsection'):
            depth, j = 0, i
            while j < len(raw):
                depth += raw[j] == '{'
                depth -= raw[j] == '}'
                if depth == 0:
                    break
                j += 1
            k = j + 1                                           # the key: one primary term
            if k < len(raw) and raw[k] == '(' or (k + 1 < len(raw) and raw[k + 1] == '('
                                                  and re.fullmatch(r'[~$]?[A-Za-z_]\w*', raw[k])):
                e = k if raw[k] == '(' else k + 1
                depth = 0
                while e < len(raw):
                    depth += raw[e] == '('
                    depth -= raw[e] == ')'
                    if depth == 0:
                        break
                    e += 1
            else:
                e = k
            if j < len(raw) and e < len(raw):
                out += ['('] + desugar(raw[i + 1:j]) + [','] + desugar(raw[k:e + 1]) + [')']
                i = e + 1
                continue
        out.append(t)
        i += 1
    return out


def split_decls(raw):
    """(sections, body): the builtins/functions/equations declarations, wherever they stand, and the rest."""
    sec, body = {x: [] for x in SECTIONS}, []
    k, name, cur, depth = 0, None, [], 0

    def flush():
        nonlocal cur
        if name and cur:
            sec[name].append(cur)
        cur = []
    while k < len(raw):
        t = raw[k]
        if depth == 0 and t in SECTIONS:
            j = k + 1
            if j < len(raw) and raw[j] == '[':                  # equations [convergent]:
                while j < len(raw) and raw[j] != ']':
                    j += 1
                j += 1
            if j < len(raw) and raw[j] == ':':
                flush()
                name, k = t, j + 1
                continue
        if name is not None and depth == 0 and t in BODY:
            flush()
            name = None
        if name is None:
            body.append(t)
        else:
            depth += t in ('(', '<', '[', '{')
            depth -= t in (')', '>', ']', '}')
            if t == ',' and depth == 0:
                flush()
            else:
                cur.append(t)
        k += 1
    flush()
    return sec, body


def signature(sec, body, conc):
    """The declarations as multisets, with the encoding erased and without the projections that the
    encoding adds (projections of a tuple whose symbol does not occur in the body)."""
    used = set(body)
    eqs, dropped = [], {'pair', 'fst', 'snd'}
    for e in sec['equations']:
        e2 = erase(e, conc)[0]
        txt = ' '.join(e2)
        m = re.match(r'(\S+) \( < ([^()<>]*) > \) = (\S+)$', txt)
        if m and m.group(3) in m.group(2).split(' , ') and m.group(1) not in used:
            dropped.add(m.group(1))
            continue
        eqs.append(txt)
    funs = [' '.join(f) for f in sec['functions'] if not conc.match(f[0]) and f[0] not in dropped]
    return (collections.Counter(' '.join(b) for b in sec['builtins']), collections.Counter(funs),
            collections.Counter(eqs))


def erase(raw, conc):
    """Erase the encoding from a token stream: funcN(a,..) and opair(a,b) become <a,..>, right-nested
    tuples are flattened and <t> is t. Also returns the number of native tuples in the input."""
    out, stack = [], []           # stack of '(' kinds: True = this parenthesis stands for a tuple
    i, native = 0, 0
    while i < len(raw):
        t = raw[i]
        if conc.match(t) and i + 1 < len(raw) and raw[i + 1] == '(':
            out.append('<')
            stack.append(True)
            i += 2
            continue
        if t == '(':
            stack.append(False)
        elif t == ')':
            if stack and stack.pop():
                t = '>'
        elif t == '<':
            native += 1           # corrected below: only a '<' that is closed and holds a comma is a tuple
            t = '<n'
        out.append(t)
        i += 1
    match, opens = {}, []
    for k, t in enumerate(out):
        if t in ('<', '<n'):
            opens.append(k)
        elif t == '>' and opens:
            match[opens.pop()] = k
    drop, native = set(), 0
    for o, c in match.items():
        depth, comma = 0, False
        for t in out[o + 1:c]:
            depth += t in ('<', '<n', '(', '{', '[')
            depth -= t in ('>', ')', '}', ']')
            comma |= t == ',' and depth == 0
        if not comma:
            drop |= {o, c}                                      # <t> is t
        elif out[o] == '<n':
            native += 1
        if o > 0 and out[o - 1] == ',' and c + 1 < len(out) and out[c + 1] == '>':
            drop |= {o, c}                                      # <a,<b,c>> is <a,b,c>
    return ['<' if t == '<n' else t for k, t in enumerate(out) if k not in drop], native


def lex(src):
    raw = [m.group(0) for m in TOKEN.finditer(strip_comments(src))]
    # tactic regexes mention the encoding as text
    raw = [re.sub(r'(?:func\d+|opair)\\\(', '<', t) if t.startswith('"') else t for t in raw]
    for k, t in enumerate(raw[:-1]):
        if t == 'theory':
            raw[k + 1] = '<theory-name>'
            break
    # the order of the attributes of a lemma or rule does not matter:  lemma l [a, b]:  =  lemma l [b, a]:
    out, k = [], 0
    while k < len(raw):
        if raw[k] == '[' and k >= 2 and raw[k - 2] in ('lemma', 'rule', 'restriction'):
            depth, j = 0, k
            while j < len(raw):
                depth += raw[j] in '[{('
                depth -= raw[j] in ']})'
                if depth == 0:
                    break
                j += 1
            items, cur, depth = [], [], 0
            for t in raw[k + 1:j]:
                depth += t in '[{('
                depth -= t in ']})'
                if t == ',' and depth == 0:
                    items.append(cur)
                    cur = []
                else:
                    cur.append(t)
            items.append(cur)
            out.append('[')
            for n, it in enumerate(sorted(items)):
                out += ([','] if n else []) + it
            out.append(']')
            k = j + 1
            continue
        out.append(raw[k])
        k += 1
    return desugar(out)


def source_test(pair_src, flat_src, conc):
    """(ok, messages)"""
    msgs, ok = [], True
    sp, bp = split_decls(lex(pair_src))
    sf, bf = split_decls(lex(flat_src))
    for what, x, y in zip(('builtins', 'functions', 'equations'), signature(sp, bp, conc), signature(sf, bf, conc)):
        if x != y:
            ok = False
            msgs.append(f"{what} differ: only in the pair theory {sorted((x - y).elements())[:6]}, "
                        f"only in the flat theory {sorted((y - x).elements())[:6]}")
    a, _ = erase(bp, conc)
    b, native = erase(bf, conc)
    if native:
        ok = False
        msgs.append(f"{native} native tuple(s) left in the flat source")
    if a == b:
        msgs.append(f"body identical up to the encoding ({len(a)} tokens)")
    else:
        ok = False
        k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        msgs.append(f"body differs, first at token {k}:\n      pair: ... {' '.join(a[max(0, k - 8):k + 10])}\n"
                    f"      flat: ... {' '.join(b[max(0, k - 8):k + 10])}")
    return ok, msgs


def pretty(path, given):
    if given:
        return open(given, encoding='utf-8').read()
    p = subprocess.run(['tamarin-prover', '--derivcheck-timeout=0', os.path.basename(path)],
                       cwd=os.path.dirname(os.path.abspath(path)), capture_output=True, text=True)
    return p.stdout


def load(txt, cre):
    rules = []
    for m in S.RULE_RE.finditer(txt):
        prem, act, concl = S.parse_rule_body(m.group(2), cre)
        rules.append((m.group(1), prem, act, concl))
    return rules


def show(rule, cre):
    def fs(facts):
        # SAPIC names the action of a `let` restriction after the text of the process, which
        # contains the encoding (Restr_letkey.. / Restr_letfunckey..): keep the position only
        return ', '.join(('!' if f.persistent else '') + re.sub(r'^Restr_[A-Za-z]+_', 'Restr__', f.name) + '(' +
                         ', '.join(repr(S.unflat(a, cre)) for a in f.args) + ')' for f in facts)
    return f"[{fs(rule[1])}] --[{fs(rule[2])}]-> [{fs(rule[3])}]"


def has_pair(t):
    return isinstance(t, S.App) and (t.f == 'pair' or any(has_pair(a) for a in t.args))


def chain_elems(t):
    out = []
    while isinstance(t, S.App) and t.f == 'pair':
        out.append(t.args[0])
        t = t.args[1]
    return out + [t]


def left_test(flat_txt, cre):
    """Native tuples in the rules and lemmas of the flat theory. The SAPIC translation adds tuples of
    its own, which are not part of the model: the argument tuple of a destructor application in a
    Let_<position> fact, and the input of the ReportRule of the locations-report builtin."""
    hits = []
    for name, prem, act, concl in load(flat_txt, cre):
        if name == 'ReportRule':
            continue
        for f in prem + act + concl:
            for a in f.args:
                parts = chain_elems(a) if re.fullmatch(r'Let_\d+', f.name) else [a]
                if any(has_pair(x) for x in parts):
                    hits.append(f"rule {name}, {f.name}: {a!r}"[:160])
    for m in S.LEMMA_RE.finditer(flat_txt):
        body = re.split(r'/\*', m.group(2))[0]
        for fact, args, _, _ in F.scan_atoms(body):
            for a in S.split_top(args):
                try:
                    if has_pair(S.TermParser(a, cre).term()):
                        hits.append(f"lemma {m.group(1)}, {fact}: {a.strip()}"[:160])
                except Exception:  # noqa: BLE001
                    pass
    return not hits, hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pair')
    ap.add_argument('flat')
    ap.add_argument('--conc', default=r'^(func\d+|opair)$', help='concatenation symbols of the flat theory')
    ap.add_argument('--no-tamarin', action='store_true', help='source test only')
    ap.add_argument('--pair-pp', help="Tamarin's pretty-printed pair theory (otherwise tamarin-prover is run, parse only)")
    ap.add_argument('--flat-pp')
    a = ap.parse_args()
    conc = re.compile(a.conc)
    ok = True
    good, msgs = source_test(open(a.pair, encoding='utf-8').read(), open(a.flat, encoding='utf-8').read(), conc)
    ok &= good
    print(f"{a.flat}")
    print(f"  source: {'OK' if good else 'DIFFERENT'}: " + '; '.join(msgs))
    if not a.no_tamarin:
        ptxt, ftxt = pretty(a.pair, a.pair_pp), pretty(a.flat, a.flat_pp)
        none = re.compile(r'^\b$')
        good, hits = left_test(ftxt, conc)
        ok &= good
        print(f"  left:   {'no native tuple in the rules and lemmas' if good else f'{len(hits)} NATIVE TUPLE(S) LEFT'}")
        for h in hits[:5]:
            print(f"      {h}")
        P, Fl = load(ptxt, none), load(ftxt, conc)
        if not P or not Fl:
            print("  rules:  not checked (Tamarin printed no rules)")
            ok = False
        elif len(P) != len(Fl):
            print(f"  rules:  not comparable ({len(P)} pair rules, {len(Fl)} flat rules: the translation of the "
                  f"process depends on the encoding)")
        else:
            cp = collections.Counter(show(r, none) for r in P)
            cf = collections.Counter(show(r, conc) for r in Fl)
            op, of = cp - cf, cf - cp
            good = not op and not of
            ok &= good
            print(f"  rules:  {len(P)} rules, " + ("unflat(flat) = pair" if good else
                  f"MISMATCH ({sum(op.values())} pair rule(s) without image, {sum(of.values())} flat rule(s) without preimage)"))
            for s in list(op)[:2]:
                print("      pair only: " + s[:230])
            for s in list(of)[:2]:
                print("      flat only: " + s[:230])
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
