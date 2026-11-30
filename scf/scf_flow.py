#!/usr/bin/env python3
"""Flow-closure engine for the structure-confusion-freeness (SCF) check.

The pool engine of scf_check.py closes a set of opaque patterns under the mgu of a relevant pair but
applies the mgu only to the two unified terms. A confusion that appears on another term of the same
rule (a "sibling" that shares the bound variable) is missed, and so is a confusion between a term that a
lemma hands to K and a produced term.

This engine computes a finite may-unify closure instead.

  * Every rule variable is one node (all sessions of a rule are merged).
  * Seeds: pairs of pattern terms that an execution can force to be equal:
      - a consumed state fact and a produced state fact with the same name;
      - an opaque subterm of any fact (premise, action, conclusion) and an opaque subterm of a
        conclusion with the same head (a term can only be forced equal to one that some rule created);
      - two action-fact arguments that a lemma or restriction relates, and the lemma's own terms.
  * Closure: two related opaque terms with the same head relate their arguments; two related tuples of
    the same symbol relate their components; a variable related to a and to b relates a and b.
  * A confusion is a related pair of tuples whose pair images unify but whose symbols differ
    (other arity, or native pair against funcN).

The term universe is the finite set of pattern subterms, so the closure terminates and there is no round
bound. "No confusion" is the hypothesis of the lifting theorem (Theorem "pair attacks lift") for the
free constructor-destructor part of the theory. Terms headed by AC, XOR or DH symbols are abstracted:
see --theory.

Used as a module, run_flow() returns the same dictionary as scf_check.run(), so the three front ends
(scf_check.py, npa_scf.py, pv_scf.py) share it. As a script it checks a Tamarin theory:

  scf_flow.py THEORY.spthy [--tamarin-output FILE] [--conc REGEX|auto] [--theory auto|optimistic|conservative]
"""
import argparse
import collections
import json
import re
import sys

import scf_check as S

# kinds of pool entries, and which pairs of kinds are seeds
#   prem / act / concl : opaque message subterm of a premise / action / conclusion
#   fprem / fconcl     : a whole state fact, consumed / produced
#   slot               : an action-fact argument (of a rule or written in a lemma), wrapped by its slot class
SEED_KINDS = {('prem', 'concl'), ('concl', 'prem'), ('concl', 'concl'), ('act', 'concl'), ('concl', 'act'),
              ('fprem', 'fconcl'), ('fconcl', 'fprem'), ('slot', 'slot')}

# AC / XOR / DH heads whose instances can be equal to a term with another head ("collapse")
NEVER_COLLAPSE = {'union', 'natplus'}

# Rewrite rules of the theory, filled by the front end (parse_equations for Tamarin):
REDUCIBLE = {}        # head d -> [(d(l1..ln), r)]   destructors and other user equations
PROJECTIONS = set()   # heads of the projections of concatenation symbols (fst, snd, getK funcN)


def exposed_ok(e):
    """Does the subterm e under an AC/XOR/DH symbol take part in the links? Front ends may replace
    this (npa_scf.py: every term that is not a constant)."""
    return not isinstance(e, S.Name) and not (isinstance(e, S.Var) and e.sort != 'msg')


def is_net(fct):
    """In, Out, K, KU, KD carry messages; a persistent fact that happens to be called K does not."""
    return fct.name in S.NETWORK_FACTS and not fct.persistent


# ---------------------------------------------------------------------------
# Abstraction of terms headed by an equational symbol
# ---------------------------------------------------------------------------

def flatten_head(t, head):
    if isinstance(t, S.App) and t.f == head:
        out = []
        for a in t.args:
            out.extend(flatten_head(a, head))
        return out
    return [t]


# --- shapes of variables that are bound by state facts ------------------------
#
# A message variable that occurs in a state-fact premise can only take the values that the producers
# of that fact put there. heads[(rule, var)] is the set of possible head tokens of its value, or
# absent if the variable is not bound by a state fact (then anything is possible).
ANY = '*'
ATOM_TOKENS = {'~', '$', '%'}


class Shapes:
    def __init__(self, rules=(), conc_re=None):
        self.conc_re = conc_re
        self.h = {}
        if rules:
            self.infer(rules)

    def of_var(self, rule, v):
        if v.sort == 'fresh':
            return {'~'}
        if v.sort == 'pub':
            return {'$'}
        if v.sort == 'nat':
            return {'%'}
        if v.sort != 'msg':
            return {ANY}
        return self.h.get((rule, v.name), {ANY})

    def of_tagged(self, v, suffix=0):
        """Head tokens of a variable whose name is  x@Rule ; suffix = length of the S.rename suffix."""
        name = v.name[:len(v.name) - suffix] if suffix else v.name
        if '@' not in name:
            return {ANY}
        base, rule = name.split('@', 1)
        return self.of_var(rule, S.Var(base, v.sort))

    def token(self, t, rule):
        """Possible head tokens of the instances of the pattern t of the given rule."""
        if isinstance(t, S.Name):
            return {'$'} if t.sort == 'pub' else {'~'}
        if isinstance(t, S.Var):
            return self.of_var(rule, t)
        if S.is_conc(t.f, self.conc_re) and len(t.args) >= 2:
            return {'<>'}
        if t.f in S.THEORY_HEADS and t.args:
            return {ANY} if may_collapse(t, self, rule) else {t.f}
        if t.f in REDUCIBLE or t.f in PROJECTIONS:
            return {ANY}
        return {t.f}

    def rigid_var(self, rule, v, forbidden):
        hs = self.of_var(rule, v)
        return ANY not in hs and not (hs & forbidden)

    def paths(self, t, path, out):
        if isinstance(t, S.Var):
            if t.sort == 'msg':
                out.append((t.name, list(path)))
        elif isinstance(t, S.App):
            if (t.f in S.THEORY_HEADS and t.args) or t.f in REDUCIBLE or t.f in PROJECTIONS:
                for a in t.args:
                    self.paths(a, path + [None], out)      # no information under an equational symbol
            else:
                for k, a in enumerate(t.args):
                    self.paths(a, path + [(t.f, len(t.args), k)], out)
        return out

    def values(self, u, path, rule):
        """Head tokens of the subterm at `path` of the instances of the producer pattern u."""
        for step in path:
            if step is None:
                return {ANY}
            f, n, k = step
            if isinstance(u, S.Var):
                hs = self.of_var(rule, u)
                return set() if hs <= ATOM_TOKENS else {ANY}
            if isinstance(u, S.Name):
                return set()
            if (u.f in S.THEORY_HEADS and u.args) or u.f in REDUCIBLE or u.f in PROJECTIONS:
                return {ANY}
            if u.f == f and len(u.args) == n:
                u = u.args[k]
                continue
            if S.is_conc(u.f, self.conc_re) and S.is_conc(f, self.conc_re):
                return {ANY}                                # tuples of different shape: pairs re-associate
            return set()
        return self.token(u, rule)

    def infer(self, rules):
        producers = collections.defaultdict(list)
        for r in rules:
            for f in r.concl:
                if f.name != 'Fr' and not is_net(f):
                    producers[(f.name, len(f.args))].append((r.name, f.args))
        occ = collections.defaultdict(list)                 # (rule, var) -> [(fact key, arg index, path)]
        for r in rules:
            for f in r.prem:
                if f.name == 'Fr' or is_net(f):
                    continue
                for i, a in enumerate(f.args):
                    for name, path in self.paths(a, [], []):
                        occ[(r.name, name)].append(((f.name, len(f.args)), i, path))
        for key in occ:
            self.h[key] = set()
        changed = True
        while changed:
            changed = False
            for key, occs in occ.items():
                new = None
                for fkey, i, path in occs:
                    vals = set()
                    for prule, pargs in producers.get(fkey, ()):
                        vals |= self.values(pargs[i], path, prule)
                    if ANY in vals:
                        continue                            # this occurrence gives no information
                    new = vals if new is None else (new & vals)
                if new is None:
                    new = {ANY}
                if new != self.h[key]:
                    self.h[key] = new               # monotone: the sets only grow ({ANY} is the top)
                    changed = True


def atomic(t, shapes=None, rule=None):
    if isinstance(t, S.Name):
        return True
    if isinstance(t, S.Var):
        if t.sort not in ('msg', 'theory'):
            return True
        return shapes is not None and t.sort == 'msg' and shapes.of_var(rule, t) <= ATOM_TOKENS
    return False


XOR_HEADS = frozenset({'xor', 'zero'})
MULT_HEADS = frozenset({'mult', 'inv', 'one', 'DH_neutral'})


def rigid(t, forbidden, shapes=None, rule=None):
    """Every instance of t is, in normal form, a term whose head is not in `forbidden`: it is an atom
    of the surrounding sum (forbidden = XOR_HEADS) or product (MULT_HEADS)."""
    if isinstance(t, S.Name):
        return True
    if isinstance(t, S.Var):
        if t.sort not in ('msg', 'theory'):
            return True
        return shapes is not None and t.sort == 'msg' and shapes.rigid_var(rule, t, forbidden)
    if t.f in S.THEORY_HEADS:
        return bool(t.args) and t.f not in forbidden and not may_collapse(t, shapes, rule)
    return True


def may_collapse(t, shapes=None, rule=None):
    """Can an instance of the theory-headed term t be equal to a term with a free head (a tuple, an
    encryption, ...)? Conservative: True unless the shape of t excludes it.

    xor: a sum of exactly two summands that are atoms of the sum is a proper sum or zero.
    exp: b^e with an atomic base b is an exponentiation or b itself.
    mult, inv: a product of atoms without inverse stays a product.
    """
    f = t.f
    if f in NEVER_COLLAPSE:
        return False
    if f == 'xor':
        ss = flatten_head(t, 'xor')
        return len(ss) != 2 or not all(rigid(x, XOR_HEADS, shapes, rule) for x in ss)
    if f == 'exp':
        base = t
        while isinstance(base, S.App) and base.f == 'exp':
            base = base.args[0]
        return not atomic(base, shapes, rule)
    if f == 'mult':
        return not all(rigid(x, MULT_HEADS, shapes, rule) for x in flatten_head(t, 'mult'))
    if f == 'inv':
        return not atomic(t.args[0], shapes, rule)
    return True


def theory_sort(t, mode, shapes=None, rule=None):
    """Sort of the variable that abstracts the theory-headed term t. Front ends may replace this
    (npa_scf.py uses the declared result sort of the operator)."""
    if mode == 'optimistic':
        return 'theory'
    if mode == 'conservative':
        return 'msg'
    return 'msg' if may_collapse(t, shapes, rule) else 'theory'


def exposed(t, out):
    """Maximal subterms of the theory-headed term t that are not theory-headed."""
    for a in t.args:
        if isinstance(a, S.App) and a.f in S.THEORY_HEADS:
            exposed(a, out)
        else:
            out.append(a)
    return out


def rename_eq(t, suffix):
    if isinstance(t, S.Var):
        return S.Var(t.name.replace('.', '_') + suffix, t.sort)
    if isinstance(t, S.App):
        return S.App(t.f, tuple(rename_eq(a, suffix) for a in t.args))
    return t


def match_eq(pat, t, sub, rest):
    """Match the equation pattern `pat` (its variables contain '!') against the rule term t: bind
    equation variables in sub; positions that cannot be decided syntactically go to rest."""
    if isinstance(pat, S.Var) and '!' in pat.name:
        if pat not in sub:
            sub[pat] = t
        elif sub[pat] != t:
            rest.append((sub[pat], t))
        return
    if (isinstance(pat, S.App) and isinstance(t, S.App) and pat.f == t.f and len(pat.args) == len(t.args)
            and t.f not in S.THEORY_HEADS):
        for x, y in zip(pat.args, t.args):
            match_eq(x, y, sub, rest)
        return
    if pat != t:
        rest.append((pat, t))


def subst_eq(t, sub):
    if isinstance(t, S.Var):
        return sub.get(t, t)
    if isinstance(t, S.App):
        return S.App(t.f, tuple(subst_eq(a, sub) for a in t.args))
    return t


class Abstraction:
    """Replaces the subterms of a rule that are not constructor terms by variables.

    * A term headed by an AC/XOR/DH symbol becomes a variable; what it can be equal to depends on
      --theory (see theory_sort). The subterms below it are recorded as `exposed`.
    * A term d(t1..tn) headed by a symbol with rewrite rules d(l1..ln) -> r (a destructor such as
      sdec, adec, verify, or any user equation) becomes a variable v, and one narrowing step is
      recorded for each rule: ti ~ li and v ~ r, on a fresh copy of the rule. If no rule applies the
      term is stuck, which is the free reading d(t1..tn); v is related to that too.
    * A projection of a concatenation symbol (fst, snd, getK funcN) applied in a rule is recorded in
      `projections`: the two models then differ in more than the encoding, and nothing is certified.
    """

    def __init__(self, conc_re, mode, shapes=None):
        self.conc_re, self.mode, self.shapes = conc_re, mode, shapes
        self.table = {}            # (rule, repr) -> Var
        self.theory_terms = 0
        self.with_conc = []        # (where, term) theory-headed terms that contain concatenation
        self.collapsing = 0
        self.exposed = []          # (rule, kind, term) subterms under an AC/XOR/DH symbol, and the
                                   # variables that abstract a collapsing term (not yet tagged)
        self.narrow = []           # (rule, kind, [(a, b)], demanded, produced) narrowing steps (untagged)
        self.projections = []      # (where, term)

    def term(self, t, rule, kind, where):
        if not isinstance(t, S.App):
            return t
        key = (rule, repr(t))
        if t.f in S.THEORY_HEADS and t.args:
            if key not in self.table:
                if S.contains_conc(t, self.conc_re):
                    self.with_conc.append((where, repr(t)))
                sort = theory_sort(t, self.mode, self.shapes, rule)
                self.collapsing += sort == 'msg'
                self.theory_terms += 1
                self.table[key] = S.Var(f"th{len(self.table) + 1}", sort)
                if sort == 'msg':
                    self.exposed.append((rule, kind, self.table[key]))
            for e in exposed(t, []):
                self.exposed.append((rule, kind, e))
            return self.table[key]
        if t.f in PROJECTIONS or t.f in REDUCIBLE:
            args = tuple(self.term(a, rule, kind, where) for a in t.args)
            if key not in self.table:
                n = len(self.table) + 1
                v = self.table[key] = S.Var(f"red{n}", 'msg')
                if t.f in PROJECTIONS:
                    self.projections.append((where, repr(t)))
                stuck = S.App(t.f, args)
                seeds, demanded, produced = [(v, stuck)], [], [stuck]
                for j, (l, r) in enumerate(REDUCIBLE.get(t.f, ())):
                    if len(l.args) != len(args):
                        continue
                    l2, r2 = rename_eq(l, f"!{n}.{j}"), rename_eq(r, f"!{n}.{j}")
                    # instantiate the rule with the actual arguments as far as they match syntactically,
                    # so that e.g. the key of sdec(c, k) stays attached to the demanded ciphertext
                    sub, rest = {}, []
                    for x, y in zip(l2.args, args):
                        match_eq(x, y, sub, rest)
                    seeds += [(y, subst_eq(x, sub)) for x, y in rest] + [(v, subst_eq(r2, sub))]
                    demanded += [subst_eq(x, sub) for x, _ in rest]   # what an argument must look like
                    produced.append(subst_eq(r2, sub))                # what the term evaluates to
                self.narrow.append((rule, kind, seeds, demanded, produced))
            return self.table[key]
        return S.App(t.f, tuple(self.term(a, rule, kind, where) for a in t.args))


# ---------------------------------------------------------------------------
# Pool
# ---------------------------------------------------------------------------

def tagvars(t, tag):
    if isinstance(t, S.Var):
        return S.Var(t.name + '@' + tag, t.sort, t.orig)
    if isinstance(t, S.App):
        return S.App(t.f, tuple(tagvars(a, tag) for a in t.args))
    return t


def rule_entries(rule, conc_re, slots, ab):
    """Pool entries (kind, term) of one rule, variables tagged with the rule name."""
    out = []

    def prep(a, kind, where):
        return tagvars(ab.term(a, rule.name, kind, where), rule.name)

    for kind, facts in (('prem', rule.prem), ('act', rule.act), ('concl', rule.concl)):
        for fct in facts:
            if fct.name == 'Fr':
                continue
            where = f"{rule.name}:{fct.name}"
            args = tuple(prep(a, kind, where) for a in fct.args)
            if is_net(fct):
                pass
            elif kind == 'act':
                for i, a in enumerate(args):
                    out.append(('slot', S.App(S.slot_head(slots, fct.name, i), (a,))))
            else:
                out.append(('f' + kind, S.App('fact_' + fct.name, args)))
            for a in args:
                out.extend((kind, x) for x in S.opaque_subterms(a, conc_re))
    seen, uniq = set(), []
    for e in out:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    return uniq


# --- lemmas and restrictions of a Tamarin theory -----------------------------

ATOM_START = re.compile(r'(!?[A-Za-z_][A-Za-z0-9_]*)\(')


def scan_atoms(body):
    """Yield (fact, argument text, start, end) for every action atom F( ... ) @ of a formula."""
    pos = 0
    while True:
        m = ATOM_START.search(body, pos)
        if not m:
            return
        depth, i = 0, m.end() - 1
        while i < len(body):
            if body[i] in '(<':
                depth += 1
            elif body[i] in ')>':
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if i >= len(body):
            return
        rest = body[i + 1:]
        if re.match(r'\s*@', rest):
            yield m.group(1), body[m.end():i], m.start(), i + 1
            pos = i + 1
        else:
            pos = m.end()


def side(text, pos, step):
    """The term next to an '=' sign: scan from pos in direction step up to an unmatched bracket or a
    connective at depth 0."""
    opening, closing = ('(<', ')>') if step > 0 else (')>', '(<')
    i, depth, out = pos if step > 0 else pos - 1, 0, []
    while 0 <= i < len(text):
        c = text[i]
        if c in opening:
            depth += 1
        elif c in closing:
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and c in '∧∨⇒¬".=':
            break
        out.append(c)
        i += step
    return ''.join(out if step > 0 else reversed(out)).strip()


def lemma_entries(txt, conc_re, slots, ab):
    """Pool entries and extra seeds from lemmas and restrictions: every argument of an action atom
    (variables included, so that a lemma variable links the slots it occurs in), the arguments of K
    atoms (intruder goals), and equalities between terms."""
    entries, seeds, problems = [], [], []
    for m in S.LEMMA_RE.finditer(txt):
        name = m.group(1)
        body = re.split(r'/\*', m.group(2))[0]
        tag = 'L:' + name

        def parse(text):
            return tagvars(ab.term(S.TermParser(text, conc_re).term(), tag, 'act', tag), tag)

        spans = []
        for fact, args, a0, a1 in scan_atoms(body):
            spans.append((a0, a1))
            know = fact.lstrip('!') in ('K', 'KU', 'KD')
            for i, a in enumerate(S.split_top(args)):
                try:
                    t = parse(a)
                except Exception as e:  # noqa: BLE001
                    problems.append(f"{name}: cannot parse {a.strip()!r} ({e})")
                    continue
                if know:
                    entries.extend((tag, 'act', x) for x in S.opaque_subterms(t, conc_re))
                else:
                    entries.append((tag, 'slot', S.App(S.slot_head(slots, fact, i), (t,))))
                    entries.extend((tag, 'act', x) for x in S.opaque_subterms(t, conc_re))
        # equalities between terms, outside the atoms
        rest, last = [], 0
        for a0, a1 in spans:
            rest.append(body[last:a0])
            last = a1
        rest.append(body[last:])
        rest = ' '.join(rest)
        rest = S.QUANT_RE.sub(' ', rest)
        for em in re.finditer(r'=', rest):
            lhs, rhs = side(rest, em.start(), -1), side(rest, em.end(), +1)
            if not lhs or not rhs or '#' in lhs or '#' in rhs:
                continue                      # a comparison of timepoints
            try:
                a, b = parse(lhs), parse(rhs)
            except Exception as e:  # noqa: BLE001
                problems.append(f"{name}: cannot parse the equality {lhs!r} = {rhs!r} ({e})")
                continue
            seeds.append((a, b, f"equality in {name}"))
    return entries, seeds, problems


# ---------------------------------------------------------------------------
# The closure
# ---------------------------------------------------------------------------

class Flow:
    def __init__(self, conc_re, shapes=None):
        self.conc_re = conc_re
        self.shapes = shapes or Shapes(conc_re=conc_re)
        self.ids = {}
        self.seen = set()
        self.bind = collections.defaultdict(list)
        self.bindset = collections.defaultdict(set)
        self.queue = collections.deque()
        self.roots = {}            # (a, b) -> why      confusions between two pattern subterms
        self.derived = 0           # confusions that involve a tail built after a root confusion
        self.virtual = set()
        self.punif = {}
        self.processed = 0

    def tid(self, t):
        i = self.ids.get(t)
        if i is None:
            i = self.ids[t] = len(self.ids)
        return i

    def conc(self, t):
        return isinstance(t, S.App) and S.is_conc(t.f, self.conc_re) and len(t.args) >= 2

    def chain(self, t):
        out = []
        while self.conc(t):
            out.extend(t.args[:-1])
            t = t.args[-1]
        out.append(t)
        return out

    def tail(self, elems, like):
        """The tail <e_k, ..., e_m> of a chain as a term (only built after a confusion)."""
        if len(elems) == 1:
            return elems[0]
        if like.f == 'pair':
            t = elems[-1]
            for x in reversed(elems[:-1]):
                t = S.App('pair', (x, t))
        else:
            t = S.App(re.sub(r'\d+$', '', like.f) + str(len(elems)), tuple(elems))
        if t not in self.ids:
            self.virtual.add(t)
        return t

    def token(self, t):
        if isinstance(t, S.Name):
            return '$' if t.sort == 'pub' else '~'
        if S.is_conc(t.f, self.conc_re) and len(t.args) >= 2:
            return '<>'
        return t.f

    def shape_ok(self, s):
        """Is the unifier s compatible with the shapes of the state-bound variables?"""
        classes = collections.defaultdict(set)
        for x in list(s):
            rep = S.walk(x, s)
            if isinstance(rep, S.Var):
                classes[rep] |= {x, rep}
            else:
                hs = self.shapes.of_tagged(x, 2)
                if ANY not in hs and self.token(rep) not in hs:
                    return False
        for members in classes.values():
            common = None
            for x in members:
                hs = self.shapes.of_tagged(x, 2)
                if ANY in hs:
                    continue
                common = set(hs) if common is None else (common & hs)
            if common is not None and not common:
                return False
        return True

    def pair_unifiable(self, a, b):
        k = (self.tid(a), self.tid(b))
        r = self.punif.get(k)
        if r is None:
            ua = S.unflat(S.rename(a, '_a'), self.conc_re)
            ub = S.unflat(S.rename(b, '_b'), self.conc_re)
            s = S.unify(ua, ub)
            r = self.punif[k] = s is not None and self.shape_ok(s)
        return r

    def enqueue(self, a, b, why):
        if a == b:
            return
        ia, ib = self.tid(a), self.tid(b)
        k = (ia, ib) if ia <= ib else (ib, ia)
        if k in self.seen:
            return
        self.seen.add(k)
        self.queue.append((a, b, why))

    def add_bind(self, v, t, why):
        if not S.sort_ok(v, t, {}):
            return
        hs = self.shapes.of_tagged(v)
        if ANY not in hs:
            if isinstance(t, S.Var):
                ht = self.shapes.of_tagged(t)
                if ANY not in ht and not (hs & ht):
                    return                    # two state-bound variables that never hold the same value
            elif self.token(t) not in hs:
                return                        # v never holds a term with this head
        it = self.tid(t)
        if it in self.bindset[v]:
            return
        olds = list(self.bind[v])
        self.bindset[v].add(it)
        self.bind[v].append(t)
        for u in olds:
            self.enqueue(t, u, f"both bound to {v!r}")

    def run(self):
        while self.queue:
            a, b, why = self.queue.popleft()
            self.processed += 1
            va, vb = isinstance(a, S.Var), isinstance(b, S.Var)
            if va:
                self.add_bind(a, b, why)
            if vb:
                self.add_bind(b, a, why)
            if va or vb or isinstance(a, S.Name) or isinstance(b, S.Name):
                continue
            ca, cb = self.conc(a), self.conc(b)
            if ca != cb or not self.pair_unifiable(a, b):
                continue                      # their instances are never equal in the pair model
            if a.f == b.f and len(a.args) == len(b.args):
                for x, y in zip(a.args, b.args):
                    self.enqueue(x, y, why)
                continue
            # two tuples that the pair model can equate but the flat model cannot: different arity,
            # or a native pair against a concatenation symbol
            if a in self.virtual or b in self.virtual:
                self.derived += 1
            else:
                k = (a, b) if self.tid(a) <= self.tid(b) else (b, a)
                self.roots.setdefault(k, why)
            # keep following the pair model, to report the other confusions as well
            A, B = self.chain(a), self.chain(b)
            n = min(len(A), len(B))
            for i in range(n - 1):
                self.enqueue(A[i], B[i], why)
            self.enqueue(self.tail(A[n - 1:], a), self.tail(B[n - 1:], b), why)


def freeze(t):
    """Replace the variables of t by constants (to test whether t is an instance of a pattern)."""
    if isinstance(t, S.Var):
        return S.Name('#' + t.name, 'fresh' if t.sort == 'fresh' else 'pub') if t.sort in ('fresh', 'pub') \
            else S.App('#' + t.name, ())
    if isinstance(t, S.App):
        return S.App(t.f, tuple(freeze(a) for a in t.args))
    return t


def subterms(t, acc):
    acc.add(t)
    if isinstance(t, S.App):
        for a in t.args:
            subterms(a, acc)
    return acc


def run_flow(rules, conc_re, slots=None, theory='auto', lemma_txt=None, links=True, use_shapes=True):
    """Flow closure over the rules. Returns the dictionary that scf_check.run() returns."""
    shapes = Shapes(rules, conc_re) if use_shapes else Shapes(conc_re=conc_re)
    ab = Abstraction(conc_re, theory, shapes)
    pool, owner = [], collections.defaultdict(set)

    def add(rule, kind, t):
        pool.append((rule, kind, t))
        for x in subterms(t, set()):
            owner[x].add(rule)

    for r in rules:
        for kind, t in rule_entries(r, conc_re, slots, ab):
            add(r.name, kind, t)
    extra, problems = [], []
    if lemma_txt is not None:
        entries, extra, problems = lemma_entries(lemma_txt, conc_re, slots, ab)
        for rule, kind, t in entries:
            add(rule, kind, t)
    elif slots is not None:
        for slot, terms in slots.lemma_terms.items():
            for t in terms:
                t = tagvars(ab.term(t, 'L', 'act', 'lemma'), 'L')
                add('lemma', 'slot', S.App(S.slot_head(slots, *slot), (t,)))
                for x in S.opaque_subterms(t, conc_re):
                    add('lemma', 'act', x)
    # subterms under an AC/XOR/DH symbol: their opaque subterms are patterns of the same kind, and
    # E-unification can equate any two of them (ab.exposed can grow while it is processed)
    exposed_terms, i = [], 0
    while i < len(ab.exposed):
        rule, kind, e = ab.exposed[i]
        i += 1
        e = tagvars(ab.term(e, rule, kind, rule), rule)
        exposed_terms.append((rule, e))
        for x in S.opaque_subterms(e, conc_re):
            add(rule, kind, x)
    # one narrowing step for every destructor application
    for rule, kind, nseeds, demanded, produced in ab.narrow:
        for k, ts in (('prem', demanded), (kind, produced)):
            for t in ts:
                for x in S.opaque_subterms(tagvars(t, rule), conc_re):
                    add(rule, k, x)
        for a, b in nseeds:
            extra.append((tagvars(a, rule), tagvars(b, rule), f"rewrite step in {rule}"))
    seen, uniq = set(), []
    for e in pool:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    pool = uniq

    fl = Flow(conc_re, shapes)
    for _, _, t in pool:
        for x in subterms(t, set()):
            fl.tid(x)
    seeds = 0
    by_head = collections.defaultdict(list)
    for e in pool:
        t = e[2]
        by_head[(t.f, len(t.args)) if isinstance(t, S.App) else None].append(e)
    for group in by_head.values():
        for i, (r1, k1, s) in enumerate(group):
            for (r2, k2, t) in group[i:]:
                if (k1, k2) in SEED_KINDS:
                    seeds += 1
                    fl.enqueue(s, t, f"{r1} / {r2}")
    for a, b, why in extra:
        seeds += 1
        for x in subterms(a, set()) | subterms(b, set()):
            if x not in owner:
                owner[x].add(why.split(' in ')[-1])
        fl.enqueue(a, b, why)
    n_links = 0
    if links and theory != 'optimistic':
        ex = []
        for rule, e in exposed_terms:
            if exposed_ok(e) and e not in ex:
                ex.append(e)
                owner[e].add(rule)
        for i, a in enumerate(ex):
            for b in ex[i + 1:]:
                n_links += 1
                fl.enqueue(a, b, "both under an equational symbol")
    fl.run()

    confusions = []
    terms_of = collections.defaultdict(list)       # rule -> tuple-headed pattern subterms
    for t, rs in owner.items():
        if fl.conc(t):
            for rn in rs:
                terms_of[rn].append(t)
    for (a, b), why in fl.roots.items():
        ua = S.unflat(S.rename(a, '_a'), conc_re)
        sp = S.unify(ua, S.unflat(S.rename(b, '_b'), conc_re))
        target = S.canonical(S.resolve(ua, sp))
        ra, rb = sorted(owner.get(a, {'?'})), sorted(owner.get(b, {'?'}))
        cov = None
        for mine, other in ((ra, b), (rb, a)):
            for rn in mine:
                for rx, ts in terms_of.items():
                    if rx == rn or S.family(rx) != S.family(rn):
                        continue
                    for x in ts:
                        # x must be the image of the confused term in a confusion instance of its rule:
                        # an instance of it in the pair model ...
                        if S.unify(ua, S.unflat(freeze(x), conc_re)) is None and \
                                S.unify(S.unflat(S.rename(b, '_b'), conc_re), S.unflat(freeze(x), conc_re)) is None:
                            continue
                        # ... that the flat model can unify with the other side, as generally as pairs do
                        sv = S.unify(S.rename(x, '_c'), S.rename(other, '_d'))
                        if sv is None:
                            continue
                        inst = S.canonical(S.unflat(S.resolve(S.rename(x, '_c'), sv), conc_re))
                        if repr(inst) == repr(target):
                            cov = rx
                            break
                    if cov:
                        break
                if cov:
                    break
            if cov:
                break
        confusions.append({'rule1': '|'.join(ra), 'term1': repr(a), 'rule2': '|'.join(rb), 'term2': repr(b),
                           'covered_by': cov, 'reason': 'pair-unifiable but not flat-unifiable',
                           'pair_instance': repr(target), 'why': why})
    def has_conc(t):
        return isinstance(t, S.App) and (fl.conc(t) or any(has_conc(a) for a in t.args))
    uses_conc = ('compared' if any(fl.conc(t) for t in owner) else
                 'transparent' if any(has_conc(a) for r in rules for f in r.prem + r.act + r.concl for a in f.args)
                 else 'none')
    return {'engine': 'flow', 'opaque_patterns': len(pool), 'pool': len(fl.ids), 'pairs_checked': fl.processed,
            'seeds': seeds, 'bindings': sum(len(v) for v in fl.bind.values()),
            'confusions': confusions, 'derived_confusions': fl.derived,
            'unchecked_theory_terms': ab.with_conc, 'theory_terms': ab.theory_terms,
            'rewrite_steps': len(ab.narrow), 'projections_in_rules': ab.projections,
            'theory_collapsing': ab.collapsing, 'theory_links': n_links, 'theory_mode': theory,
            'state_bound_vars': sum(1 for v in shapes.h.values() if ANY not in v),
            'uses_concatenation': uses_conc, 'lemma_problems': problems, 'saturated': True}


# ---------------------------------------------------------------------------
# Concatenation symbols of a Tamarin theory
# ---------------------------------------------------------------------------

def transparent_symbols(txt):
    """Function symbols f/n (n >= 1) of a pretty-printed theory such that every argument has a unary
    projection g(f(x1..xn)) = xi. These are the symbols the intruder can open and rebuild."""
    m = re.search(r'^equations(?: \[[^\]]*\])?:(.*?)(?=^\S|\Z)', txt, re.S | re.M)
    if not m:
        return {}
    proj = collections.defaultdict(set)
    arity = {}
    for eq in S.split_top(m.group(1).replace('\n', ' ')):
        mm = re.match(r'\s*([A-Za-z_]\w*)\(\s*([A-Za-z_]\w*)\((.*)\)\s*\)\s*=\s*([A-Za-z_][\w.]*)\s*$', eq, re.S)
        if not mm:
            continue
        f, args, rhs = mm.group(2), [a.strip() for a in S.split_top(mm.group(3))], mm.group(4)
        if len(set(args)) != len(args) or not all(re.fullmatch(r'[A-Za-z_][\w.]*', a) for a in args):
            continue
        if rhs in args:
            arity[f] = len(args)
            proj[f].add(args.index(rhs))
    return {f: n for f, n in arity.items() if len(proj[f]) == n}


def parse_equations(txt, conc_re):
    """Fill REDUCIBLE and PROJECTIONS from the equations of a pretty-printed Tamarin theory (the
    subterm-convergent part; AC, XOR and DH are built in and handled by the abstraction)."""
    REDUCIBLE.clear()
    PROJECTIONS.clear()
    m = re.search(r'^equations(?: \[[^\]]*\])?:(.*?)(?=^\S|\Z)', txt, re.S | re.M)
    problems = []
    if not m:
        return problems
    for eq in S.split_top(m.group(1).replace('\n', ' ')):
        depth, cut = 0, None
        for i, c in enumerate(eq):
            depth += c in '(<'
            depth -= c in ')>'
            if c == '=' and depth == 0:
                cut = i
        if cut is None:
            continue
        try:
            l = S.TermParser(eq[:cut], conc_re).term()
            r = S.TermParser(eq[cut + 1:], conc_re).term()
        except Exception as e:  # noqa: BLE001
            problems.append(f"equation {eq.strip()!r}: {e}")
            continue
        if not isinstance(l, S.App):
            problems.append(f"equation {eq.strip()!r}: the left-hand side is not an application")
            continue
        inner = l.args[0] if len(l.args) == 1 else None
        if (isinstance(inner, S.App) and S.is_conc(inner.f, conc_re) and isinstance(r, S.Var)
                and all(isinstance(a, S.Var) for a in inner.args) and r in inner.args):
            PROJECTIONS.add(l.f)
        else:
            REDUCIBLE.setdefault(l.f, []).append((l, r))
    return problems


def resolve_conc(spec, txt):
    """--conc REGEX, or 'auto': every transparent symbol of arity >= 2 except pair."""
    trans = transparent_symbols(txt)
    if spec == 'auto':
        names = sorted(f for f, n in trans.items() if n >= 2 and f != 'pair')
        rx = re.compile('^(?:' + '|'.join(map(re.escape, names)) + ')$') if names else re.compile(r'^\b$')
        return rx, trans, [], [f for f in names]
    rx = re.compile(spec)
    declared = dict(re.findall(r'\b([A-Za-z_]\w*)/(\d+)', (re.search(r'^functions:(.*?)(?=^\S|\Z)', txt, re.S | re.M)
                                                           or re.match('', '')).group(0)))
    opaque_matched = sorted(f for f in declared if rx.match(f) and f not in trans and f != 'pair')
    unmatched = sorted(f for f, n in trans.items() if n >= 2 and not rx.match(f) and f not in ('pair',))
    return rx, trans, opaque_matched, unmatched


def report(res, scope, out=sys.stdout):
    """Print the RESULT block shared by the front ends. Returns the exit code."""
    p = lambda *a: print(*a, file=out)
    if res.get('theory_terms'):
        p(f"equational subterms: {res['theory_terms']} abstracted ({res['theory_mode']}; "
          f"{res['theory_collapsing']} may collapse to a free term; {res['theory_links']} links between "
          f"subterms under an equational symbol)")
    if res['unchecked_theory_terms']:
        p(f"NOTE: {len(res['unchecked_theory_terms'])} subterm(s) headed by an equational symbol contain "
          f"concatenation; they are compared through the links only:")
        for w, t in res['unchecked_theory_terms'][:10]:
            p(f"   {w}: {t}")
    if res.get('rewrite_steps'):
        p(f"destructor applications in rules and lemmas: {res['rewrite_steps']} (one narrowing step each)")
    for msg in res.get('lemma_problems', [])[:10]:
        p(f"WARNING: {msg}")
    for w, t in res.get('projections_in_rules', [])[:10]:
        p(f"WARNING: {w} applies a projection of a concatenation symbol: {t}")
    open_c = [c for c in res['confusions'] if not c['covered_by']]
    cov_c = [c for c in res['confusions'] if c['covered_by']]
    res['uncovered'] = len(open_c)
    caveat = ''
    if res.get('theory_terms'):
        caveat = '; AC/XOR/DH subterms are abstracted, which the lifting theorem does not cover'
    if res.get('lemma_problems') or res.get('projections_in_rules'):
        p("RESULT: not certified -- " + ("some lemma terms could not be parsed" if res.get('lemma_problems') else
                                         "a rule or lemma applies a projection of a concatenation symbol, so the "
                                         "two models differ in more than the encoding") + " (see the warnings)")
        return 2
    if not res['confusions']:
        if res.get('uses_concatenation') == 'none':
            p("RESULT: structure-confusion free (SCF), vacuously -- no concatenation symbol or tuple "
              "occurs in the rules, so the flat and pair models coincide")
        elif res.get('uses_concatenation') == 'transparent':
            p(f"RESULT: structure-confusion free (SCF) -- every concatenation is the top of a network "
              f"message, where the intruder can rebuild it; attack-equivalent {scope}{caveat}")
        else:
            p(f"RESULT: structure-confusion free (SCF) -- flat and pair models are attack-equivalent {scope}{caveat}")
        return 0
    if not open_c:
        p(f"RESULT: SCF up to completion -- each of the {len(cov_c)} confusion(s) is matched by a confusion "
          f"instance of the same rule. This is not a certificate: the lifting theorem does not cover "
          f"completed models, so compare the verdicts of the completed and the pair model")
        return 3
    p(f"RESULT: {len(open_c)} uncovered structure confusion(s) (+{len(cov_c)} covered, "
      f"{res.get('derived_confusions', 0)} derived) -- the flat model may miss attacks:")
    shown = set()
    for c in open_c:
        k = (S.family(c['rule1']), S.family(c['rule2']), c['term1'], c['term2'])
        if k in shown:
            continue
        shown.add(k)
        if len(shown) > 20:
            p(f"   ... and {len(open_c) - 20} more")
            break
        p(f" - [{c['rule1']}] {c['term1']}\n   [{c['rule2']}] {c['term2']}\n"
          f"   pair instance: {c['pair_instance']}   (related through: {c['why']})")
    return 1


def check_tamarin(theory, conc=r'^func\d+$', mode='auto', json_out=None, tamarin_output=None, no_shapes=False):
    """Check a Tamarin theory and print the report. Returns the exit code:
    0 = SCF, 1 = uncovered confusions, 2 = not certified, 3 = every confusion is matched by a confusion
    instance (completion), which is not a certificate."""
    txt = S.tamarin_text(theory, tamarin_output)
    conc_re, trans, opaque_matched, unmatched = resolve_conc(conc, txt)
    rules, slots = S.load_theory(theory, conc_re=conc_re, want_slots=True, txt=txt)
    if not rules:
        print("ERROR: no rules could be parsed; refusing to report a result", file=sys.stderr)
        return 2
    print(f"theory: {theory}")
    if opaque_matched:
        print(f"ERROR: --conc matches symbols without projections, which are not concatenation: "
              f"{', '.join(opaque_matched)}", file=sys.stderr)
        return 2
    eq_problems = parse_equations(txt, conc_re)
    res = run_flow(rules, conc_re, slots, mode, lemma_txt=txt, use_shapes=not no_shapes)
    res['lemma_problems'] = eq_problems + res['lemma_problems']
    res['theory'] = theory
    res['rules'] = [r.name for r in rules]
    print(f"rules parsed: {len(rules)}; opaque patterns: {res['opaque_patterns']}; "
          f"pattern subterms: {res['pool']}; seeds: {res['seeds']}; related pairs: {res['pairs_checked']}")
    if conc == 'auto':
        print(f"concatenation symbols (auto): {', '.join(unmatched) or 'none besides native tuples'}")
    elif unmatched:
        print(f"NOTE: symbols with a projection for every argument that --conc does not treat as "
              f"concatenation (they stay as they are in both models): {', '.join(unmatched)}")
    checked, outside, unparsed = S.knowledge_scope(txt)
    res['knowledge_scope'] = {'checked': checked, 'outside': outside, 'unparsed': unparsed}
    print(f"lemmas and restrictions: {checked} checked for KU polarity, {len(outside)} not knowledge-positive"
          + (f", {len(unparsed)} not parsed" if unparsed else ''))
    for n in outside:
        print(f"   not knowledge-positive (KU negative in a counterexample): {n}")
    for n in unparsed:
        print(f"   not parsed, so not covered: {n}")
    scope = "on knowledge-positive properties" + (", which excludes the lemmas listed above" if outside or unparsed else '')
    rc = report(res, scope)
    if json_out:
        json.dump(res, open(json_out, 'w'), indent=1)
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('theory')
    ap.add_argument('--conc', default=r'^func\d+$',
                    help="regex of the concatenation symbols, or 'auto' (every symbol with a projection for "
                         "each argument). Native tuples are always concatenation. Default: ^func\\d+$")
    ap.add_argument('--theory', dest='mode', choices=('auto', 'optimistic', 'conservative'), default='auto',
                    help="abstraction of AC/XOR/DH subterms: auto = may be a tuple only if its shape allows it; "
                         "optimistic = never a tuple (the pool engine's choice); conservative = always")
    ap.add_argument('--no-shapes', action='store_true',
                    help='do not use the shapes of variables bound by state facts')
    ap.add_argument('--json')
    ap.add_argument('--tamarin-output')
    a = ap.parse_args()
    sys.exit(check_tamarin(a.theory, a.conc, a.mode, a.json, a.tamarin_output, a.no_shapes))


if __name__ == '__main__':
    main()
