# erdos132-six-distance-sets

Code, pattern lists, logs and verification data for

> V. Bakeas, *Planar six-distance sets: a computer-assisted replication of the Szöllősi–Östergård
> classification* (December 2026), `paper/erdos132_six_distance_replication.pdf`.

**Status: unrefereed. The work was done with substantial help from AI models (see below). No professional
mathematician has checked the arguments or the code yet. Corrections are very welcome.**

## What this is

Szöllősi and Östergård (Electron. J. Combin. 27(1) (2020) #P1.23, Theorem 16) proved by computer that a
planar 6-distance set has at most 13 points, and that the regular 13-gon, the regular 12-gon with its
centre and a regular hexagram with its centre are the only 13-point examples. We could not find a public release of their code.
This repository contains an independent replication: all candidate distance patterns with at most six
distances on 4 ... 14 points are generated level by level; a pattern is removed only with an exact
Nullstellensatz certificate (527,992 certificates, re-checked by two separately written checkers); and the
three 13-point systems that remain are solved exactly.

## The result (computer-assisted, relative to assumptions H1-H10)

**Theorem.** (i) Every set of points in R^2 with at most 6 distinct distances has at most 13 points.
(ii) Every 13-point set in R^2 with at most 6 distinct distances has exactly 6 distances and is similar to
the regular 13-gon, the regular 12-gon with its centre, or the regular hexagram with its centre.
(iii) Each of these sets realises exactly one of the three surviving 13-point patterns, and every complex
solution of that pattern's system gives the same set up to similarity.

The assumptions (Section 7 of the paper) are, in short: **H1** the checkers are sound (two separately
written checkers accept all certificates and agree on all tamper tests; no human review); **H2** the
polynomial system is a necessary condition for a planar set; **H3** the generators are complete (written
proofs, two generators, an independent search, equal counts with Szöllősi–Östergård); **H4** the
bookkeeping (hash chain, manifest); **H5** the base level 4; **H6** the "at most 6 colours" convention;
**H7** degenerate cases; **H8** all decisions are exact; **H9** the computations for the three 13-point
sets; **H10** classical facts (Cauchy interlacing, reconstruction from distances, Galois theory of
cyclotomic fields).

## Counts per level (ours = Szöllősi–Östergård, Table 9)

| n | candidates C_n | SzÖ #CGM | certified kills | kept L_n | SzÖ "up to (5)" |
|---|---|---|---|---|---|
| 4 | 25 | 25 | 1 | 24 | 24 |
| 5 | 1,193 | 1,193 | 271 | 922 | 922 |
| 6 | 537,230 | 537,230 | 517,001 | 20,229 | 20,229 |
| 7 | 14,732 | 14,732 | 10,065 | 4,667 | 4,667 |
| 8 | 1,565 | 1,565 | 0 | 1,565 | 1,565 |
| 9 | 635 | 635 | 0 | 635 | - |
| 10 | 228 | 228 | 0 | 228 | - |
| 11 | 62 | 62 | 0 | 62 | - |
| 12 | 15 | 15 | 0 | 15 | - |
| 13 | 3 | 3 | 0 | 3 | - |
| 14 | 0 | 0 | - | - | - |

## Layout

| folder | contents |
|---|---|
| `paper/` | the paper (LaTeX source and PDF) |
| `P03/` ... `P07/` | the scripts (`p0*.py`), pattern lists with hash sidecars, survivor labels, logs, summaries and stage reports, in the same sub-folders as on the author's PC |
| `P07/manifest/` | `manifest.tsv`: every file of the computation (10,345 files, 58.69 GB) with size, SHA-256 and role; `manifest_summary.md` |
| `P07/t1/` | the three leaf certificates of the 13-point systems |
| `P08/` | the P08 scripts (`p08_variants.py`, `p08_make_archive.py`), the Task A log and the P08 report |
| `orchestrator_checks/` | the separate check scripts written by the orchestrating AI instance |
| `certificates_plan.md`, `certificates_hashes/` | the certificate bundles that are archived separately, with their hashes |
| `SHA256SUMS.txt` | SHA-256 of every file in this repository |

Not in this repository: the kill-certificate bundles (53.04 GB, mostly level 6), the Cayley-Menger certificates (2.91 GB), run data (per-task
results, journals, chunk files) and every file above 100 MB. They are listed with their SHA-256 in
`P07/manifest/manifest.tsv`; the certificates are archived separately (see `certificates_plan.md`).

## How to reproduce

Python 3.12 (Anaconda), python-flint 0.9.0, sympy 1.14.0, mpmath 1.3.0, numpy, psutil. Every script is
run from its own stage folder, reads its inputs through relative paths (for example `..\P03\C6.txt.gz`),
checks their hashes, writes a log next to itself and ends with `RESULT: PASS` or `RESULT: FAIL <reason>`.
Times are for the author's PC (Windows 10, 8 threads, 16 GB RAM).

| stage | what | main commands | time |
|---|---|---|---|
| P03 | levels 4, 5; generation of C6 | `python p03_n5_certified.py`, `python p03_gen6.py` (see `P03/README_P03.txt`) | minutes |
| P04 | level 6, first pass | `python p04_rank6.py --pilot`, `python p04_rank6.py --go`, `python p04_verify6.py` | about 19.7 h |
| P05 | level-6 recertification, C7 | `python p05_recertify.py --go`, `python p05_verify_recert.py`, `python p05_gen.py --input recert6\L6_v2.txt --out gen7 --controls controls7.txt` | hours |
| P06 | second level-6 recertification, level 7 | `python p06_recertify.py --level 6 --go`, `python p06_rank7.py --go`, `python p06_recertify.py --level 7 --go` | about 15 min (level 7) |
| P06b | levels 8-14 | `python p06b_gen.py --level 8`, `python p06b_rankn.py --level 8 --go`, `python p06b_recertify.py --level 8 --go`, `python p06b_chain.py --auto --from 9` | minutes per level |
| P07 | leaves, second checker, CM path, manifest | `python p07_t1_solve.py`, `python p07_leaves_check.py`, `python p07_check2.py --go`, `python p07_cm.py --go`, `python p07_manifest.py` | 19.7 min, 187 s, 48.9 min, 41.1 min |
| P08 | variant systems of the 13-gon; this folder | `python p08_variants.py`, `python p08_make_archive.py` | minutes |

The exact commands and options of each stage are in its `README_P0x.txt`. Re-checking certificates needs
the certificate archives unpacked into the same folders (see `certificates_plan.md`).

## Use of AI

The work was carried out with substantial help from AI models (Claude, Anthropic). An orchestrator instance
(Claude Opus 5.5) planned the stages, reviewed every report and wrote its own check scripts; worker
instances of Claude wrote all the code, the derivations and the drafts. The author planned and directed
the work, ran all computations on his PC, and checked the results and the references. The second checker
and the Cayley-Menger checker were written without reusing the first checker's code (measured by a
similarity tool), but by the same family of models. No professional mathematician has checked the
arguments or the code yet.

## Licences

* Code (`*.py`): MIT License, file `LICENSE`.
* Data and text (pattern lists, labels, logs, summaries, reports, manifest, certificates, the paper, this
  README): Creative Commons Attribution 4.0 International (CC BY 4.0), file `LICENSE-DATA.md`.

## Citation

See `CITATION.cff`. Repository: https://github.com/Bakeas/erdos132-six-distance-sets (archived on Zenodo).

## Credits

Szöllősi and Östergård (the method, Prop. 12 / eq. (5), Theorem 11, Theorem 16, Table 9); Erdős and
Fishburn; Wei; Shinohara; Read and Kaski–Östergård (orderly generation); Buchberger, Gebauer–Möller and
Becker–Weispfenning (Groebner bases); Cayley-Menger and Schoenberg; FLINT / python-flint and SymPy.
See the paper for the full references.

This release: 1044 files, 23.5 MB, built on 2026-12-03.
