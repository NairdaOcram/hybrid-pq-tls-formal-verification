#!/usr/bin/env python3
"""Summarize every result under results/: verdict, time and peak memory, one section per tool.

Usage, from the repository root (Python 3.8 or later, standard library only):

    python3 tools/summarize_results.py                    every result
    python3 tools/summarize_results.py --tool tamarin     one tool: maude-npa, tamarin, proverif, scf
    python3 tools/summarize_results.py --grep HPQTLS      only the results whose path contains HPQTLS
    python3 tools/summarize_results.py --latex            verdict, time and memory as the cells of the paper's tables
    python3 tools/summarize_results.py --tsv              tab-separated, for a spreadsheet

Time is measured by /usr/bin/time -v and given in hours.
"""
import argparse
import collections
import lzma
import math
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
HEAD, TAIL = 4 << 20, 16 << 20

ELAPSED = re.compile(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([\d:.]+)')
USER = re.compile(r'User time \(seconds\): ([\d.]+)')
PROC = re.compile(r'processing time: ([\d.]+)s')
ORACLE = re.compile(r'>{20,} START INPUT\n.*?>{20,} END (?:Oracle|Tactic) call\n\n?', re.S)
MAXRSS = re.compile(r'Maximum resident set size \(kbytes\): (\d+)')
EXIT = re.compile(r'Exit status: (\d+)')
LEMMA = re.compile(r'^\s+(\S+) \((all-traces|exists-trace)\): (verified|falsified - found trace|analysis incomplete) '
                   r'\((\d+) steps\)', re.M)
PROBLEM = re.compile(r'^(?:Warning: .*unable to locate file.*|.*openFile: does not exist.*|.*: not found|'
                     r".*can't open file.*|.*Permission denied.*|Traceback.*|ERROR: .*|.*parameter (?:null or )?not set.*)$", re.M)


def read(path):
    """The whole file, or its first 4 MB and last 16 MB (verdicts and /usr/bin/time are at the end)."""
    if path.endswith('.xz'):
        head, tail = b'', collections.deque()
        size = 0
        with lzma.open(path) as f:
            while True:
                chunk = f.read(1 << 22)
                if not chunk:
                    break
                if len(head) < HEAD:
                    head += chunk[:HEAD - len(head)]
                tail.append(chunk)
                size += len(chunk)
                while sum(map(len, tail)) - len(tail[0]) > TAIL:
                    tail.popleft()
        data = head + b'\n' + b''.join(tail) if size > HEAD + TAIL else b''.join(tail)
    else:
        size = os.path.getsize(path)
        with open(path, 'rb') as f:
            if size <= HEAD + TAIL:
                data = f.read()
            else:
                data = f.read(HEAD) + b'\n'
                f.seek(size - TAIL)
                data += f.read()
    text = data.decode('utf-8', 'replace')
    # the oracle and tactic traces Tamarin writes to stderr can land in the middle of a line of its summary
    return ORACLE.sub('', text) if 'START INPUT' in text else text


def seconds(clock):
    parts = [float(x) for x in clock.split(':')]
    return sum(p * 60 ** k for k, p in enumerate(reversed(parts)))


def ehours(sec, latex=False):
    if sec is None:
        return '-'
    h = sec / 3600
    if h <= 0:
        return r'\ee{0.00}{0}' if latex else '0'
    e = math.floor(math.log10(h))
    m = round(h / 10 ** e, 2)
    if m >= 10:
        m, e = m / 10, e + 1
    return rf'\ee{{{m:.2f}}}{{{e}}}' if latex else f'{m:.2f}e{e}'


def gib(kb):
    return '-' if kb is None else f'{kb / 1048576:.2f}'


def tool_of(rel, text):
    if 'reduce in MAUDE-NPA' in text or 'Maude-NPA Version' in text:
        return 'maude-npa'
    if '== Verdicts' in text and 'Horn clauses' in text:
        return 'proverif'
    if '/scf-check/' in rel or '/scf-complete/' in rel or re.search(r'^RESULT: ', text, re.M):
        return 'scf'
    if 'maude tool:' in text or 'summary of summaries' in text or '[Theory ' in text or 'tamarin-prover' in text[:4096] \
            or 'theory ' in text[:4096]:
        return 'tamarin'
    if '/proverif' in rel or re.search(r'^(RESULT |Error)', text, re.M):
        return 'proverif'
    return 'other'


def script_of(rel, text):
    """The script that produced the file: the one /usr/bin/time ran, or the one a rebuilt file names."""
    m = re.search(r'Command being timed: "\.?/?(scripts/[^"]+\.sh)"', text) or \
        re.search(r'not produced by running (scripts/\S+\.sh)', text)
    path = m.group(1) if m else 'scripts/' + rel[len('results/'):-len('.txt')] + '.sh'
    p = os.path.join(ROOT, path)
    return open(p, errors='replace').read() if os.path.exists(p) else ''


def common(text):
    t = ELAPSED.findall(text)
    u = USER.findall(text)
    m = MAXRSS.findall(text)
    x = EXIT.findall(text)
    notes = []
    if 'NOTE: this file was rebuilt from a saved log' in text:
        notes.append('rebuilt from log')
    notes += sorted({p.strip()[:90] for p in PROBLEM.findall(text)})
    return dict(sec=seconds(t[-1]) if t else None, user=float(u[-1]) if u else None, proc=None, kb=int(m[-1]) if m else None,
                exit=int(x[-1]) if x else None, notes=notes)


def maude_npa(rel, text):
    att, rows = None, []
    for seg in text.split('reduce in MAUDE-NPA : ')[1:]:
        m = re.match(r'summary\((\d+), ?(\d+)\) \.', seg)
        if not m:
            continue
        r = re.search(r'result Summary: States>> (\d+) Solutions>> (\d+)', seg.split('reduce in')[0])
        if r:
            att = m.group(1)
            rows.append((int(m.group(2)), int(r.group(1)), int(r.group(2))))
    if not rows:
        guided = re.search(r'reduce in MAUDE-NPA : initials\[', text)
        if guided:
            found = re.search(r'^result \w*System\w*: <', text, re.M)
            return [dict(item='guided path', verdict='initial state reached' if found else 'no initial state',
                         cells=None, count='-')]
        return [dict(item='', verdict='no summary', cells=None, count='-')]
    first = next((d for d, _, sol in rows if sol > 0), None)
    last, st, sol = rows[-1]
    done = st == sol
    states = sum(s for _, s, _ in rows)
    if first is not None:
        verdict, latex = (f'found {first} {{{last}}}', rf'\found{{{first}}}{{{last}}}') if done else \
                         (f'found {first}, interrupted {{{last}}}', rf'\foundint{{{first}}}{{{last}}}')
    else:
        verdict, latex = (f'none {{{last}}}', rf'\nosol{{{last}}}') if done else \
                         (f'unknown {{{last}}}', rf'\unknown{{{last}}}')
    return [dict(item=f'attack {att}', verdict=verdict, cells=latex, count=str(states))]


def tamarin(rel, text, info):
    script = script_of(rel, text)
    m = re.search(r'--prove(?:=(\S+))?', script)
    target = None if not m else (m.group(1) or '*')
    lemmas = []
    if 'summary of summaries' in text:
        block = text[text.rindex('summary of summaries'):]
        lemmas = LEMMA.findall(block)
        proc = PROC.findall(block)
        info['proc'] = float(proc[-1]) if proc else None
    if '--precompute-only' in script or (not lemmas and 'Raw sources:' in text):
        raw = re.search(r'Raw sources: (\d+) cases, (.*)', text)
        ref = re.search(r'Refined sources: (\d+) cases, (.*)', text)
        v = 'precompute: ' + (f'raw {raw.group(1)}, refined {ref.group(1)} sources ({ref.group(2).strip()})'
                              if raw and ref else 'no source counts')
        return [dict(item='', verdict=v, cells=None, count='-')]
    limit = re.search(r'\btimeout (\d+) ', script)
    at_limit = bool(limit and info['sec'] and info['sec'] >= 0.98 * int(limit.group(1)))
    reason = 'heap' if re.search(r'[Hh]eap exhausted|heap overflow', text) else \
             'out of memory' if 'tamarin-prover: out of memory' in text else \
             'killed' if re.search(r'^Killed$|Command terminated by signal', text, re.M) else \
             'timeout' if at_limit or info['exit'] == 124 or 'status 124' in text or 'reached its time limit' in text else \
             'terminated' if re.search(r'^Terminated$', text, re.M) else \
             'no verdict'

    def wanted(name):
        if target in (None, '*'):
            return True
        return name == target or (target.endswith('*') and name.startswith(target[:-1]))

    out = []
    for name, kind, verdict, steps in lemmas:
        if not wanted(name) or (target is None and verdict == 'analysis incomplete' and steps == '1'):
            continue
        if verdict == 'verified':
            out.append(dict(item=name, verdict='V', cells=rf'{{\color{{CustomGreen}}\scriptsize \Checkmark}} & {steps}',
                            count=steps))
        elif verdict.startswith('falsified'):
            out.append(dict(item=name, verdict='F', cells=rf'{{\color{{red}}\scriptsize \XSolid}} & {steps}',
                            count=steps))
        else:
            out.append(dict(item=name, verdict='? incomplete', cells=None, count=steps))
    if not out:
        names = [target] if target not in (None, '*') else ['all lemmas']
        out = [dict(item=n, verdict=f'? {reason}', cells=None, count='-') for n in names]
    if any(o['verdict'].startswith('?') for o in out) and reason != 'no verdict':
        for o in out:
            if o['verdict'] == '? incomplete' and o['count'] == '1':
                o['verdict'], o['count'] = f'? {reason}', '-'
    if re.search(r'WARNING: \d+ wellformedness check', text):
        info['notes'].append('wellformedness warning')
    return out


def proverif(rel, text):
    if '== Verdicts' in text:
        same = re.search(r'Same verdicts in all three models: (\S+)', text)
        ident = len(re.findall(r'=> identical', text))
        other = len(re.findall(r'other differences', text))
        return [dict(item='clause comparison', verdict=f'same verdicts: {same.group(1) if same else "?"}; '
                     f'{ident} comparisons identical, {other} with other differences', cells=None, count='-')]
    out = []
    for q, v in re.findall(r'^RESULT (.*) (is true|is false|cannot be proved)\.?\s*$', text, re.M):
        v = {'is true': 'true', 'is false': 'false', 'cannot be proved': '? cannot be proved'}[v]
        out.append(dict(item=q[:70], verdict=v, cells=None, count='-'))
    if not out:
        err = re.search(r'^Error: (.*)$', text, re.M)
        out = [dict(item='', verdict=f'error: {err.group(1)[:60]}' if err else 'no result', cells=None, count='-')]
    return out


def scf(rel, text):
    m = re.search(r'^RESULT: (.*?)(?: --|$)', text, re.M)
    if m:
        return [dict(item='', verdict=m.group(1).strip(), cells=None, count='-')]
    m = re.search(r'added (\d+) confusion instance\(s\)', text)
    if m:
        left = re.search(r'^RESULT: (.*?)(?: --|$)', text, re.M)
        return [dict(item='completion', verdict=f'added {m.group(1)} instance(s)', cells=None, count=m.group(1))]
    err = re.search(r'^(ERROR: .*|.*Error.*)$', text, re.M)
    return [dict(item='', verdict=f'error: {err.group(1)[:70]}' if err else 'no result', cells=None, count='-')]


SECTIONS = [('maude-npa', 'Maude-NPA'), ('tamarin', 'Tamarin'), ('proverif', 'ProVerif'), ('scf', 'SCF checker'),
            ('other', 'Other')]
COUNT = {'maude-npa': 'states', 'tamarin': 'steps', 'proverif': '', 'scf': '', 'other': ''}


def pick_time(r, mode):
    if mode == 'user' or (mode == 'paper' and r['tool'] == 'maude-npa'):
        return r['user'] if r['user'] is not None else r['sec']
    if mode == 'paper' and r['tool'] == 'tamarin' and r.get('proc') is not None:
        return r['proc']
    return r['sec']


def collect(results, grep):
    rows = []
    files = []
    for d, ds, fs in os.walk(results):
        ds.sort()
        for f in sorted(fs):
            if f.endswith('.txt') or f.endswith('.txt.xz'):
                files.append(os.path.join(d, f))
    for path in files:
        rel = os.path.relpath(path, ROOT).replace(os.sep, '/')
        if path.endswith('.xz'):
            rel = rel[:-3]
        if grep and grep not in rel:
            continue
        if path.endswith('.xz'):
            print(f'reading {rel}.xz ...', file=sys.stderr)
        text = read(path)
        tool = tool_of(rel, text)
        info = common(text)
        if tool == 'maude-npa':
            items = maude_npa(rel, text)
        elif tool == 'tamarin':
            items = tamarin(rel, text, info)
        elif tool == 'proverif':
            items = proverif(rel, text)
        elif tool == 'scf':
            items = scf(rel, text)
        else:
            items = [dict(item='', verdict='not recognised', cells=None, count='-')]
        name = rel[len('results/'):-len('.txt')]
        for k, it in enumerate(items):
            rows.append(dict(tool=tool, protocol=name.split('/')[0], name=name if k == 0 else '', path=name,
                             first=k == 0, **it, **info))
    return rows


def kind(tool, verdict):
    """The verdict without its numbers, for the totals line."""
    if verdict.startswith('error'):
        return 'error'
    if tool == 'scf':
        if 'uncovered structure confusion' in verdict:
            return 'confusions'
        if verdict.startswith('added'):
            return 'completion'
    if tool == 'tamarin' and verdict.startswith('precompute'):
        return 'precompute'
    if tool == 'proverif' and verdict.startswith('same verdicts'):
        return 'clause comparison'
    return re.sub(r'\s*[\d{].*', '', verdict).strip() or verdict


def table(rows, header):
    widths = [max(len(str(r[i])) for r in rows + [header]) for i in range(len(header))]
    line = lambda r: '  '.join(str(c).ljust(w) for c, w in zip(r, widths)).rstrip()
    return [line(header), line(['-' * w for w in widths])] + [line(r) for r in rows]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--tool', choices=[k for k, _ in SECTIONS])
    ap.add_argument('--grep', help='only the results whose path contains this text')
    ap.add_argument('--latex', action='store_true', help="verdict, time and memory as the paper's table cells")
    ap.add_argument('--tsv', action='store_true', help='tab-separated output')
    ap.add_argument('--time', choices=['paper', 'wall', 'user'], default='paper',
                    help='paper (default): user time for Maude-NPA, wall-clock time otherwise')
    ap.add_argument('results', nargs='?', default=os.path.join(ROOT, 'results'))
    a = ap.parse_args()
    rows = collect(a.results, a.grep)
    if a.tsv:
        print('\t'.join(['tool', 'result', 'item', 'verdict', 'steps_or_states', 'time_h', 'memory_GiB', 'exit', 'notes']))
        for r in rows:
            if a.tool and r['tool'] != a.tool:
                continue
            print('\t'.join([r['tool'], r['path'], r['item'], r['verdict'], r['count'], ehours(pick_time(r, a.time)), gib(r['kb']),
                             str(r['exit']), '; '.join(r['notes'])]))
        return 0
    for key, title in SECTIONS:
        sel = [r for r in rows if r['tool'] == key and (not a.tool or a.tool == key)]
        if not sel:
            continue
        n = len({r['path'] for r in sel})
        measure = 'user CPU' if a.time == 'user' or (a.time == 'paper' and key == 'maude-npa') else \
            'Tamarin processing time (wall-clock without a verdict)' if a.time == 'paper' and key == 'tamarin' else 'wall-clock'
        print(f'\n{"=" * 100}\n{title}: {n} results (time: {measure}, h; memory: max resident set, GiB)\n{"=" * 100}')
        for proto in sorted({r['protocol'] for r in sel}):
            part = [r for r in sel if r['protocol'] == proto]
            out = []
            for r in part:
                t, m = (ehours(pick_time(r, a.time), a.latex), gib(r['kb'])) if r['first'] else ('', '')
                if a.latex:
                    if r['cells']:
                        mid = f"{r['cells']} & {r['count']}" if key == 'maude-npa' else r['cells']
                        cells = f"{mid} & {t} & {m}" if r['first'] else mid
                    else:
                        cells = r['verdict'] if r['verdict'].startswith(('?', 'no', 'error', 'precompute', 'unknown')) and \
                            key == 'tamarin' else f"{r['verdict']} & {r['count']} & {t} & {m}"
                        if key == 'tamarin' and r['verdict'].startswith('?'):
                            cells = ' & '.join([r'{\normalsize ?}'] * 4) + f"   % {r['verdict'][2:]}, {t} h, {m} GiB"
                    out.append([r['name'][len(proto) + 1:] if r['name'] else '', r['item'], cells,
                                '; '.join(r['notes']) if r['first'] else ''])
                else:
                    out.append([r['name'][len(proto) + 1:] if r['name'] else '', r['item'], r['verdict'], r['count'],
                                t, m, '; '.join(r['notes']) if r['first'] else ''])
            header = ['result', 'item', 'cells', 'notes'] if a.latex else \
                ['result', 'item', 'verdict', COUNT[key], 'time (h)', 'mem (GiB)', 'notes']
            print(f'\n-- {proto}')
            print('\n'.join(table(out, header)))
        kinds = collections.Counter(kind(key, r['verdict']) for r in sel)
        print(f'\n{title} totals: ' + ', '.join(f'{v} {k}' for k, v in kinds.most_common()))
    quiet = ('rebuilt from log', 'wellformedness warning')
    problems = [r for r in rows if r['first'] and any(n not in quiet for n in r['notes'])
                and (not a.tool or r['tool'] == a.tool)]
    if problems:
        print(f'\n{"=" * 100}\nResults with an error message: {len(problems)}\n{"=" * 100}')
        for r in problems:
            print(f"{r['path']}: {'; '.join(n for n in r['notes'] if n not in quiet)}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
