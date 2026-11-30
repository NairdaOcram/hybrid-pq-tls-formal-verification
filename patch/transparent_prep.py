#!/usr/bin/env python3
"""Prepare a theory for the patched Tamarin (transparent.patch).

Finds the transparent constructors of a .spthy file (public symbols f/n with an
equation p_i(f(x1..xn)) = xi for every i), marks their projections p_i as
[destructor] (so Tamarin precomputes no KU source for them), writes the result
to OUT and prints the comma-separated symbol list for TAMARIN_TRANSPARENT.

Only valid when nothing but the declarations applies a projection: no rule, lemma,
restriction, macro, predicate or SAPIC+ process (the models of the paper only use pattern
matching); this is checked. Tactics may mention projections, as they only steer the search.

Usage: transparent_prep.py IN.spthy OUT.spthy
"""
import re
import sys


def main():
    inp, outp = sys.argv[1], sys.argv[2]
    src = open(inp).read()
    decl = {}
    for m in re.finditer(r'\b([A-Za-z_]\w*)/(\d+)', src):
        decl.setdefault(m.group(1), int(m.group(2)))
    proj = {}   # f -> {i: projection name}
    for m in re.finditer(r'\b([A-Za-z_]\w*)\s*\(\s*([A-Za-z_]\w*)\s*\(([^()]*)\)\s*\)\s*=\s*([A-Za-z_]\w*)', src):
        p, f, args, rhs = m.groups()
        args = [a.strip() for a in args.split(',')]
        if rhs in args:
            proj.setdefault(f, {})[args.index(rhs)] = p
    transparent = sorted(f for f, ix in proj.items() if decl.get(f) == len(ix))
    projections = {p for f in transparent for p in proj[f].values()}
    body = re.sub(r'(?s)/\*.*?\*/|//[^\n]*|\b(?:text|section|subsection)\s*\{\*.*?\*\}', '', src)
    next_block = (r'^\s*(?:theory|begin|end|builtins|functions|equations|rule|lemma|restriction|process|let|macros|predicates?|'
                  r'export|options|configuration|tactic|heuristic|diffLemma|equivLemma|diffEquivLemma|accountability|test)\b|^\s*#|\Z')
    rest = re.sub(r'(?ms)^\s*(?:functions|equations|tactic|heuristic)\b.*?(?=%s)' % next_block, '', body)
    used = sorted(p for p in projections if re.search(r'\b%s\s*\(' % re.escape(p), rest))
    if used:
        sys.exit(f"{inp}: projections applied outside the declarations (rule, lemma, restriction, macro, predicate or process): {used}")
    out = re.sub(r'\b(%s)/1\b(?!\s*\[)' % '|'.join(map(re.escape, sorted(projections))),
                 r'\1/1[destructor]', src) if projections else src
    open(outp, 'w').write(out)
    print(','.join(transparent))


if __name__ == '__main__':
    main()
