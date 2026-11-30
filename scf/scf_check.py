#!/usr/bin/env python3
"""Structure-confusion-freeness (SCF) checker for Tamarin theories.

Given a Tamarin theory written with a flat concatenation encoding (variadic
symbols such as func2/func3/..., or any user-chosen n-ary symbols), the checker
decides whether the theory is *structure-confusion free* (SCF).

Two engines (--engine):

  flow (default)  scf_flow.py: a may-unify closure over the pattern subterms, with one node per
                  rule variable.
  pool            the original bounded saturation of opaque patterns:

                      for all opaque patterns s, t:
                          every mgu of unflat(s) =? unflat(t)   (free right-nested pairs)
                          is the image of an mgu of s =? t      (flat encoding)

If the theory is SCF, it satisfies exactly the same knowledge-positive properties as its
pair version (Corollary "Attack equivalence"): those in which KU occurs only positively in
a counterexample. The checker lists the lemmas and restrictions that are not knowledge-positive;
their verdict may differ between the encodings. Every reported confusion is a place where the pair model
admits a match under an opaque context (encryption, hash, state fact, action fact)
that the flat model cannot perform, i.e. a potential missed attack.

Usage:
  scf_check.py THEORY.spthy [--engine flow|pool] [--conc REGEX|auto] [--json OUT]
                            [--tamarin-output FILE] [--theory auto|optimistic|conservative]
                            [--rounds N]            (pool engine only)

  --conc REGEX   function symbols that encode concatenation in the flat model
                 (default: ^func\\d+$ ; built-in tuples <...> are always treated as
                 concatenation).
"""

import argparse
import itertools
import json
import re
import subprocess
import sys
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Terms
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Var:
    name: str
    sort: str  # 'msg', 'fresh', 'pub', 'theory', 'nat'
    orig: frozenset = None  # fresh variables: possible generation sites (None = any)

    def __repr__(self):
        p = {'fresh': '~', 'pub': '$', 'theory': '@', 'nat': '%'}.get(self.sort, '')
        return p + self.name


@dataclass(frozen=True)
class App:
    f: str
    args: tuple

    def __repr__(self):
        if self.f == 'pair':
            items, t = [], self
            while isinstance(t, App) and t.f == 'pair':
                items.append(t.args[0])
                t = t.args[1]
            items.append(t)
            return '<' + ', '.join(map(repr, items)) + '>'
        if not self.args:
            return self.f
        return f"{self.f}({', '.join(map(repr, self.args))})"


@dataclass(frozen=True)
class Name:  # public constants 'c' and fresh/public names
    value: str
    sort: str  # 'pub' or 'fresh'

    def __repr__(self):
        return f"'{self.value}'" if self.sort == 'pub' else f"~'{self.value}'"


INFIX = {'⊕': 'xor', '^': 'exp', '*': 'mult', '++': 'union', '+': 'natplus', '%+': 'natplus'}
THEORY_HEADS = {'xor', 'exp', 'mult', 'union', 'inv', 'one', 'zero', 'DH_neutral',
                'natplus', 'empty'}
NETWORK_FACTS = {'In', 'Out', 'Fr', 'K', 'KU', 'KD'}


class ParseError(Exception):
    pass


class TermParser:
    """Recursive-descent parser for Tamarin's pretty-printed terms."""

    TOKEN = re.compile(r"""
        \s*(?:
          (?P<str>'[^']*')
        | (?P<op>⊕|\+\+|%\+|\^|\*|\+)
        | (?P<punct>[(),<>\[\]])
        | (?P<id>[~$%#!]?[A-Za-z_][A-Za-z0-9_]*(?:\.[0-9]+)?|%?[0-9]+)
        )""", re.X)

    def __init__(self, text, conc_re):
        self.toks = []
        pos = 0
        text = text.strip()
        while pos < len(text):
            m = self.TOKEN.match(text, pos)
            if not m or m.end() == pos:
                if text[pos].isspace():
                    pos += 1
                    continue
                raise ParseError(f"cannot tokenize at: {text[pos:pos+30]!r}")
            kind = m.lastgroup
            self.toks.append((kind, m.group(kind)))
            pos = m.end()
        self.i = 0
        self.conc_re = conc_re

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self, val=None):
        tok = self.peek()
        if val is not None and tok[1] != val:
            raise ParseError(f"expected {val!r}, got {tok!r}")
        self.i += 1
        return tok

    # precedence climbing for infix operators
    PREC = {'xor': 1, 'union': 2, 'natplus': 2, 'mult': 3, 'exp': 4}

    def term(self, min_prec=0):
        left = self.atom()
        while True:
            kind, val = self.peek()
            if kind != 'op':
                break
            f = INFIX[val]
            p = self.PREC[f]
            if p < min_prec:
                break
            self.take()
            right = self.term(p + 1 if f != 'exp' else p)
            left = App(f, (left, right))
        return left

    def atom(self):
        kind, val = self.peek()
        if kind == 'str':
            self.take()
            return Name(val.strip("'"), 'pub')
        if val == '<':
            self.take('<')
            items = [self.term()]
            while self.peek()[1] == ',':
                self.take(',')
                items.append(self.term())
            self.take('>')
            t = items[-1]
            for x in reversed(items[:-1]):
                t = App('pair', (x, t))
            return t
        if val == '(':
            self.take('(')
            t = self.term()
            self.take(')')
            return t
        if kind == 'id':
            self.take()
            if self.peek()[1] == '(':
                self.take('(')
                args = []
                if self.peek()[1] != ')':
                    args.append(self.term())
                    while self.peek()[1] == ',':
                        self.take(',')
                        args.append(self.term())
                self.take(')')
                return App(val, tuple(args))
            if val[0] == '~':
                return Var(val[1:], 'fresh')
            if val[0] == '$':
                return Var(val[1:], 'pub')
            if val[0] == '%':
                return Var(val[1:], 'nat')
            if val[0] == '#':
                return Var(val[1:], 'temporal')
            if val[0].isdigit():
                return Name(val, 'pub')
            if val in THEORY_HEADS or val in ('true', 'false'):
                return App(val, ())
            return Var(val, 'msg')
        raise ParseError(f"unexpected token {val!r}")


def split_top(s, sep=','):
    """Split s on sep at bracket depth 0."""
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in '([<':
            depth += 1
        elif ch in ')]>':
            depth -= 1
        if ch == sep and depth == 0:
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
    if ''.join(cur).strip():
        out.append(''.join(cur))
    return out


@dataclass
class Fact:
    name: str
    args: tuple
    persistent: bool


@dataclass
class Rule:
    name: str
    prem: list
    act: list
    concl: list


def parse_facts(txt, conc_re):
    txt = txt.strip()
    if not txt:
        return []
    facts = []
    for chunk in split_top(txt):
        chunk = chunk.strip()
        if not chunk:
            continue
        m = re.match(r'^(!?)([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$', chunk, re.S)
        if not m:
            # restriction-like action facts such as  _restrict(...)  or  x = y
            continue
        persistent, name, body = m.group(1) == '!', m.group(2), m.group(3)
        args = tuple(TermParser(a, conc_re).term() for a in split_top(body)) if body.strip() else ()
        facts.append(Fact(name, args, persistent))
    return facts


RULE_RE = re.compile(
    r'^rule \(modulo E\) ([A-Za-z0-9_]+)(?:\[[^\]]*\])?:\s*\n(.*?)(?=\n\s*/\*|\n\s*\n(?:rule|lemma|restriction|end))',
    re.S | re.M)


def extract_bracket(s, start):
    """Return (content, end_index) of the [...] block starting at s[start]=='['."""
    assert s[start] == '['
    depth = 0
    for i in range(start, len(s)):
        if s[i] in '[(<':
            depth += 1
        elif s[i] in '])>':
            depth -= 1
            if depth == 0:
                return s[start + 1:i], i + 1
    raise ParseError('unbalanced brackets')


def parse_rule_body(body, conc_re):
    body = body.strip()
    i = body.index('[')
    prem, j = extract_bracket(body, i)
    rest = body[j:].lstrip()
    acts = ''
    if rest.startswith('--['):
        k = rest.index('[')
        acts, k2 = extract_bracket(rest, k)
        rest = rest[k2:].lstrip()
        assert rest.startswith('->'), rest[:20]
        rest = rest[2:].lstrip()
    else:
        assert rest.startswith('-->'), rest[:20]
        rest = rest[3:].lstrip()
    concl, _ = extract_bracket(rest, rest.index('['))
    return (parse_facts(prem, conc_re), parse_facts(acts, conc_re), parse_facts(concl, conc_re))


LEMMA_RE = re.compile(r'^(?:lemma|restriction) ([A-Za-z0-9_]+)(?:\s*\[(?:[^\[\]]|\[[^\]]*\])*\])?:\s*\n(.*?)(?=^/\*|^by |^lemma |^end|^restriction )',
                      re.S | re.M)
ATOM_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\(\s*((?:[^()]|\((?:[^()]|\([^()]*\))*\))*?)\s*\)\s*@')


class SlotClasses:
    """Union-find over action-fact argument slots (fact name, index) that some
    lemma relates through a shared variable or an explicit equality."""

    def __init__(self):
        self.parent = {}
        self.lemma_terms = {}   # slot -> list of non-variable lemma terms at that slot

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb

    def cls(self, slot):
        return self.find(slot)


def analyse_lemmas(txt, conc_re):
    sc = SlotClasses()
    for m in LEMMA_RE.finditer(txt):
        body = m.group(2)
        body = re.split(r'/\*', body)[0]
        var_slots = {}
        for am in ATOM_RE.finditer(body):
            fact, args = am.group(1), am.group(2)
            if fact in ('K', 'KU', 'KD'):
                continue
            for i, a in enumerate(split_top(args)):
                a = a.strip()
                slot = (fact, i)
                sc.find(slot)
                if re.fullmatch(r'[~$]?[A-Za-z_][A-Za-z0-9_.]*', a):
                    var_slots.setdefault(a.lstrip('~$'), []).append(slot)
                else:
                    try:
                        sc.lemma_terms.setdefault(slot, []).append(TermParser(a, conc_re).term())
                    except Exception:  # noqa: BLE001
                        pass
        # explicit equalities between variables:  x = y
        for em in re.finditer(r'\(?([A-Za-z_][A-Za-z0-9_.]*)\s*=\s*([A-Za-z_][A-Za-z0-9_.]*)\)?', body):
            a, b = em.group(1), em.group(2)
            if a in var_slots and b in var_slots:
                sc.union(var_slots[a][0], var_slots[b][0])
        for slots in var_slots.values():
            for x in slots[1:]:
                sc.union(slots[0], x)
    return sc


def fresh_vars(t, acc):
    if isinstance(t, Var) and t.sort == 'fresh':
        acc.add(t.name)
    elif isinstance(t, App):
        for a in t.args:
            fresh_vars(a, acc)
    return acc


def annotate_origins(rules):
    """Fresh-origin analysis: each fresh variable is either generated by a Fr
    premise of its rule, received from the network (any origin), or carried by a
    state fact from the rules producing that fact (dataflow fixpoint)."""
    orig = {}   # (rule, var) -> set of sites, or None for "any"
    for r in rules:
        gen = {a.name for f in r.prem if f.name == 'Fr' for a in f.args if isinstance(a, Var)}
        net, bound_by_fact = set(), set()
        for f in r.prem:
            if f.name in ('In', 'K'):
                for a in f.args:
                    fresh_vars(a, net)
            elif f.name != 'Fr':
                for a in f.args:
                    fresh_vars(a, bound_by_fact)
        net -= bound_by_fact
        for v in gen:
            orig[(r.name, v)] = {(r.name, v)}
        for v in net - gen:
            orig[(r.name, v)] = None
    producers = {}
    for r in rules:
        for f in r.concl:
            if f.name not in NETWORK_FACTS:
                producers.setdefault((f.name, len(f.args)), []).append((r, f))
    changed = True
    while changed:
        changed = False
        for r in rules:
            for f in r.prem:
                if f.name in NETWORK_FACTS or f.name == 'Fr':
                    continue
                for i, a in enumerate(f.args):
                    if not (isinstance(a, Var) and a.sort == 'fresh'):
                        continue
                    key = (r.name, a.name)
                    if key in orig and orig[key] is None:
                        continue
                    acc = set(orig.get(key) or set())
                    anyorig = False
                    for (pr, pf) in producers.get((f.name, len(f.args)), []):
                        b = pf.args[i]
                        if isinstance(b, Var) and b.sort == 'fresh':
                            o = orig.get((pr.name, b.name), 'unknown')
                            if o is None:
                                anyorig = True
                            elif o != 'unknown':
                                acc |= o
                        elif isinstance(b, Var):
                            anyorig = True
                    new = None if anyorig else acc
                    if orig.get(key, 'unset') != new and not (key in orig and orig[key] is not None and new is not None and new <= orig[key]):
                        orig[key] = new
                        changed = True
    def ann(t, rname):
        if isinstance(t, Var) and t.sort == 'fresh':
            o = orig.get((rname, t.name), None)
            return Var(t.name, t.sort, frozenset(o) if o else None)
        if isinstance(t, App):
            return App(t.f, tuple(ann(x, rname) for x in t.args))
        return t
    out = []
    for r in rules:
        def af(fs):
            return [Fact(f.name, tuple(ann(a, r.name) for a in f.args), f.persistent) for f in fs]
        out.append(Rule(r.name, af(r.prem), af(r.act), af(r.concl)))
    return out


def tamarin_text(path, tamarin_output=None):
    if tamarin_output:
        return open(tamarin_output, encoding='utf-8').read()
    return subprocess.run(['tamarin-prover', '--derivcheck-timeout=0', path],
                          capture_output=True, text=True).stdout


def load_theory(path, tamarin_output=None, conc_re=None, want_slots=False, txt=None):
    if txt is None:
        txt = tamarin_text(path, tamarin_output)
    rules = []
    for m in RULE_RE.finditer(txt):
        name, body = m.group(1), m.group(2)
        try:
            prem, act, concl = parse_rule_body(body, conc_re)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] could not parse rule {name}: {e}", file=sys.stderr)
            continue
        rules.append(Rule(name, prem, act, concl))
    expected = len(re.findall(r'^rule \(modulo E\) ', txt, re.M))
    if expected != len(rules):
        print(f"ERROR: Tamarin printed {expected} rules but only {len(rules)} were parsed; "
              f"the check would be unsound", file=sys.stderr)
        sys.exit(3)
    rules = annotate_origins(rules)
    if want_slots:
        return rules, analyse_lemmas(txt, conc_re)
    return rules


# ---------------------------------------------------------------------------
# Scope of attack equivalence: KU only positively in a counterexample
# ---------------------------------------------------------------------------

STATEMENT_RE = re.compile(r'^(lemma|restriction) ([A-Za-z0-9_]+)(?:\s*\[(?:[^\[\]]|\[[^\]]*\])*\])?:\s*\n'
                          r'\s*(all-traces|exists-trace)?\s*"(.*?)"', re.S | re.M)
QUANT_RE = re.compile(r'[∀∃](?:\s+[#~$]?[A-Za-z_]\w*(?:\.\d+)?)+\.(?=\s)')


def parse_formula(s):
    """Tree of a trace formula as Tamarin prints it: ('atom', text), ('not', f),
    ('and' | 'or', [f, ...]) or ('imp', f, g). Quantifiers do not change polarity and are dropped."""
    pos = 0

    def peek():
        nonlocal pos
        while pos < len(s) and s[pos].isspace():
            pos += 1
        return s[pos] if pos < len(s) else ''

    def imp():
        nonlocal pos
        a = nary('or', '∨', conj)
        if peek() == '⇒':
            pos += 1
            return ('imp', a, imp())
        return a

    def conj():
        return nary('and', '∧', unary)

    def nary(op, sym, sub):
        nonlocal pos
        xs = [sub()]
        while peek() == sym:
            pos += 1
            xs.append(sub())
        return xs[0] if len(xs) == 1 else (op, xs)

    def unary():
        nonlocal pos
        c = peek()
        if c == '¬':
            pos += 1
            return ('not', unary())
        if c in ('∀', '∃'):
            m = QUANT_RE.match(s, pos)
            if not m:
                raise ParseError(f'quantifier at {s[pos:pos + 30]!r}')
            pos = m.end()
            return imp()
        start, depth = pos, 0
        if c == '(':
            # a parenthesised formula, unless the parenthesis opens a term, as in (x++z) = y
            try:
                pos += 1
                f = imp()
                if peek() == ')':
                    pos += 1
                    if peek() in ('', ')', '∧', '∨', '⇒'):
                        return f
            except ParseError:
                pass
            pos = start
        while pos < len(s):
            ch = s[pos]
            if ch == '(':
                depth += 1
            elif ch == ')':
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and ch in '∧∨⇒':
                break
            pos += 1
        if not s[start:pos].strip():
            raise ParseError(f'empty atom at {s[start:start + 30]!r}')
        return ('atom', s[start:pos].strip())

    f = imp()
    if peek():
        raise ParseError(f'unexpected {s[pos:pos + 30]!r}')
    return f


def ku_polarities(f, p=1):
    if f[0] == 'atom':
        return [p] if re.match(r'!?KU\(', f[1]) else []
    if f[0] == 'not':
        return ku_polarities(f[1], -p)
    if f[0] == 'imp':
        return ku_polarities(f[1], -p) + ku_polarities(f[2], p)
    return [q for g in f[1] for q in ku_polarities(g, p)]


def knowledge_scope(txt):
    """(checked, outside, unparsed): lemmas and restrictions with KU in a negative position of
    a counterexample, which the attack-equivalence corollary does not cover. A counterexample
    contains an all-traces lemma negated, an exists-trace lemma and every restriction as stated."""
    checked, outside, unparsed = 0, [], []
    for m in STATEMENT_RE.finditer(txt):
        what, name, kind, body = m.groups()
        try:
            pols = ku_polarities(parse_formula(body))
        except ParseError:
            unparsed.append(name)
            continue
        checked += 1
        sign = -1 if what == 'lemma' and kind != 'exists-trace' else 1
        if any(q * sign < 0 for q in pols):
            outside.append(name)
    return checked, outside, unparsed


# ---------------------------------------------------------------------------
# Encodings
# ---------------------------------------------------------------------------

def is_conc(f, conc_re):
    return f == 'pair' or bool(conc_re.match(f))


def unflat(t, conc_re):
    """Map the flat encoding to right-nested pairs (the homomorphism unflat)."""
    if isinstance(t, App):
        args = tuple(unflat(a, conc_re) for a in t.args)
        if t.f != 'pair' and conc_re.match(t.f) and len(args) >= 2:
            r = args[-1]
            for x in reversed(args[:-1]):
                r = App('pair', (x, r))
            return r
        return App(t.f, args)
    return t


def contains_conc(t, conc_re):
    if isinstance(t, App):
        return is_conc(t.f, conc_re) or any(contains_conc(a, conc_re) for a in t.args)
    return False


# ---------------------------------------------------------------------------
# Unification (syntactic, sorted)
# ---------------------------------------------------------------------------

def walk(t, s):
    while isinstance(t, Var) and t in s:
        t = s[t]
    return t


def occurs(v, t, s):
    t = walk(t, s)
    if t == v:
        return True
    if isinstance(t, App):
        return any(occurs(v, a, s) for a in t.args)
    return False


def sort_ok(v, t, s):
    """Can variable v of its sort be bound to term t?"""
    t = walk(t, s)
    if v.sort == 'msg':
        return True
    if v.sort == 'fresh':
        if not (isinstance(t, (Var, Name)) and t.sort == 'fresh'):
            return False
        if isinstance(t, Var) and v.orig is not None and t.orig is not None:
            return bool(v.orig & t.orig)
        return True
    if v.sort == 'pub':
        return (isinstance(t, Var) and t.sort == 'pub') or (isinstance(t, Name) and t.sort == 'pub')
    if v.sort == 'theory':
        # abstraction of an AC/XOR/DH-headed subterm: never a tuple or a
        # term with a different free head
        if isinstance(t, Var):
            return t.sort in ('msg', 'theory')
        return False
    if v.sort == 'nat':
        return isinstance(t, Var) and t.sort == 'nat'
    return True


def bind(v, t, s):
    if not sort_ok(v, t, s):
        return None
    if isinstance(t, Var) and t.sort != 'msg' and v.sort == 'msg':
        # prefer binding the more general variable
        pass
    if occurs(v, t, s):
        return None
    s2 = dict(s)
    s2[v] = t
    return s2


SORT_ORDER = {'msg': 0, 'theory': 1, 'pub': 2, 'fresh': 2, 'nat': 2, 'temporal': 3}


def bind_first(x, y):
    """Should variable x be bound to variable y? (bind the more general sort)"""
    return SORT_ORDER.get(x.sort, 2) <= SORT_ORDER.get(y.sort, 2)


def unify(a, b, s=None):
    s = {} if s is None else s
    stack = [(a, b)]
    while stack:
        x, y = stack.pop()
        x, y = walk(x, s), walk(y, s)
        if x == y:
            continue
        if isinstance(x, Var) and isinstance(y, Var):
            # bind the variable whose sort is more general
            if bind_first(x, y):
                s2 = bind(x, y, s)
            else:
                s2 = bind(y, x, s)
            if s2 is None:
                return None
            s = s2
            continue
        if isinstance(x, Var):
            s = bind(x, y, s)
            if s is None:
                return None
            continue
        if isinstance(y, Var):
            s = bind(y, x, s)
            if s is None:
                return None
            continue
        if isinstance(x, Name) or isinstance(y, Name):
            return None  # distinct names / name vs composite
        if x.f != y.f or len(x.args) != len(y.args):
            return None
        stack.extend(zip(x.args, y.args))
    return s


def resolve(t, s):
    t = walk(t, s)
    if isinstance(t, App):
        return App(t.f, tuple(resolve(a, s) for a in t.args))
    return t


def canonical(t):
    """Rename variables in order of first occurrence (for variant checks)."""
    m = {}

    def go(x):
        if isinstance(x, Var):
            if x not in m:
                m[x] = Var(f"v{len(m)}", x.sort, x.orig)
            return m[x]
        if isinstance(x, App):
            return App(x.f, tuple(go(a) for a in x.args))
        return x
    return go(t)


def rename(t, suffix):
    if isinstance(t, Var):
        return Var(t.name + suffix, t.sort, t.orig)
    if isinstance(t, App):
        return App(t.f, tuple(rename(a, suffix) for a in t.args))
    return t


# ---------------------------------------------------------------------------
# Opaque sub-message patterns
# ---------------------------------------------------------------------------

def abstract_theory(t, counter, unchecked, conc_re, where):
    """Replace AC/XOR/DH-headed subterms by fresh 'theory' variables."""
    if isinstance(t, App):
        if t.f in THEORY_HEADS and t.args:
            if contains_conc(t, conc_re):
                unchecked.append((where, repr(t)))
            counter[0] += 1
            return Var(f"th{counter[0]}", 'theory')
        return App(t.f, tuple(abstract_theory(a, counter, unchecked, conc_re, where) for a in t.args))
    return t


def opaque_subterms(t, conc_re):
    out = []
    if isinstance(t, App):
        if not is_conc(t.f, conc_re) and t.args:
            out.append(t)
        for a in t.args:
            out.extend(opaque_subterms(a, conc_re))
    return out


def slot_head(slots, fact, i):
    if slots is None:
        return 'act'
    c = slots.cls((fact, i))
    return 'act_' + re.sub(r'[^A-Za-z0-9_]', '_', f"{c[0]}_{c[1]}")


def rule_opaque_terms(rule, conc_re, counter, unchecked, slots=None):
    """Opaque terms of a rule (flat encoding), with their kinds."""
    terms = []
    for kind, facts in (('prem', rule.prem), ('act', rule.act), ('concl', rule.concl)):
        for fct in facts:
            if fct.name == 'Fr':
                continue
            args = tuple(abstract_theory(a, counter, unchecked, conc_re, f"{rule.name}:{fct.name}")
                         for a in fct.args)
            if fct.name in NETWORK_FACTS:
                for a in args:
                    terms.extend((kind, x) for x in opaque_subterms(a, conc_re))
            elif kind == 'act':
                for i, a in enumerate(args):
                    terms.append((kind, App(slot_head(slots, fct.name, i), (a,))))
                    terms.extend((kind, x) for x in opaque_subterms(a, conc_re))
            else:
                terms.append((kind, App('fact_' + fct.name, args)))
                for a in args:
                    terms.extend((kind, x) for x in opaque_subterms(a, conc_re))
    # de-duplicate
    seen, out = set(), []
    for k, x in terms:
        key = (k, repr(x))
        if key not in seen:
            seen.add(key)
            out.append((k, x))
    return out


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------

RELEVANT = {('concl', 'prem'), ('prem', 'concl'), ('concl', 'concl'), ('act', 'act')}


def relevant(k1, k2):
    """Only pairs that the constraint-solving procedure can unify matter: a produced
    term (output / produced fact) against a consumed one (input / consumed fact),
    two produced terms, or two action-fact arguments (Theorem 2, proof)."""
    return (k1, k2) in RELEVANT


def same_up_to_renaming(a, b):
    return repr(canonical(a)) == repr(canonical(b))


def check_pair(s, t, conc_re):
    """Return None if (s,t) is fine, else a witness description."""
    us, ut = unflat(s, conc_re), unflat(t, conc_re)
    sp = unify(us, ut)
    if sp is None:
        return None
    sv = unify(s, t)
    if sv is None:
        return {'reason': 'pair-unifiable but not flat-unifiable',
                'pair_instance': repr(resolve(us, sp))}
    lifted = resolve(unflat(resolve(s, sv), conc_re), {})
    target = resolve(us, sp)
    if not same_up_to_renaming(lifted, target):
        return {'reason': 'pair mgu strictly more general than flat mgu',
                'pair_instance': repr(target), 'flat_instance': repr(resolve(s, sv))}
    return None


def family(name):
    """Completion instances are named <rule>_conf<k>[_conf<j>...]."""
    return re.sub(r'(_conf\d+)+$', '', name)


def covered(r1, s, r2, t, pool, conc_re):
    """Is the confusion (s in r1, t in r2) covered by a completion instance of r1
    (or of r2) that performs the same pair match in the flat model?"""
    us, ut = unflat(rename(s, '_a'), conc_re), unflat(rename(t, '_b'), conc_re)
    sp = unify(us, ut)
    target = canonical(resolve(us, sp))
    for (rn, side_other) in ((r1, rename(t, '_b')), (r2, rename(s, '_a'))):
        for (rx, _, sx) in pool:
            if rx == rn or family(rx) != family(rn) or rx == 'lemma':
                continue
            sx1 = rename(sx, '_c')
            sv = unify(sx1, side_other)
            if sv is None:
                continue
            inst = canonical(unflat(resolve(sx1, sv), conc_re))
            if repr(inst) == repr(target) or unify(inst, target) is not None:
                return rx
    return None


ENGINE = 'flow'          # 'flow' (scf_flow.py)
THEORY_MODE = 'auto'     # abstraction of AC/XOR/DH subterms in the flow engine


def run(rules, conc_re, rounds, max_pairs, slots=None):
    """Entry point of the three front ends. Dispatches on ENGINE."""
    if ENGINE == 'flow':
        import scf_flow
        return scf_flow.run_flow(rules, conc_re, slots, THEORY_MODE)
    return run_pool(rules, conc_re, rounds, max_pairs, slots)


def run_pool(rules, conc_re, rounds, max_pairs, slots=None):
    counter, unchecked = [0], []
    base = []  # (rule, kind, term)
    for r in rules:
        for kind, t in rule_opaque_terms(r, conc_re, counter, unchecked, slots):
            base.append((r.name, kind, t))
    # non-variable terms written in lemmas are patterns too (e.g. Running(A,B,<m,k>))
    if slots is not None:
        for slot, terms in slots.lemma_terms.items():
            for t in terms:
                base.append(('lemma', 'act', App(slot_head(slots, *slot), (t,))))
    pool = list(base)
    seen = {(rn, repr(canonical(t))) for rn, _, t in pool}
    confusions = []
    reported = set()
    checked = 0
    for rnd in range(rounds + 1):
        new = []
        for (r1, k1, s), (r2, k2, t) in itertools.combinations_with_replacement(pool, 2):
            if not relevant(k1, k2):
                continue
            checked += 1
            if checked > max_pairs:
                break
            s1, t1 = rename(s, '_a'), rename(t, '_b')
            w = check_pair(s1, t1, conc_re)
            if w is not None:
                key = tuple(sorted([(r1, repr(canonical(s))), (r2, repr(canonical(t)))]))
                if key not in reported:
                    reported.add(key)
                    cov = covered(r1, s, r2, t, pool, conc_re)
                    confusions.append({'rule1': r1, 'term1': repr(s), 'rule2': r2,
                                       'term2': repr(t), 'covered_by': cov, **w})
                continue
            if rnd < rounds:
                mu = unify(s1, t1)
                if mu:
                    for (rn, kk, tt) in ((r1, k1, resolve(s1, mu)), (r2, k2, resolve(t1, mu))):
                        key = (rn, repr(canonical(tt)))
                        if key not in seen:
                            seen.add(key)
                            new.append((rn, kk, canonical(tt)))
        if not new:
            break
        pool.extend(new)
    return {'opaque_patterns': len(base), 'pool': len(pool), 'pairs_checked': checked,
            'confusions': confusions, 'unchecked_theory_terms': unchecked,
            'saturated': checked <= max_pairs}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('theory')
    ap.add_argument('--engine', choices=('flow', 'pool'), default='flow')
    ap.add_argument('--conc', default=r'^func\d+$')
    ap.add_argument('--theory', dest='mode', choices=('auto', 'optimistic', 'conservative'), default='auto',
                    help='flow engine: abstraction of AC/XOR/DH subterms')
    ap.add_argument('--no-shapes', action='store_true',
                    help='flow engine: do not use the shapes of variables bound by state facts')
    ap.add_argument('--rounds', type=int, default=1, help='pool engine only')
    ap.add_argument('--max-pairs', type=int, default=2_000_000, help='pool engine only')
    ap.add_argument('--json')
    ap.add_argument('--tamarin-output')
    a = ap.parse_args()
    if a.engine == 'flow':
        import scf_flow
        sys.exit(scf_flow.check_tamarin(a.theory, a.conc, a.mode, a.json, a.tamarin_output, a.no_shapes))
    if a.conc == 'auto':
        sys.exit("--conc auto needs the flow engine")
    conc_re = re.compile(a.conc)
    txt = tamarin_text(a.theory, a.tamarin_output)
    rules, slots = load_theory(a.theory, conc_re=conc_re, want_slots=True, txt=txt)
    if not rules:
        print("ERROR: no rules could be parsed; refusing to report a result", file=sys.stderr)
        sys.exit(2)
    print("NOTE: pool engine (bounded saturation). It can certify a model that has a confusion; "
          "use the default engine for a certificate.")
    res = run_pool(rules, conc_re, a.rounds, a.max_pairs, slots)
    res['theory'] = a.theory
    res['rules'] = [r.name for r in rules]
    print(f"theory: {a.theory}")
    print(f"rules parsed: {len(rules)}; opaque patterns: {res['opaque_patterns']}; "
          f"pool after saturation: {res['pool']}; pairs checked: {res['pairs_checked']}")
    if res['unchecked_theory_terms']:
        print(f"WARNING: {len(res['unchecked_theory_terms'])} AC/XOR/DH subterms contain "
              f"concatenation and were abstracted:")
        for w, t in res['unchecked_theory_terms'][:10]:
            print(f"   {w}: {t}")
    checked, outside, unparsed = knowledge_scope(txt)
    res['knowledge_scope'] = {'checked': checked, 'outside': outside, 'unparsed': unparsed}
    print(f"lemmas and restrictions: {checked} checked for KU polarity, {len(outside)} not knowledge-positive"
          + (f", {len(unparsed)} not parsed" if unparsed else ''))
    for n in outside:
        print(f"   not knowledge-positive (KU negative in a counterexample): {n}")
    for n in unparsed:
        print(f"   not parsed, so not covered: {n}")
    scope = "on knowledge-positive properties" + (", which excludes the lemmas listed above" if outside or unparsed else '')
    open_c = [c for c in res['confusions'] if not c['covered_by']]
    cov_c = [c for c in res['confusions'] if c['covered_by']]
    res['uncovered'] = len(open_c)
    if not res['confusions']:
        print(f"RESULT: structure-confusion free (SCF) -- flat and pair models are attack-equivalent {scope}")
    elif not open_c:
        print(f"RESULT: SCF up to completion -- all {len(cov_c)} confusion(s) are covered by "
              f"confusion instances; flat and pair models are attack-equivalent {scope}")
    else:
        print(f"RESULT: {len(open_c)} uncovered structure confusion(s) "
              f"(+{len(cov_c)} covered) -- the flat model may miss attacks:")
        roots = {}
        for c in open_c:
            roots.setdefault((family(c['rule1']), family(c['rule2'])), c)
        for c in roots.values():
            print(f" - [{c['rule1']}] {c['term1']}\n   [{c['rule2']}] {c['term2']}\n"
                  f"   {c['reason']}; pair instance: {c['pair_instance']}")
    if a.json:
        json.dump(res, open(a.json, 'w'), indent=1)
    sys.exit(1 if res['uncovered'] else 0)


if __name__ == '__main__':
    main()
