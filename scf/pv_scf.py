#!/usr/bin/env python3
"""Structure-confusion-freeness (SCF) check for ProVerif models.

Front end of scf_check.py for ProVerif's typed pi calculus. ProVerif's native tuples are the
per-arity variadic encoding (tup2, tup3, ...), so a model written with tuples is checked against
the same model with right-nested pairs, exactly as scf_check.py does for funcN in Tamarin.

Usage: pv_scf.py MODEL.pv [--conc REGEX] [--max-paths N] [--rules]
  --conc REGEX   symbols that encode concatenation besides native tuples (default ^func\\d+$,
                 the [data] symbols of Tamarin's export of a variadic model)
  --rules        print the rules (process paths) the check uses
"""
import argparse
import itertools
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scf_check as S  # noqa: E402

TOKEN = re.compile(r"\s+|\(\*.*?\*\)|(==>|<>|<=|>=|&&|\|\||<-R|<-|->|[(),;:.=!|\[\]@<>{}*+/-])|([A-Za-z_][A-Za-z0-9_']*|\d+)", re.S)
KEYWORDS = {'new', 'in', 'out', 'event', 'let', 'if', 'then', 'else', 'insert', 'get', 'suchthat',
            'phase', 'sync', 'yield', 'process', 'not'}


class PVError(Exception):
    pass


def tokenize(src):
    toks, pos = [], 0
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m:
            raise PVError(f'cannot read {src[pos:pos + 30]!r}')
        if m.group(1) or m.group(2):
            toks.append(m.group(1) or m.group(2))
        pos = m.end()
    return toks


# ------------------------------------------------------------------------------------- parsing

class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else None

    def take(self, want=None):
        tok = self.peek()
        if want is not None and tok != want:
            raise PVError(f'expected {want!r} at token {self.i}, found {tok!r} '
                          f'(near: {" ".join(self.t[max(0, self.i - 6):self.i + 6])})')
        self.i += 1
        return tok

    def skip_options(self):
        if self.peek() == '[':
            d = 0
            while True:
                x = self.take()
                d += x == '['
                d -= x == ']'
                if d == 0:
                    return

    def skip_to_dot(self):
        d = 0
        while self.peek() is not None:
            x = self.take()
            d += x in '(['
            d -= x in ')]'
            if x == '.' and d == 0:
                return

    # terms: ('var', name) | ('app', f, [args]) | ('tuple', [args]); M + n is natural-number addition
    def term(self):
        t = self.primary()
        while self.peek() == '+':
            self.take()
            t = ('app', 'natplus', [t, self.primary()])
        return t

    def primary(self):
        x = self.take()
        if x == '(':
            items = [self.term()]
            while self.peek() == ',':
                self.take()
                items.append(self.term())
            self.take(')')
            return items[0] if len(items) == 1 else ('tuple', items)
        if x == 'choice':
            raise PVError('choice[] (an equivalence model) is not supported')
        if re.fullmatch(r'\d+', x or ''):      # a natural-number literal: a constant
            return ('var', x)
        if not re.match(r"[A-Za-z_]", x or ''):
            raise PVError(f'unexpected {x!r} in a term (token {self.i})')
        if self.peek() == '(':
            self.take()
            args = []
            if self.peek() != ')':
                args.append(self.term())
                while self.peek() == ',':
                    self.take()
                    args.append(self.term())
            self.take(')')
            return ('app', x, args)
        return ('var', x)

    # conditions: ('eq'|'neq', a, b) | ('and'|'or', a, b) | ('not', c) | ('term', t)
    def cond(self):
        a = self.cand()
        while self.peek() == '||':
            self.take()
            a = ('or', a, self.cand())
        return a

    def cand(self):
        a = self.catom()
        while self.peek() == '&&':
            self.take()
            a = ('and', a, self.catom())
        return a

    def catom(self):
        if self.peek() == 'not':
            self.take()
            self.take('(')
            c = self.cond()
            self.take(')')
            return ('not', c)
        if self.peek() == '(':           # a parenthesised condition or a tuple
            save = self.i
            try:
                self.take()
                c = self.cond()
                self.take(')')
                if self.peek() not in ('=', '<>'):
                    return c
            except PVError:
                pass
            self.i = save
        a = self.term()
        if self.peek() in ('=', '<>'):
            op = self.take()
            return ('eq' if op == '=' else 'neq', a, self.term())
        if self.peek() in ('<', '>', '<=', '>='):      # order on natural numbers: binds nothing
            self.take()
            return ('cmp', a, self.term())
        return ('term', a)

    # patterns: ('bind', name) | ('test', term) | ('ptuple', [pats]) | ('papp', f, [pats])
    def pattern(self):
        x = self.peek()
        if x == '=':
            self.take()
            return ('test', self.term())
        if x == '(':
            self.take()
            items = [self.pattern()]
            while self.peek() == ',':
                self.take()
                items.append(self.pattern())
            self.take(')')
            return items[0] if len(items) == 1 else ('ptuple', items)
        name = self.take()
        if self.peek() == '(':
            self.take()
            items = []
            if self.peek() != ')':
                items.append(self.pattern())
                while self.peek() == ',':
                    self.take()
                    items.append(self.pattern())
            self.take(')')
            return ('papp', name, items)
        if self.peek() == ':':
            self.take()
            self.take()                  # the type
        return ('bind', name)

    # processes
    def process(self):
        p = self.seq()
        while self.peek() == '|':
            self.take()
            p = ('par', p, self.seq())
        return p

    def cont(self):
        """The continuation of a prefix extends over |: new a; P | Q is new a; (P | Q)."""
        if self.peek() == ';':
            self.take()
            return self.process()
        return ('nil',)

    def seq(self):
        x = self.peek()
        if x in ('0', 'yield'):
            self.take()
            return ('nil',)
        if x == '!':
            self.take()
            if self.peek(1) == '<=':     # !i <= N
                self.take(), self.take(), self.take()
            return ('repl', self.seq())
        if x == '(':
            self.take()
            p = self.process()
            self.take(')')
            return p
        if x == 'new':
            self.take()
            name = self.take()
            self.take(':')
            self.take()
            self.skip_options()
            return ('new', name, self.i, self.cont())
        if x == 'in':
            self.take()
            self.take('(')
            ch = self.term()
            self.take(',')
            pat = self.pattern()
            self.take(')')
            return ('in', ch, pat, self.cont())
        if x == 'out':
            self.take()
            self.take('(')
            ch = self.term()
            self.take(',')
            msg = self.term()
            self.take(')')
            return ('out', ch, msg, self.cont())
        if x == 'event':
            self.take()
            name = self.take()
            args = []
            if self.peek() == '(':
                self.take()
                if self.peek() != ')':
                    args.append(self.term())
                    while self.peek() == ',':
                        self.take()
                        args.append(self.term())
                self.take(')')
            return ('event', name, args, self.cont())
        if x == 'insert':
            self.take()
            t = self.term()
            return ('insert', t, self.cont())
        if x == 'get':
            self.take()
            tbl = self.take()
            self.take('(')
            pats = [self.pattern()]
            while self.peek() == ',':
                self.take()
                pats.append(self.pattern())
            self.take(')')
            cond = None
            if self.peek() == 'suchthat':
                self.take()
                cond = self.cond()
            p, q = ('nil',), ('nil',)
            if self.peek() == 'in':
                self.take()
                p = self.process()
            if self.peek() == 'else':
                self.take()
                q = self.process()
            return ('get', tbl, pats, cond, p, q)
        if x == 'let':
            self.take()
            pat = self.pattern()
            self.take('=')
            val = self.term()
            if self.peek() == 'suchthat':
                raise PVError('let ... suchthat is not supported')
            self.take('in')
            p = self.process()
            q = ('nil',)
            if self.peek() == 'else':
                self.take()
                q = self.process()
            return ('let', pat, val, p, q)
        if x == 'if':
            self.take()
            c = self.cond()
            self.take('then')
            p = self.process()
            q = ('nil',)
            if self.peek() == 'else':
                self.take()
                q = self.process()
            return ('if', c, p, q)
        if x in ('phase', 'sync'):
            self.take()
            self.take()
            if self.peek() == '[':
                self.skip_options()
            return self.cont()
        if re.match(r'[A-Za-z_]', x or ''):
            self.take()
            args = []
            if self.peek() == '(':
                self.take()
                if self.peek() != ')':
                    args.append(self.term())
                    while self.peek() == ',':
                        self.take()
                        args.append(self.term())
                self.take(')')
            return ('call', x, args)
        raise PVError(f'unexpected {x!r} in a process (token {self.i})')


class Model:
    def __init__(self, src):
        self.names = {}        # free names and constants: name -> private?
        self.ctors = {}        # constructor -> data?
        self.destr = {}        # destructor -> [(vars, lhs args, rhs)]
        self.eqsyms = set()    # symbols of equations
        self.tables = set()
        self.macros = {}       # process macros: name -> (params, body)
        self.letfuns = {}
        self.queries = []      # (kind, tokens)
        self.process = None
        p = Parser(tokenize(src))
        while p.peek() is not None:
            kw = p.take()
            if kw == 'type':
                p.skip_to_dot()
            elif kw in ('free', 'const'):
                names = [p.take()]
                while p.peek() == ',':
                    p.take()
                    names.append(p.take())
                p.take(':')
                p.take()
                private = p.peek() == '[' and 'private' in p.t[p.i:p.t.index(']', p.i)]
                p.skip_options()
                p.take('.')
                for n in names:
                    self.names[n] = private
            elif kw == 'fun':
                f = p.take()
                p.take('(')
                while p.peek() != ')':
                    p.take()
                p.take(')')
                p.take(':')
                p.take()
                opts = p.t[p.i:p.t.index(']', p.i)] if p.peek() == '[' else []
                p.skip_options()
                p.take('.')
                self.ctors[f] = 'data' in opts or 'typeConverter' in opts
            elif kw in ('reduc', 'equation'):
                while True:
                    vs = []
                    if p.peek() == 'forall':
                        p.take()
                        while p.peek() != ';':
                            x = p.take()
                            if p.peek() == ':':
                                p.take()
                                p.take()
                            if x != ',':
                                vs.append(x)
                        p.take(';')
                    lhs = p.term()
                    p.take('=')
                    rhs = p.term()
                    if kw == 'reduc':
                        self.destr.setdefault(lhs[1], []).append((set(vs), lhs[2], rhs))
                    else:
                        self.eqsyms |= symbols(lhs) | symbols(rhs)
                    if p.peek() in (';', 'otherwise'):
                        p.take()
                        continue
                    break
                p.skip_options()
                p.take('.')
            elif kw == 'table':
                self.tables.add(p.take())
                p.skip_to_dot()
            elif kw == 'event':
                p.skip_to_dot()
            elif kw in ('query', 'lemma', 'axiom', 'restriction'):
                start = p.i
                p.skip_to_dot()
                self.queries.append((kw, p.t[start:p.i - 1]))
            elif kw in ('noninterf', 'weaksecret', 'not', 'nounif', 'set', 'select', 'param', 'proba', 'secret'):
                if kw in ('noninterf', 'weaksecret'):
                    start = p.i
                    p.skip_to_dot()
                    self.queries.append((kw, p.t[start:p.i - 1]))
                else:
                    p.skip_to_dot()
            elif kw == 'letfun':
                f = p.take()
                params = []
                if p.peek() == '(':
                    p.take()
                    while p.peek() != ')':
                        x = p.take()
                        if p.peek() == ':':
                            p.take()
                            p.take()
                        if x != ',':
                            params.append(x)
                    p.take(')')
                p.take('=')
                body = p.term()
                if p.peek() != '.':
                    raise PVError(f'letfun {f}: only plain terms are supported')
                p.take('.')
                self.letfuns[f] = (params, body)
            elif kw == 'let':
                name = p.take()
                params = []
                if p.peek() == '(':
                    p.take()
                    while p.peek() != ')':
                        x = p.take()
                        if p.peek() == ':':
                            p.take()
                            p.take()
                        if x != ',':
                            params.append(x)
                    p.take(')')
                p.take('=')
                body = p.process()
                p.take('.')
                self.macros[name] = (params, body)
            elif kw == 'process':
                self.process = p.process()
                if p.peek() is not None:
                    raise PVError(f'text after the main process: {" ".join(p.t[p.i:p.i + 8])}')
            elif kw in ('def', 'expand'):
                raise PVError('def/expand macros are not supported')
            else:
                raise PVError(f'unknown declaration {kw!r} (token {p.i})')
        if self.process is None:
            raise PVError('no main process')


def symbols(t):
    if t[0] == 'app':
        return {t[1]} | set().union(*[symbols(a) for a in t[2]]) if t[2] else {t[1]}
    if t[0] == 'tuple':
        return set().union(*[symbols(a) for a in t[1]])
    return set()


# --------------------------------------------------------------------------- symbolic execution

class Exec:
    def __init__(self, m, conc_re, max_paths):
        self.m, self.conc_re, self.max = m, conc_re, max_paths
        self.paths = []
        self.n = itertools.count()

    def var(self, base, sort='msg', orig=None):
        return S.Var(f'{base}.{next(self.n)}', sort, orig)

    def name(self, n):
        if n in self.m.names:
            return S.Name(n, 'pub')
        if n in ('true', 'false') or re.fullmatch(r'\d+', n):
            return S.Name(n, 'pub')
        if n in self.m.ctors and n not in self.m.destr:     # a constant declared as fun c(): T
            return S.App(n, ())
        return None

    def lookup(self, x, env):
        if x in env:
            return env[x]
        v = self.name(x)
        if v is None:
            raise PVError(f'unbound identifier {x!r}')
        return v

    def build(self, f, args):
        if f == 'tuple':
            return S.App(f'tup{len(args)}', tuple(args))
        return S.App(f, tuple(args))

    def eval(self, t, env, s):
        """[(value, s')]: the values of t, for each way the destructors in it succeed."""
        if t[0] == 'var':
            return [(self.lookup(t[1], env), s)]
        args, f = (t[1], 'tuple') if t[0] == 'tuple' else (t[2], t[1])
        if f == 'natplus':
            S.THEORY_HEADS.add('natplus')
        if t[0] == 'app' and not args and f not in self.m.destr and f not in self.m.letfuns and f not in self.m.ctors:
            return [(self.lookup(f, env), s)]
        outs = [([], s)]
        for a in args:
            outs = [(vals + [v], s2) for vals, s1 in outs for v, s2 in self.eval(a, env, s1)]
        res = []
        for vals, s1 in outs:
            if f in self.m.letfuns:
                params, body = self.m.letfuns[f]
                res.extend(self.eval(body, dict(zip(params, vals)), s1))
            elif f in self.m.destr:
                for vs, lhs, rhs in self.m.destr[f]:
                    ren = {v: self.var(v) for v in vs}
                    lv = [self.term_of(x, ren) for x in lhs]
                    s2 = S.unify(S.App('args', tuple(vals)), S.App('args', tuple(lv)), dict(s1))
                    if s2 is not None:
                        res.append((self.term_of(rhs, ren), s2))
            else:
                res.append((self.build(f, vals), s1))
        return res

    def term_of(self, t, ren):
        if t[0] == 'var':
            return ren[t[1]] if t[1] in ren else self.lookup(t[1], {})
        if t[0] == 'tuple':
            return self.build('tuple', [self.term_of(a, ren) for a in t[1]])
        return self.build(t[1], [self.term_of(a, ren) for a in t[2]])

    def match(self, pat, val, env, s):
        """[(env', s')] for the pattern against a value (a variable value takes the pattern's shape)."""
        if pat[0] == 'bind':
            if pat[1] == '_':
                return [(env, s)]
            return [({**env, pat[1]: val}, s)]
        if pat[0] == 'test':
            return [(env, s2) for v, s1 in self.eval(pat[1], env, s) for s2 in [S.unify(val, v, dict(s1))] if s2 is not None]
        f, subs = ('tuple', pat[1]) if pat[0] == 'ptuple' else (pat[1], pat[2])
        if f != 'tuple' and f in self.m.destr:
            raise PVError(f'destructor {f} in a pattern')
        shape = self.build(f, [self.var('p') for _ in subs])
        s1 = S.unify(val, shape, dict(s))
        if s1 is None:
            return []
        outs = [(env, s1)]
        for sub, comp in zip(subs, shape.args):
            outs = [r for e, s2 in outs for r in self.match(sub, comp, e, s2)]
        return outs

    def pattern_term(self, pat, env, s):
        """An input pattern as a term with fresh variables for the bindings: [(term, env', s')]."""
        v = self.var('in')
        return [(v, e, s2) for e, s2 in self.match(pat, v, env, s)]

    def channel(self, ch, env, s):
        vals = self.eval(ch, env, s)
        if len(vals) != 1:
            raise PVError('a channel with a destructor')
        c, s = vals[0]
        public = isinstance(c, S.Name) and not self.m.names.get(c.value, False)
        return c, public, s

    def run(self, p, env, s, prem, act, concl, site):
        if len(self.paths) > self.max:
            raise PVError(f'more than {self.max} process paths')
        k = p[0]
        if k == 'nil':
            self.paths.append((s, prem, act, concl, site))
        elif k == 'par':
            self.run(p[1], env, s, prem, act, concl, site)
            self.run(p[2], env, s, prem, act, concl, site)
        elif k == 'repl':
            self.run(p[1], env, s, prem, act, concl, site)
        elif k == 'new':
            v = self.var(p[1], 'fresh', frozenset({(site, p[2])}))
            self.run(p[3], {**env, p[1]: v}, s, prem, act, concl, site)
        elif k == 'in':
            c, public, s = self.channel(p[1], env, s)
            for t, e, s2 in self.pattern_term(p[2], env, s):
                f = S.Fact('In', (t,), False) if public else S.Fact('Chan', (c, t), False)
                self.run(p[3], e, s2, prem + [f], act, concl, site)
        elif k == 'out':
            c, public, s = self.channel(p[1], env, s)
            for t, s2 in self.eval(p[2], env, s):
                f = S.Fact('Out', (t,), False) if public else S.Fact('Chan', (c, t), False)
                self.run(p[3], env, s2, prem, act, concl + [f], site)
        elif k == 'event':
            outs = [([], s)]
            for a in p[2]:
                outs = [(vals + [v], s2) for vals, s1 in outs for v, s2 in self.eval(a, env, s1)]
            for vals, s2 in outs:
                self.run(p[3], env, s2, prem, act + [S.Fact(p[1], tuple(vals), False)], concl, site)
        elif k == 'insert':
            t = p[1]
            if t[0] != 'app':
                raise PVError('insert needs a table entry tbl(...)')
            outs = [([], s)]
            for a in t[2]:
                outs = [(vals + [v], s2) for vals, s1 in outs for v, s2 in self.eval(a, env, s1)]
            for vals, s2 in outs:
                self.run(p[2], env, s2, prem, act, concl + [S.Fact('Tbl_' + t[1], tuple(vals), True)], site)
        elif k == 'get':
            _, tbl, pats, cond, pp, qq = p
            outs = [([], env, s)]
            for pat in pats:
                outs = [(ts + [t], e2, s2) for ts, e, s1 in outs for t, e2, s2 in self.pattern_term(pat, e, s1)]
            for ts, e2, s2 in outs:
                for s3 in (self.cond(cond, e2, s2, True) if cond else [s2]):
                    self.run(pp, e2, s3, prem + [S.Fact('Tbl_' + tbl, tuple(ts), True)], act, concl, site)
            self.run(qq, env, s, prem, act, concl, site)
        elif k == 'let':
            _, pat, val, pp, qq = p
            for v, s1 in self.eval(val, env, s):
                for e2, s2 in self.match(pat, v, env, s1):
                    self.run(pp, e2, s2, prem, act, concl, site)
            self.run(qq, env, s, prem, act, concl, site)
        elif k == 'if':
            _, c, pp, qq = p
            for s1 in self.cond(c, env, s, True):
                self.run(pp, env, s1, prem, act, concl, site)
            for s1 in self.cond(c, env, s, False):
                self.run(qq, env, s1, prem, act, concl, site)
        elif k == 'call':
            if p[1] not in self.m.macros:
                raise PVError(f'unknown process {p[1]!r}')
            params, body = self.m.macros[p[1]]
            outs = [([], s)]
            for a in p[2]:
                outs = [(vals + [v], s2) for vals, s1 in outs for v, s2 in self.eval(a, env, s1)]
            for vals, s1 in outs:
                self.run(body, dict(zip(params, vals)), s1, prem, act, concl, f'{site}/{p[1]}')
        else:
            raise PVError(f'internal: {k}')

    def cond(self, c, env, s, positive):
        """Substitutions under which the branch is taken; only equalities bind."""
        if c[0] == 'not':
            return self.cond(c[1], env, s, not positive)
        if (c[0], positive) in (('eq', True), ('neq', False)):
            out = []
            for a, s1 in self.eval(c[1], env, s):
                for b, s2 in self.eval(c[2], env, s1):
                    s3 = S.unify(a, b, dict(s2))
                    if s3 is not None:
                        out.append(s3)
            return out
        if c[0] == 'and' and positive:
            return [s2 for s1 in self.cond(c[1], env, s, True) for s2 in self.cond(c[2], env, s1, True)]
        if c[0] == 'term':           # a boolean term: its destructors must succeed
            return [s1 for _, s1 in self.eval(c[1], env, s)] if positive else [s]
        return [s]


# ------------------------------------------------------------------------------------ queries

class QParser(Parser):
    """ProVerif query and lemma formulas, for the slot classes and the knowledge polarity."""

    def formula(self):
        a = self.disj()
        if self.peek() == '==>':
            self.take()
            return ('imp', a, self.formula())
        return a

    def disj(self):
        a = self.conj()
        while self.peek() == '||':
            self.take()
            a = ('or', a, self.conj())
        return a

    def conj(self):
        a = self.qatom()
        while self.peek() == '&&':
            self.take()
            a = ('and', a, self.qatom())
        return a

    def qatom(self):
        x = self.peek()
        if x == 'not':
            self.take()
            self.take('(')
            f = self.formula()
            self.take(')')
            return ('not', f)
        if x == '(':
            save = self.i
            try:
                self.take()
                f = self.formula()
                self.take(')')
                if self.peek() not in ('=', '<>', '<', '>', '<=', '>='):
                    return f
            except PVError:
                pass
            self.i = save
        if x in ('event', 'inj', 'attacker', 'mess', 'table'):
            if x == 'inj':
                self.take()
                self.take('-')
                self.take('event')
                kind = 'event'
            else:
                kind = self.take()
            self.take('(')
            inner = self.term()
            if kind == 'mess':
                self.take(',')
                inner = ('mess', inner, self.term())
            self.take(')')
            self.time()
            return ('atom', kind, inner)
        a = self.term()
        if self.peek() in ('=', '<>', '<', '>', '<=', '>='):
            op = self.take()
            return ('cmp', op, a, self.term())
        return ('atom', 'term', a)

    def time(self):
        if self.peek() == '@':
            self.take()
            self.take()


def parse_query(kind, toks):
    """[(formula, query variables)] of one query declaration."""
    q = QParser(toks)
    qvars = set()
    # leading declarations x: T, y: T; (absent when the first token starts a formula)
    j = 0
    while j < len(toks) and toks[j] != ';':
        j += 1
    if j < len(toks) and ':' in toks[:j] and '(' not in toks[:j]:
        for k in range(j):
            if k + 1 < j and toks[k + 1] == ':':
                qvars.add(toks[k])
        q.i = j + 1
    out = []
    while q.peek() is not None:
        if q.peek() in ('secret', 'putbegin'):
            if q.take() == 'secret':
                out.append((('atom', 'attacker', ('var', q.take())), qvars))
            while q.peek() not in (None, ';'):
                q.take()
        else:
            out.append((q.formula(), qvars))
        if q.peek() == ';':
            q.take()
    return out


def knowledge(f, p, acc):
    """Polarities of the attacker atoms of formula f as stated (F ==> G is not F or G)."""
    if f[0] == 'atom':
        if f[1] == 'attacker':
            acc.append(p)
    elif f[0] == 'not':
        knowledge(f[1], -p, acc)
    elif f[0] in ('and', 'or'):
        knowledge(f[1], p, acc)
        knowledge(f[2], p, acc)
    elif f[0] == 'imp':
        knowledge(f[1], -p, acc)
        knowledge(f[2], p, acc)
    return acc


def event_atoms(f, acc):
    if f[0] == 'atom' and f[1] == 'event':
        acc.append(f[2])
    for x in f[1:]:
        if isinstance(x, tuple) and x and x[0] in ('atom', 'not', 'and', 'or', 'imp', 'cmp'):
            event_atoms(x, acc)
    return acc


def slots_and_scope(model, ex):
    sc = S.SlotClasses()
    checked, outside, other = 0, [], []
    for idx, (kind, toks) in enumerate(model.queries):
        label = f'{kind} {idx + 1}'
        if kind in ('noninterf', 'weaksecret'):
            other.append(label)
            continue
        try:
            forms = parse_query(kind, toks)
        except PVError as e:
            other.append(f'{label} (not parsed: {e})')
            continue
        for f, qvars in forms:
            checked += 1
            # the counterexample: a correspondence query or lemma F ==> G is refuted by F and not G; a
            # reachability query (attacker(M), event(e), a conjunction) by f itself; an axiom or a
            # restriction holds as stated
            sign = -1 if kind in ('query', 'lemma') and f[0] == 'imp' else 1
            if any(q * sign < 0 for q in knowledge(f, 1, [])):
                outside.append(label)
            var_slots = {}
            for ev in event_atoms(f, []):
                if ev[0] != 'app':
                    continue
                for i, a in enumerate(ev[2]):
                    slot = (ev[1], i)
                    sc.find(slot)
                    if a[0] == 'var' and (a[1] in qvars or a[1] not in model.names):
                        var_slots.setdefault(a[1], []).append(slot)
                    else:
                        try:
                            sc.lemma_terms.setdefault(slot, []).append(ex.term_of(a, {}))
                        except PVError:
                            pass
            for slots in var_slots.values():
                for x in slots[1:]:
                    sc.union(slots[0], x)
    return sc, checked, sorted(set(outside)), other


# ---------------------------------------------------------------------------------------- main

def wide(t, rx):
    """Does t contain a concatenation symbol other than a binary pair?"""
    return isinstance(t, S.App) and (bool(rx.match(t.f)) or any(wide(x, rx) for x in t.args))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model')
    ap.add_argument('--conc', default=r'^func\d+$')
    ap.add_argument('--rounds', type=int, default=1)
    ap.add_argument('--max-pairs', type=int, default=2_000_000)
    ap.add_argument('--max-paths', type=int, default=20000)
    ap.add_argument('--rules', action='store_true')
    ap.add_argument('--engine', choices=('flow', 'pool'), default='flow',
                    help='flow: the may-unify closure of scf_flow.py (default); pool: the original bounded '
                         'saturation, which is unsound (test/tamarin-prover/SCF-Soundness/) and kept to reproduce '
                         'earlier results')
    a = ap.parse_args()
    S.ENGINE = a.engine
    conc_re = re.compile(r'^tup\d+$|' + a.conc)
    try:
        model = Model(open(a.model, encoding='utf-8').read())
        S.THEORY_HEADS.update(model.eqsyms)
        ex = Exec(model, conc_re, a.max_paths)
        ex.run(model.process, {}, {}, [], [], [], 'process')
        slots, checked, outside, other = slots_and_scope(model, ex)
    except PVError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(2)
    # one rule per path, named after its role (the innermost process macro), so that a pattern that
    # several paths of one role share counts once, as one rule does in scf_check.py
    rules = []
    for k, (s, prem, act, concl, site) in enumerate(ex.paths):
        res = lambda fs: [S.Fact(f.name, tuple(S.resolve(x, s) for x in f.args), f.persistent) for f in fs]
        rules.append(S.Rule(site.split('/')[-1], res(prem), res(act), res(concl)))
    rules = [r for r in rules if r.prem or r.act or r.concl]
    if a.rules:
        for r in rules:
            print(f'{r.name}: {r.prem} --[ {r.act} ]-> {r.concl}')
    uses_conc = any(S.contains_conc(x, conc_re) for r in rules for f in r.prem + r.act + r.concl for x in f.args)
    res = S.run(rules, conc_re, a.rounds, a.max_pairs, slots)
    print(f'model: {a.model}')
    print(f'process paths: {len(rules)} in {len({r.name for r in rules})} roles; opaque patterns: {res["opaque_patterns"]}; '
          f'pool after saturation: {res["pool"]}; pairs checked: {res["pairs_checked"]}')
    if not uses_conc:
        print('WARNING: no native tuple or concatenation symbol occurs, so there is nothing to compare')
    elif not any(wide(x, re.compile(r'^tup(?!2$)\d+$|' + a.conc)) for r in rules for f in r.prem + r.act + r.concl for x in f.args):
        print('NOTE: only binary pairs occur (pair/2 or 2-tuples): this is the pair model itself')
    if res['unchecked_theory_terms']:
        print(f'WARNING: {len(res["unchecked_theory_terms"])} subterms under equational symbols contain '
              f'concatenation and were abstracted:')
        for w, t in res['unchecked_theory_terms'][:10]:
            print(f'   {w}: {t}')
    print(f'queries and lemmas: {checked} checked for attacker polarity, {len(outside)} not knowledge-positive'
          + (f', {len(other)} not trace properties' if other else ''))
    for n in outside:
        print(f'   not knowledge-positive (attacker atom negative in a counterexample): {n}')
    for n in other:
        print(f'   not covered: {n}')
    scope = 'on knowledge-positive properties' + (', which excludes the queries listed above' if outside or other else '')
    if a.engine == 'flow':
        import scf_flow
        res['unchecked_theory_terms'] = []          # printed above
        sys.exit(scf_flow.report(res, scope))
    open_c = [c for c in res['confusions'] if not c['covered_by']]
    if not res['confusions']:
        print(f'RESULT: structure-confusion free (SCF) -- flat and pair models are attack-equivalent {scope}')
        sys.exit(0)
    print(f'RESULT: {len(open_c)} uncovered structure confusion(s) (+{len(res["confusions"]) - len(open_c)} covered) '
          f'-- the flat model may miss attacks:')
    roots = {}
    for c in open_c:
        roots.setdefault((c['rule1'], c['rule2']), c)
    for c in list(roots.values())[:20]:
        print(f' - [{c["rule1"]}] {c["term1"]}\n   [{c["rule2"]}] {c["term2"]}\n'
              f'   {c["reason"]}; pair instance: {c["pair_instance"]}')
    sys.exit(1)


if __name__ == '__main__':
    main()
