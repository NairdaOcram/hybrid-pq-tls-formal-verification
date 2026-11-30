#!/usr/bin/env python3
"""Source-to-source re-encoding of Tamarin theories.

Rewrites every syntactic tuple <t1,...,tn> of a .spthy file (rules, lets,
lemmas, restrictions, tactic regexes) into one of the encodings studied in the
paper, and adds the corresponding function declarations:

  variadic  : <t1,...,tn>  ->  funcN(t1,...,tn)           (per-arity, as in the artifact)
  flat      : maximal right chains flattened: <a,<b,c>> -> func3(a,b,c)   (canonical)
  headtail  : <t1,...,tn>  ->  opair(t1, opair(t2, ... tn))  (user-level pairs)

Temporal comparisons (#i < #j, j < i), arrows (-->, ]->, ==>, <=>) and comments
are left untouched. SAPIC patterns <=x, y> are tuples and are rewritten (func2(=x, y)).
Check every output with encode_validate.py: it compares the rules of the two models and
reports any native tuple that was left behind. Tactic regexes are rewritten where they mention a tuple
('<' immediately followed by a term), assuming binary tuples there; review them.

Usage: spthy_encode.py IN.spthy OUT.spthy --mode {variadic,flat,headtail}
                       [--prefix func] [--theory-suffix _Variadic]
"""

import argparse
import re
import sys


def find_tuple_end(s, i):
    """s[i] == '<'. Return index of the matching '>' if this '<' opens a tuple
    (balanced, contains a top-level comma), else None."""
    depth_par = 0
    depth_ang = 0
    comma = False
    j = i
    n = len(s)
    in_str = False
    while j < n:
        c = s[j]
        if in_str:
            if c == "'":
                in_str = False
            j += 1
            continue
        if c == "'":
            in_str = True
        elif c in '({':
            depth_par += 1
        elif c in ')}':
            depth_par -= 1
            if depth_par < 0:
                return None
        elif c == '<':
            # arrows/implications inside? '<-' and '<=>' are not tuples. '<=x' is: SAPIC writes
            # the pattern <=x, y> for "a pair whose first component equals x".
            if j + 1 < n and (s[j + 1] == '-' or s[j + 1:j + 3] == '=>'):
                return None
            depth_ang += 1
        elif c == '>':
            if j > 0 and s[j - 1] in '-=':   # -->, ]->, ==>
                return None
            depth_ang -= 1
            if depth_ang == 0:
                return j if comma else None
        elif c == ',' and depth_par == 0 and depth_ang == 1:
            comma = True
        elif c in '@"&|' and depth_par == 0:
            return None
        elif c == '\n' and s[i:j].count('\n') > 12:
            return None
        j += 1
    return None


def split_args(s):
    out, dp, da, cur, in_str = [], 0, 0, [], False
    for c in s:
        if in_str:
            cur.append(c)
            if c == "'":
                in_str = False
            continue
        if c == "'":
            in_str = True
        elif c in '({':
            dp += 1
        elif c in ')}':
            dp -= 1
        elif c == '<':
            da += 1
        elif c == '>':
            da -= 1
        if c == ',' and dp == 0 and da == 0:
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
    out.append(''.join(cur))
    return out


def is_tuple_start(s, i):
    """A '<' may open a tuple unless it is part of an arrow/comparison operator
    ('<=', '<-', '<<', '<>') ; whether it really is a tuple is decided by
    find_tuple_end (balanced '<...>' containing a top-level comma, stopping at
    formula connectives), which rules out temporal comparisons such as 'j < i'."""
    nxt = s[i + 1:i + 2]
    prv = s[i - 1:i] if i > 0 else ''
    if nxt == '=':
        # '<=>' is the equivalence; '<=x, ...>' is a SAPIC pattern
        return s[i + 2:i + 3] != '>' and prv != '<'
    return nxt not in ('-', '<', '>') and prv != '<'


def rewrite_terms(text, mode, prefix, arities):
    """Rewrite tuples in a code region (no comments)."""
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '{' and i > 0 and (text[i - 1].isalnum() or text[i - 1] == '_'):
            depth, j = 0, i
            while j < n:
                depth += text[j] in '({<'
                depth -= text[j] in ')}>'
                if depth == 0:
                    break
                j += 1
            inner = text[i + 1:j]
            args = split_args(inner)
            if j < n and len(args) > 1:
                args = [rewrite_terms(x, mode, prefix, arities) for x in args]
                out.append('{' + encode(args, mode, prefix, arities) + '}')
                i = j + 1
                continue
        if c == '<' and is_tuple_start(text, i):
            e = find_tuple_end(text, i)
            if e is not None:
                inner = text[i + 1:e]
                args = [rewrite_terms(a, mode, prefix, arities) for a in split_args(inner)]
                out.append(encode(args, mode, prefix, arities))
                i = e + 1
                continue
        out.append(c)
        i += 1
    return ''.join(out)


def encode(args, mode, prefix, arities):
    args = [a.strip() for a in args]
    if mode == 'headtail':
        r = args[-1]
        for a in reversed(args[:-1]):
            r = f"opair({a}, {r})"
        return r
    if mode == 'flat':
        # absorb a trailing flat tuple: <a, funcK(...)> -> func(K+1)(a, ...)
        last = args[-1]
        m = re.fullmatch(rf'{prefix}(\d+)\((.*)\)', last, re.S)
        if m and balanced(m.group(2)):
            args = args[:-1] + [x.strip() for x in split_args(m.group(2))]
    arities.add(len(args))
    return f"{prefix}{len(args)}({', '.join(args)})"


def balanced(s):
    d = 0
    for c in s:
        d += c == '('
        d -= c == ')'
        if d < 0:
            return False
    return d == 0


def rewrite_regex(line, mode, prefix):
    """Tactic regexes: '<' immediately followed by a term start denotes a tuple."""
    def repl(m):
        r = m.group(0)
        if re.search(r'#\w*\s*<|<\s*#', r) or '<.*=' in r:
            return r
        target = 'opair\\(' if mode == 'headtail' else f'{prefix}2\\('
        return re.sub(r"<(?=['~$A-Za-z(\"])", lambda _: target, r)
    return re.sub(r'regex\s+"[^"]*"', repl, line)


def process(src, mode, prefix):
    arities = set()
    # mask comments with identifier-like placeholders so that tuples spanning an
    # inline comment (e.g. "None/*maybeKemEncap*/,") are still recognised; formal
    # comments text{* ... *} (also section/subsection) are prose and are kept as is
    comments = []

    def mask(m):
        comments.append(m.group(0))
        return f"__CMT{len(comments) - 1}__"
    masked = re.sub(r'//[^\n]*|/\*.*?\*/|\b(?:text|section|subsection)\s*\{\*.*?\*\}',
                    mask, src, flags=re.S)
    buf, code_lines = [], []
    for ln in masked.split('\n'):
        if re.match(r'\s*(regex|prio|deprio|presort|tactic)\b', ln):
            if code_lines:
                buf.append(rewrite_terms('\n'.join(code_lines), mode, prefix, arities))
                code_lines = []
            buf.append(rewrite_regex(ln, mode, prefix))
        else:
            code_lines.append(ln)
    if code_lines:
        buf.append(rewrite_terms('\n'.join(code_lines), mode, prefix, arities))
    out = '\n'.join(buf)
    out = re.sub(r'__CMT(\d+)__', lambda m: comments[int(m.group(1))], out)
    return out, arities


def declarations(mode, prefix, arities):
    if mode == 'headtail':
        return ("functions: opair/2, ofst/1, osnd/1\n"
                "equations: ofst(opair(x,y)) = x, osnd(opair(x,y)) = y\n\n")
    d = []
    for n in sorted(arities):
        xs = ', '.join(f"x{i}" for i in range(1, n + 1))
        gets = ', '.join(f"get{i}{prefix}{n}/1" for i in range(1, n + 1))
        eqs = ',\n           '.join(f"get{i}{prefix}{n}({prefix}{n}({xs})) = x{i}" for i in range(1, n + 1))
        d.append(f"functions: {prefix}{n}/{n}, {gets}\nequations: {eqs}\n")
    return '\n'.join(d) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('inp')
    ap.add_argument('out')
    ap.add_argument('--mode', choices=['variadic', 'flat', 'headtail'], required=True)
    ap.add_argument('--prefix', default='func')
    ap.add_argument('--theory-suffix', default=None)
    a = ap.parse_args()
    src = open(a.inp, encoding='utf-8').read()
    body, arities = process(src, a.mode, a.prefix)
    suf = a.theory_suffix or {'variadic': '_Variadic', 'flat': '_Flat', 'headtail': '_HeadTail'}[a.mode]
    body = re.sub(r'^(\s*theory\s+)(\S+)', lambda m: m.group(1) + m.group(2) + suf, body, count=1, flags=re.M)
    decl = declarations(a.mode, a.prefix, arities)
    # 'begin' stands on its own line or ends the theory line ("theory T begin")
    m = re.search(r'^\s*(?:theory\s+\S+\s+)?begin\b[^\n]*\n', body, re.M)
    if not m:
        sys.exit('no "begin" found')
    # put declarations after the builtins/functions block that follows 'begin'
    insert_at = m.end()
    mb = re.search(r'^\s*builtins\s*:[^\n]*(\n[ \t]+[^\n]*)*\n', body[insert_at:], re.M)
    if mb and mb.start() < 400:
        insert_at += mb.end()
    body = body[:insert_at] + '\n' + decl + body[insert_at:]
    open(a.out, 'w', encoding='utf-8').write(body)
    print(f"{a.out}: mode={a.mode}, arities={sorted(arities)}")


if __name__ == '__main__':
    main()
