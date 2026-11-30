# SCF: checkers for structure-confusion freeness

A flat concatenation encoding writes a message of n fields with one symbol per arity
(`func2(a, b)`, `func3(a, b, c)`, ...). The model with right-nested pairs can have an attack that
the flat model lacks: with pairs, `<a, b, c>` also matches the pattern `<a, y>`; `func3(a, b, c)`
never matches `func2(a, y)`. Such a pair of terms is a *structure confusion*.

The tools in this folder

1. decide statically whether a flat model can have a structure confusion (Tamarin, ProVerif and
   Maude-NPA front ends);
2. check that a flat Tamarin model is the mechanical re-encoding of its pair model and nothing else;
3. check the two hypotheses of the argument used for the Maude-NPA models (sorted variables, format map).

```
scf/
  *.py          the tools
  format-maps/  the format maps that npa_sorted.py checks (one per Maude-NPA case study)
  scripts/      one shell script per experiment
  results/      what the scripts printed and wrote
```

## Requirements

`python3` (standard library only; run with 3.13), `tamarin-prover` 1.10.0 with `maude` 3.5 on the
`PATH`, and `proverif` 2.05 for `scripts/sapic-rerun.sh` only. Maude-NPA is not needed: the
Maude-NPA front end reads the specification as text.

## Tools

| File | What it does |
|---|---|
| `scf_check.py` | SCF check of a Tamarin theory. Also the parser and term library of the other tools. |
| `scf_flow.py` | The engine (flow closure). Used by the three front ends; not called directly. |
| `pv_scf.py` | SCF check of a ProVerif model (native tuples are the flat encoding). |
| `npa_scf.py` | SCF check of a Maude-NPA specification written with `fN` symbols. |
| `spthy_encode.py` | Re-encodes a pair theory: `--mode variadic` (`funcN`) or `--mode headtail`. |
| `encode_validate.py` | Translation validation: is `FLAT.spthy` the theory `PAIR.spthy` up to the encoding? |
| `npa_sorted.py` | Maude-NPA: sortedness of a specification; typed-format specification against the Gather specification under a format map. |
| `scf_complete.py` | Adds the confusion instances to a flat theory (completion). Produced the `VariadicSymbol-Completed.spthy` models. |
| `scf_selftest.py` | Regression test: 31 expected verdicts. Run it after changing a tool. |
| `scf_census.py` | Runs the check on every flat model of the repository. |
| `scf_fuzz.py` | Differential test against Tamarin on random toy protocols. |

The tools import each other by name, so they must stay in one directory.

```
python3 scf/scf_check.py MODEL.spthy [--conc REGEX] [--theory auto|optimistic|conservative] [--no-shapes] [--engine flow|pool]
python3 scf/pv_scf.py    MODEL.pv
python3 scf/npa_scf.py   SPEC.maude  [--conc REGEX]
python3 scf/encode_validate.py PAIR.spthy FLAT.spthy [--conc REGEX]
python3 scf/npa_sorted.py SPEC.maude
python3 scf/npa_sorted.py TYPED.maude --maps-to GATHER.maude --rules scf/format-maps/NAME.map
```

`--conc` names the concatenation symbols. The default is `^func\d+$` for Tamarin and ProVerif and
`^f\d+$` for Maude-NPA; `test/tamarin-prover/DummyProtocol` needs `--conc '^f$'`. A symbol that
matches `--conc` but has no projections is refused: it is an ordinary function symbol, not a
concatenation.

### Verdicts

| Exit code | `RESULT:` line | Meaning |
|---|---|---|
| 0 | `structure-confusion free (SCF)` | No confusion. The flat and the pair model have the same attacks on knowledge-positive properties (see the limits below). |
| 1 | `N uncovered structure confusion(s)` | The pair model may have an attack that the flat model lacks. The confusions are listed. |
| 2 | `not certified` | The model could not be checked, e.g. a rule applies a projection of a concatenation symbol. |
| 3 | `SCF up to completion` | Every confusion is matched by an added instance. This is **not** a certificate. |

### What a verdict certifies

- Exit code 0 is the hypothesis of the theorem "Pair attacks lift"; `npa_sorted.py` checks the
  hypotheses of the theorem "Fully sorted protocols". The two statements and their proofs are in
  the paper's appendix. They are proofs on paper; no tool here checks them.
- The proof of the first theorem covers the standard primitives (symmetric and asymmetric
  encryption, signatures, hashes). Subterms headed by XOR, Diffie-Hellman or AC symbols are
  abstracted; the abstraction is not proved. `--theory conservative` is the most pessimistic setting.
- Only knowledge-positive properties are covered. The checker lists the lemmas that are not.
- Completion (exit code 3) is not proved.

## Models

The scripts read these files, relative to the repository root.

| Path | Content |
|---|---|
| `test/tamarin-prover/<Protocol>/` | `Built-In.spthy` (pairs), `VariadicSymbol.spthy`, `HeadTail.spthy`. Protocols: `HPQTLS`, `PQ3`, `PQ3-Full`, `5G-AKA-BindingChannel/{Heuristics,NoHeuristics}`, `5G-AKA-Full`, `DummyProtocol`, `KU-Conclusion`, and the confusion benchmark `OtwayRees`, `ISO9798-2-1`, `NeumanStubblebine` (with `VariadicSymbol-Completed.spthy`). |
| `test/tamarin-prover/SAPIC/<model>/`, `test/proverif/SAPIC/<model>/` | The 15 SAPIC+ models and their ProVerif exports. |
| `test/proverif/OtwayRees/` | `Built-In.pv`, `VariadicSymbol.pv`. |
| `test/maude-npa/<Protocol>/` | `Gather.maude`, `VariadicSymbol.maude` (typed formats), `VariadicUntyped.maude` (one `fN` per arity, sort `Msg`). `OtwayRees` has `Gather` and `VariadicUntyped`. |
| `src/HPQTLS-{Gather,VariadicSymbol,VariadicUntyped}.maude` | HPQTLS in Maude-NPA. |

## Experiments

Every script prints a report; `scripts/run_all.sh [NAME ...]` stores it as `results/NAME.txt`.
Run from any directory. The results in `results/` are the run of 2026-11-11.

| Script | What it runs | Time | Results | Outcome |
|---|---|---|---|---|
| `selftest.sh` | 31 expected verdicts of the three front ends | 1 min | `selftest.txt` | 31 of 31 hold |
| `soundness.sh` | Tamarin and both engines on `SCF-Soundness/` | 2 s | `soundness.txt` | In each family the lemma is falsified with pairs and verified with `funcN`; the pool engine says SCF, the flow engine reports 1 confusion |
| `census.sh` | The check on every flat model (49 runs) | 3 min | `census.txt`, `census.tsv`, `scf-check/` (full output per model) | see below |
| `encode-validate.sh` | Translation validation of 56 flat models | 7 min | `encode-validate.txt` | 49 pass; the 7 failures are the expected ones (below) |
| `npa-sorted.sh` | Sortedness and format map of the four Maude-NPA case studies | 1 s | `npa-sorted.txt` | HPQTLS, Diffie-Hellman, DummyProtocol: deeply sorted. AmendedNeedhamSchroeder: not fully sorted (2 variables of sort `Msg`). The four typed specifications equal their Gather specification under the map |
| `sapic-rerun.sh` | Tamarin and ProVerif on `SAPIC-Reencoded/{nsl-no_as-untagged,OTP}`, three encodings | 1 min | `sapic-rerun.txt`, `sapic-rerun/` (logs) | Same verdicts in the three encodings, except `source` of `nsl-no_as-untagged` (verified with pairs, falsified otherwise). ProVerif rejects the export of `OTP` in every encoding (type error) |
| `fuzz.sh` | 400 random toy protocols, seed 2026: Tamarin on both encodings against the checker | 20 min | `fuzz.txt` | 82 protocols have an attack only with pairs; the flow engine flags all 82, the pool engine certifies 17 of them. No protocol has an attack only with `funcN` |

Census (`results/census.tsv`):

| Model | Verdict |
|---|---|
| `PQ3-Full`, `5G-AKA-Full`, `HPQTLS-Reencoded`, `DummyProtocol` | no confusion |
| `5G-AKA-Full` with `--theory conservative` | 6 confusions |
| `HPQTLS` (hand-written) | SCF vacuously: the model has no concatenation left to compare |
| Maude-NPA `VariadicUntyped.maude` (HPQTLS, AmendedNeedhamSchroeder, Diffie-Hellman, DummyProtocol) | no confusion |
| Tamarin `OtwayRees`, `ISO9798-2-1`, `NeumanStubblebine` | 2, 1 and 3 confusions (the benchmark is built to have them) |
| `OtwayRees` in ProVerif and in Maude-NPA | 2 and 3 confusions |
| Tamarin `VariadicSymbol-Completed.spthy` | `OtwayRees`, `ISO9798-2-1`: exit code 3. `NeumanStubblebine`: 5 confusions (the completion, bounded to chains of 4, adds 8 instances) |
| SAPIC+ (15 models, Tamarin front end) | 6 no confusion, 8 with confusions, `AKE` not certified |
| SAPIC+ (15 models, ProVerif front end) | 6 no confusion, 7 with confusions, 2 without a result (`ssh-without-forwarding`, `5G_AKA`); it agrees with the Tamarin front end on the 12 models where both give a verdict |

One model is expected to fail `encode-validate.sh`: the hand-written `HPQTLS/VariadicSymbol.spthy`.
The Variadic and Head-and-Tail files of `SAPIC/5G_AKA`, `SAPIC/OTP` and `SAPIC/nsl-no_as-untagged` are the
re-encodings of `SAPIC-Reencoded/`.
