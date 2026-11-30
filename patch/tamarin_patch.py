#!/usr/bin/env python3
"""Apply the transparent-constructor patch to the source code of Tamarin Prover 1.10.0.

Usage:
  python3 tamarin_patch.py [TAMARIN_ROOT]            apply the patch
  python3 tamarin_patch.py [TAMARIN_ROOT] --dry-run  show what would change, write nothing
  python3 tamarin_patch.py [TAMARIN_ROOT] --revert   restore the original files

TAMARIN_ROOT is the directory that holds tamarin-prover.cabal. Without it, the script asks.

Each Haskell file next to this script is a complete patched copy of one file of Tamarin 1.10.0
(git tag 1.10.0), and replaces it. Before writing anything, the script checks every target against
the checksums below, and changes nothing if one is neither the original nor the patched version, as
in another Tamarin version or a tree with local changes. Originals are kept as <file>.orig, for
--revert. Running it twice is harmless.

The changes to tuple symbols only act on symbols listed at run time. Each listed symbol needs a
projection for every argument, marked [destructor] in the model. transparent_prep.py, next to this
script, finds those symbols, marks their projections, and prints the list:
  SYMBOLS=$(python3 transparent_prep.py model.spthy marked.spthy)
  TAMARIN_TRANSPARENT=$SYMBOLS tamarin-prover --prove marked.spthy
It only applies to models that use pattern matching: it stops if anything but the declarations applies
a projection, such as a rule, lemma, restriction, macro or SAPIC+ process.

Without the variable the patched binary behaves like stock, except that it never precomputes a KU source
for a [destructor] symbol, so theories that declare destructors (including the dest-* builtins) can differ.

The Haskell files are modified versions of Tamarin Prover files, under the GNU GPL version 3 (see LICENSE).
"""
import argparse
import hashlib
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# (path from the Tamarin root, SHA-256 of the 1.10.0 file, SHA-256 of the patched file)
FILES = [
    ('lib/term/src/Term/Positions.hs',
     'fbf3a212b13e8d981284ec6074e465b441b4b1e69bab3a432e5e28b4a8272cbf',
     '3871eddd1ed7621d1e53d3480515c48936625a059c1bf3d0057e2a822bf933b4'),
    ('lib/term/src/Term/Term.hs',
     '3be011854071d388809df2f313747532d051e85ab4711cc356c0c5091a301780',
     'cab99d8c0e4fc3c80377510fe24fceeed772c9a27fdfa601263a6fcdcde0fa71'),
    ('lib/theory/src/OpenTheory.hs',
     'eda6e5b976ae8a254f0b9def5bca609d62bb348f9f2f9b7be46788cb703044c2',
     '1a36b263abf0ef4844d157dbde14c690d8f8d3abb2e6c0a5e40b361ff693aabf'),
    ('lib/theory/src/Theory/Constraint/Solver/Goals.hs',
     '99090e8febd93245ff8fe882aec23544956e0759bd523be8c0ffb0c94a3aaf65',
     'e3e7c6ae3769d7a82152056c3255cfaa1695268ac1566ab905d2805e4ee79753'),
    ('lib/theory/src/Theory/Constraint/Solver/Reduction.hs',
     'd35cd384993050e5d24c33afa79be18ec65d4dac469ba5e2e54de26bc3147f18',
     'd5edd317f7b1180c25781a57f5649cb036a815fe80f2a2033a9d6176407ca311'),
    ('lib/theory/src/Theory/Constraint/Solver/Sources.hs',
     'c65e99b60bab29f7aa38b7edc4365da3ec1488b483a40126916b388e61963a57',
     '0bd883b52e928a034d3fb23fd3fb1101106f2e82a70f8e5ada1c9162f6fc82d1'),
    ('lib/theory/src/Theory/Constraint/System.hs',
     'c7de083b22bee61414a6e2b96aca9f7868d4d524d9c4204653552a68acbff2ba',
     'd85ad632e4504691ae451bfb0609be0082f38d7957223f22b8b768cabd3b1c56'),
]


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def choose_root(arg):
    if arg is None:
        try:
            arg = input('Root of the Tamarin Prover source code: ').strip().strip('"\'')
        except EOFError:
            sys.exit('error: no Tamarin root given')
    root = os.path.abspath(os.path.expanduser(arg))
    if not os.path.isfile(os.path.join(root, 'tamarin-prover.cabal')):
        sys.exit(f'error: {root} is not the root of the Tamarin source code (no tamarin-prover.cabal)')
    return root


def state(path, original, patched):
    if not os.path.isfile(path):
        return 'missing'
    digest = sha256(path)
    return {original: 'original', patched: 'patched'}.get(digest, 'different')


def replace(target, source):
    """Replaces target with a copy of source, in one step, keeping target's permissions."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), prefix='.tamarin_patch.')
    os.close(fd)
    try:
        shutil.copyfile(source, tmp)
        shutil.copymode(target, tmp)
        os.replace(tmp, target)
    except BaseException:
        os.unlink(tmp)
        raise


def apply_patch(root, dry_run):
    plan = []
    for rel, original, patched in FILES:
        source = os.path.join(HERE, os.path.basename(rel))
        if not os.path.isfile(source) or sha256(source) != patched:
            sys.exit(f'error: {source} is missing or was edited, so it is not the expected patched file')
        plan.append((rel, source, state(os.path.join(root, rel), original, patched)))
    bad = [(rel, st) for rel, _, st in plan if st in ('missing', 'different')]
    if bad:
        for rel, st in bad:
            print(f'  {st:9} {rel}', file=sys.stderr)
        sys.exit('error: this patch needs the unmodified files of Tamarin 1.10.0. Nothing was changed.')
    todo = [(rel, source) for rel, source, st in plan if st == 'original']
    for rel, _, st in plan:
        print(f'  {"already patched" if st == "patched" else "would patch" if dry_run else "patching":15} {rel}')
    if dry_run or not todo:
        print('Nothing was changed.' if dry_run else 'Already patched, nothing to do.')
        return
    for rel, source in todo:
        target = os.path.join(root, rel)
        if not os.path.exists(target + '.orig'):
            shutil.copy2(target, target + '.orig')
        replace(target, source)
    print(f"""Patched {len(todo)} files in {root}. The originals are saved as <file>.orig.
Next, build it, with the binary in its own directory so an installed Tamarin stays as it is:
  cd {root} && stack build --copy-bins --local-bin-path patched-bin
To use it, see the usage notes at the top of this script.""")


def revert(root, dry_run):
    plan = []
    for rel, original, patched in FILES:
        target = os.path.join(root, rel)
        st = state(target, original, patched)
        if st == 'original':
            plan.append((rel, None))
            continue
        backup = target + '.orig'
        if st != 'patched' or not os.path.isfile(backup) or sha256(backup) != original:
            sys.exit(f'error: cannot restore {rel}: it is {st}, and needs its unmodified .orig. Nothing was changed.')
        plan.append((rel, backup))
    for rel, backup in plan:
        print(f'  {"already original" if backup is None else "would restore" if dry_run else "restoring":16} {rel}')
    if dry_run:
        print('Nothing was changed.')
        return
    for rel, backup in plan:
        if backup is not None:
            replace(os.path.join(root, rel), backup)
            os.unlink(backup)
    print(f'{root} has the original files of Tamarin 1.10.0 again.')


def main():
    parser = argparse.ArgumentParser(description='Apply the transparent-constructor patch to Tamarin Prover 1.10.0.')
    parser.add_argument('root', nargs='?', metavar='TAMARIN_ROOT', help='directory holding tamarin-prover.cabal')
    parser.add_argument('--dry-run', action='store_true', help='show what would change, write nothing')
    parser.add_argument('--revert', action='store_true', help='restore the original files')
    args = parser.parse_args()
    root = choose_root(args.root)
    (revert if args.revert else apply_patch)(root, args.dry_run)


if __name__ == '__main__':
    main()
