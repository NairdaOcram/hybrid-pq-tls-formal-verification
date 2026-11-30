#!/usr/bin/env python3
"""Gather (free right-associative pairing) Maude-NPA spec  ->  untyped per-arity
variadic spec.

Every maximal ';'-sequence  t1 ; ... ; tn  (n >= 2) in the protocol strands and
attack states becomes  fn(t1, ..., tn)  with  op fn : Msg ... Msg -> Msg [frozen] .
The three Dolev-Yao pairing strands are replaced by n projection strands and one
composition strand per arity used. Honest strands keep their sorted variables, so
the result differs from the Gather spec ONLY in the concatenation encoding
(flattening), and from the typed variadic spec ONLY in the argument sorts of the
format symbols (typing).

Usage: npa_flatten.py GATHER.maude OUT.maude [--prefix f]
"""
import argparse
import re


def split_top(s, sep):
    out, depth, cur = [], 0, []
    for c in s:
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        if c == sep and depth == 0:
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
    out.append(''.join(cur))
    return out


def strip_parens(s):
    s = s.strip()
    while s.startswith('(') and s.endswith(')'):
        depth = 0
        ok = True
        for i, c in enumerate(s):
            depth += c == '('
            depth -= c == ')'
            if depth == 0 and i < len(s) - 1:
                ok = False
                break
        if not ok:
            break
        s = s[1:-1].strip()
    return s


def flatten(term, prefix, arities):
    """Translate a Maude term (string) with _;_ into fn(...)."""
    t = strip_parens(term)
    parts = split_top(t, ';')
    if len(parts) > 1:
        args = [flatten(p, prefix, arities) for p in parts]
        arities.add(len(args))
        return f"{prefix}{len(args)}({', '.join(args)})"
    # function application f(a1, ..., ak): translate the arguments
    m = re.match(r'^([A-Za-z_][\w\']*)\s*\((.*)\)$', t, re.S)
    if m and balanced(m.group(2)):
        args = [flatten(a, prefix, arities) for a in split_top(m.group(2), ',')]
        return f"{m.group(1)}({', '.join(a.strip() for a in args)})"
    return t.strip()


def balanced(s):
    d = 0
    for c in s:
        d += c == '('
        d -= c == ')'
        if d < 0:
            return False
    return d == 0


def translate_messages(block, prefix, arities):
    """Rewrite every +(...) and -(...) message in a strands/attack block."""
    out, i = [], 0
    while i < len(block):
        m = re.compile(r'([+-])\s*\(').match(block, i)
        if m and (i == 0 or block[i - 1] in ' \t\n,['):
            j = m.end() - 1
            depth, k = 0, j
            while k < len(block):
                depth += block[k] == '('
                depth -= block[k] == ')'
                if depth == 0:
                    break
                k += 1
            inner = block[j + 1:k]
            out.append(f"{m.group(1)}({flatten(inner, prefix, arities)})")
            i = k + 1
            continue
        out.append(block[i])
        i += 1
    return ''.join(out)


def translate_inI(block, prefix, arities):
    """Terms in intruder-knowledge facts:  t inI  /  t !inI."""
    def repl(m):
        return f"{flatten(m.group(1), prefix, arities)} {m.group(2)}"
    return re.sub(r'(?<=[|,]\s)([^|,\n]+?)\s+(!?inI)', repl, block)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('inp')
    ap.add_argument('out')
    ap.add_argument('--prefix', default='f')
    a = ap.parse_args()
    src = open(a.inp, encoding='utf-8').read()
    arities = set()
    # 1. remove the pairing operator declaration
    src = re.sub(r'\n\s*op\s+_;_\s*:\s*Msg\s+Msg\s*->\s*Msg\s*\[[^\]]*\]\s*\.', '\n', src)
    # 2. remove the three pairing strands of the Dolev-Yao block
    dy_start = src.index('STRANDS-DOLEVYAO')
    dy_end = src.index('[nonexec]', dy_start)
    dy = src[dy_start:dy_end]
    head, body = dy.split('=', 1)
    strands = [st for st in split_top(body, '&')]
    keep = [st for st in strands if ';' not in st]
    dy = head + '=' + ' &'.join(keep) + '\n    '
    # 3. translate protocol strands and attack states
    rest = src[dy_end:]
    rest = translate_messages(rest, a.prefix, arities)
    rest = translate_inI(rest, a.prefix, arities)
    # 4. new Dolev-Yao strands for every arity
    new = []
    for n in sorted(arities):
        xs = [f'X{j}:Msg' for j in range(1, n + 1)]
        tup = f"{a.prefix}{n}({', '.join(xs)})"
        for x in xs:
            new.append(f"        :: nil :: [ nil | -({tup}), +({x}), nil ] &")
        new.append(f"        :: nil :: [ nil | {', '.join('-(' + x + ')' for x in xs)}, +({tup}), nil ] &")
    dy = re.sub(r'(STRANDS-DOLEVYAO\s*=)', lambda m: m.group(1) + '\n' + '\n'.join(new) + '\n', dy, count=1)
    src = src[:dy_start] + dy + rest
    # 5. declare the variadic symbols
    decl = ''.join(f"    op {a.prefix}{n} : {' '.join(['Msg'] * n)} -> Msg [frozen] .\n" for n in sorted(arities))
    src = re.sub(r'(fmod PROTOCOL-EXAMPLE-SYMBOLS is\s*\n(?:.*\n)*?)(endfm)', lambda m: m.group(1) + decl + m.group(2),
                 src, count=1)
    src = "--- AUTO-GENERATED by scripts/revision/npa_flatten.py from " + a.inp.split('/')[-1] + \
          " (untyped per-arity variadic encoding)\n" + src
    open(a.out, 'w', encoding='utf-8').write(src)
    print(f"{a.out}: arities {sorted(arities)}")


if __name__ == '__main__':
    main()
