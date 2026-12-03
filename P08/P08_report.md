# P08 — The paper, the variant systems of the 13-gon (Task A), a priority re-check (Task C) and the archive builder (Task D)

Worker report, 3 Dec 2026. AI-generated (Claude Opus 5.5, Anthropic). Unrefereed; nothing here has been reviewed by a human. Sandbox: Linux, 2 cores, Python 3.13.18, python-flint 0.9.0, sympy 1.14.0, TeX Live (pdflatex). Nothing public was done and nobody was contacted.

## 0. Verdict

| Task | Result | Label |
|---|---|---|
| A | Ten systems for the R13 pattern (u = 1, v = x1, identity map): our full system; (i) principal 3×3 minors; (ii) principal minors of orders 3 and 4; (iii) CM determinants of the 4-subsets with the base point; (iv) CM determinants of all 4-subsets; (v) three forms of the circle condition; (vi) our full system with base points 0 and 6. **No tested variant has a solution with v² − v + 1 = 0.** Every variant is zero-dimensional; all except two have exactly the 6 solutions of the 13-gon (eliminant in v = SzÖ's sextic), with or without the Rabinowitsch polynomial. The inner-product circle form (SzÖ §3, Prop. 8 with d = 2) has in addition the degenerate point a = (1, …, 1) (multiplicity 7), removed by the Rabinowitsch polynomial; the literal reading "u = 1 as an off-diagonal entry of a unit-diagonal matrix" has only the degenerate point x = (1, …, 1). | [CODE-VERIFIED] (sandbox; second check by a pure-Python exact evaluation and by sympy) |
| B | `paper/erdos132_six_distance_replication.tex` + `.pdf`, 13 pages, amsart A4, the format of the previous paper; compiled in the sandbox (pdflatex, no errors; two overfull boxes of 1.4 pt and 7.1 pt in tables). Every claim and its source: §2. | — |
| C | Searched erdosproblems.com/132, the web and GitHub (3 Dec). **No replication of SzÖ Theorem 16 or Table 9, no new classification of planar 6-distance sets and no report of an error in SzÖ found.** Two new #132 repositories since 28 Nov (not about Theorem 16), §3. | [CITED] (links) |
| D | `p08_make_archive.py`: tested (a) `--plan-only` on the PC's real `manifest.tsv` and (b) a full build on a mock tree made from the uploaded packages, plus a tamper test. Repository selection from the PC manifest: **997 files, 21.2 MB** (+ manifest, paper, P08 files, generated files: about 1,050 files, about 23 MB). Certificates kept out: **1,923 files, 55.95 GB in 21 folders** (§4). | [CODE-VERIFIED] (sandbox; mock tree) |

## 1. Task A — the R13 system and its variants

### 1.1 What was computed
Script `variant_test/p08_variants.py` (exact arithmetic only; runtime 11.3 min in the sandbox; log `variant_test/reference_p08_variants_sandbox.log`, RESULT: PASS, 42 checks). The pattern is the R13 line of `controls13.txt` (= L13, content fb0a3f12…bb17; checked). For each system:
- flint degrevlex Gröbner basis (`buchberger_naive`); dimension from the leading monomials; number of standard monomials (= number of solutions with multiplicity);
- the eliminant in v (generator of I ∩ Q[v]) by **our own** exact normal-form linear algebra (Fractions), and its factorisation over Z;
- the test I + ⟨v² − v + 1⟩ = ⟨1⟩ (no solution with v² − v + 1 = 0 exactly when this holds); cross-checked against "v² − v + 1 divides the eliminant" (the two tests agree for all 10 systems);
- the Rabinowitsch polynomial: I + ⟨F⟩ for every factor F (x_i, x_i − 1, x_i − x_j); where some factor vanishes, the system with 1 + uQ is solved too.

Second check (different code paths): (1) pure Python (Fractions; no flint, no sympy): every generator of every system vanishes exactly at the regular 13-gon written in Q(c), c = 2cos(2π/13) (ψ checked against Φ13), so the 6 Galois conjugates are solutions (lower bound 6); (2) sympy Gröbner bases of subsets of generators built by sympy itself give zero-dimensional ideals with the same numbers of standard monomials (upper bound). For the full systems the subset is the 220 principal minors.

### 1.2 Results

| system | generators (distinct) | dim | solutions (mult.) | eliminant in v | v² − v + 1 | Rabinowitsch |
|---|---|---|---|---|---|---|
| ref: our full system (base 12) | 8,265 | 0 | 6 | SzÖ sextic | none | removes nothing |
| (i) principal 3×3 minors | 35 | 0 | 6 | SzÖ sextic | none | removes nothing |
| (ii) principal minors, orders 3 and 4 | 92 | 0 | 6 | SzÖ sextic | none | removes nothing |
| (iii) CM, 4-subsets with base point | 35 | 0 | 6 | SzÖ sextic | none | removes nothing |
| (iv) CM, all 4-subsets | 35 | 0 | 6 | SzÖ sextic | none | removes nothing |
| (v-r) circle: rank(rJ − D) ≤ 2 (x1..x5, r) | 1,659 | 0 | 6 | SzÖ sextic | none | removes nothing (r included) |
| (v-a) circle: unit-diagonal Gram matrix in inner products a0..a5 (SzÖ Prop. 8, d = 2) | 1,659 | 0 | 13 = 6 + degenerate point a = (1,…,1) of multiplicity 7 | in a1: (64a⁶ + 32a⁵ − 80a⁴ − 32a³ + 24a² + 6a − 1)(a − 1)² | none (both for v = a1 and for v = (1 − a1)/(1 − a0), a0 ≠ 1) | with it: 6 |
| (v-lit) unit-diagonal matrix with entries 1, x1..x5 | 1,540 | 0 | 6 = the point x = (1,…,1) only | (x1 − 1)² | none | with it: no solution |
| (vi) full system, base point 0 | 8,265 | 0 | 6 | SzÖ sextic | none | removes nothing |
| (vi) full system, base point 6 | 8,265 | 0 | 6 | SzÖ sextic | none | removes nothing |

Also checked: (iii) and (i) are the same ideal (each CM determinant equals the principal minor, ratio 1, for all 220 subsets); the sextic of (v-a) is the minimal polynomial of cos(2π/13), as expected for inner products on the unit circle. I re-ran the orchestrator's `szo_point_test.py` in the sandbox: SzÖ's formulas reduced with v² = v − 1 give (v, −v, 3, 4v − 4, 3 − 8v), which violates 22,200 of 24,310 minors and 140 of 220 principal minors — reproduced. `check_leaves_indep.py` also re-ran: R13: 25 minors → 6 standard monomials, all 24,310 minors vanish, f irreducible — reproduced.

### 1.3 The paragraph for the paper (now in §5.5 of the paper)
> Our system has no such solutions: with u = 1 it has exactly six complex solutions, with or without the Rabinowitsch polynomial, and the leaf certificate proves this. … To see whether a natural variant of the formulation produces such solutions, we computed the complex solution sets, with u = 1 and v = x1, of (i)–(vi) … Every one of these systems is zero-dimensional; each has exactly the six solutions of the 13-gon (the eliminant in v is their sextic), except that the inner-product circle system also has the degenerate point where all inner products are 1 (all points equal; multiplicity 7), which the Rabinowitsch polynomial removes. No tested variant has a solution with v² − v + 1 = 0 … This does not affect the classification, since the discarded solutions are not real; we make no further statement about the computation of [SzÖ].

### 1.4 Reading notes [GAP / not done]
- (v) was ambiguous ("u = 1 and the identity variable map" does not fit a unit-diagonal Gram matrix, whose entries are inner products). I computed three readings: squared-distance form with an extra variable r, the inner-product form (no normalisation possible; v mapped as (1 − a1)/(1 − a0) and also tested literally as a1), and the literal reading. None gives v² − v + 1.
- Not tested (outside the list; a suggestion only): a matrix C without SzÖ's "+δ_ij" term (C_ii = 2G_in − 1), a Gröbner basis computed in a different variable order without saturation, or SzÖ's own matrix G13D with a different base point labelling. We cannot say where their v² − v + 1 comes from, and the paper does not speculate.

## 2. Task B — the paper's claims, each with its label and source

| # | claim in the paper | label | source |
|---|---|---|---|
| 1 | Theorem 1.1 (i)–(iii), stated exactly as P07 §2.7, "computer-assisted; relative to H1–H10" | [PROVED-HERE, conditional on H1–H10] | P06b §7.4, P07 §2.7, accepted by the orchestrator |
| 2 | Table 2 (|C_n|, kills, |L_n| for n = 4…14) = SzÖ Table 9 | [CODE-VERIFIED] (PC) | P08 prompt facts; PC `manifest_summary.md`, `check2/p07_check2.log` |
| 3 | L13 = R13, R12⁺, H13 patterns; C14 = ∅ (two generators) | [CODE-VERIFIED] (PC + sandbox) | P06b §7.2–7.3, manifest ("both") |
| 4 | Labels of L6: 20,186 / 35 / 8; levels 7–13 all proved solvable | [CODE-VERIFIED] (PC) | P08 prompt facts (P06 recert6b); not re-derived by me |
| 5 | Lemma 2.1 (necessity), sub-product argument, Lemma 2.2 (heredity), Lemma 3.1 (superset) | [PROVED-HERE] (short proofs in the paper) | P04 §7, P05 T4(a), P06b §7.4 |
| 6 | Reading of SzÖ Table 9 rows (#CGM = |C_n(L_{n−1})|, "up to (5)" = |L_n|) | [CITED] SzÖ p. 10, p. 13, p. 16 + reading | P06b §7.1 |
| 7 | Two generators agree at n = 6, 7, 8; independent search at 9–14; completeness proofs | [PROVED-HERE] (algorithms, P06b Lemmas A–C) + [CODE-VERIFIED] | P06b §6 |
| 8 | Level-6 run 19.7 h, 49.8 GB; level 7 15 min; recert 75 + 1 | [CODE-VERIFIED] (PC) | prompt facts, manifest |
| 9 | Second checker: written from the format only; 0 shared lines ≥ 25 chars; longest token run 32 = edge index | [CODE-VERIFIED] | PC `similarity.txt` |
| 10 | Self-test 11 genuine / 176 tampered | [CODE-VERIFIED] (sandbox; PC self-test log: 176 tampered, PASS) | P07 §3.2, PC `check2_selftest` |
| 11 | Agreement: sandbox 11,393 texts; PC 9,397 (5,009 / 3,552 / 836), 0 disagreements | [CODE-VERIFIED] | P07 §3.3; PC `agree_win/p07_agree.log` |
| 12 | Full re-check: 527,992 certificates, 0 rejected, 48.9 min; 125.8 + 5.9 + 1.3 GB; L6, L7 recomputed; controls 341 / 350 | [CODE-VERIFIED] (PC) | PC `check2/p07_check2.log`, `check2_summary.json` |
| 13 | HARD6 001023145143223: RABQ, 854 steps, 12.75 MB of text | [CODE-VERIFIED] | P07 §4.4 (854 steps), PC check2 (12,752,293 bytes) |
| 14 | "Uncompressed certificate texts reach 333 MB" | [GAP] — from the P08 prompt; I could not find 333 MB in the logs I have | prompt |
| 15 | Leaves: 2 / 1 / 6 solutions, eliminants, coordinates, admissibility, identification, Galois action | [CODE-VERIFIED] (PC + sandbox), argument [PROVED-HERE] | P07 §2, PC `t1/*`, leaf JSON files |
| 16 | `p07_leaves_check.py` PASS in 187 s; leaf files byte-identical | [CODE-VERIFIED] (PC) | PC `t1/p07_leaves_check.log`, hashes |
| 17 | Orchestrator's separate check (Z[t]/(f), 24,310 minors, subset bounds 25 / 400 minors) | [CODE-VERIFIED by the orchestrator]; R13 part re-run by me | P08 prompt; `orchestrator_checks/` |
| 18 | Comparison with SzÖ p. 16 (identity map; reciprocal sextic) | [CODE-VERIFIED] | P07 §2.5 |
| 19 | Task A paragraph | [CODE-VERIFIED] (sandbox) | §1 above |
| 20 | CM path: 41/76, 176/200, 193/200, 410 certs 2.70 GB, 0/80 controls, mod-p for the rest, 41.1 min | [CODE-VERIFIED] (PC) | PC `cm/cm_summary.json`, `cm/p07_cm.log` |
| 21 | ">300,000-bit coefficients" in one CM case | [CODE-VERIFIED] (sandbox) | P07 §4.3 |
| 22 | H1–H10 with their support | [PROVED-HERE, conditional] / statement of assumptions | P06b §7.4, P07 §2.7 |
| 23 | The two PC-only bugs and their fixes | [CODE-VERIFIED] (orchestrator; fixed hashes e15ccca0…, 8865d4f5…) | P08 prompt |
| 24 | "no independent replication published (searches 28 Nov and 3 Dec 2026)" | [CITED] search result, may be incomplete | R1 (28 Nov), Task C |
| 25 | Wei 2012 partly sketched, uses Wei 2011 lemmas | [CITED] | Wei 2012 pp. 2–4, 7–8, 16 (refereed) |
| 26 | Why Theorem 16 matters for #132 (counting argument; n = 13, 14 notes rely on it) | [CITED] (unrefereed notes) | Marchetto Lemma 2.1; Zeraoulia; P01 report |

Format: amsart A4, title in capitals (by the class), author VASILEIOS BAKEAS, abstract ending with "The work was done with substantial help from AI models; it has not been refereed.", date/MSC (Primary 52C10; Secondary 13P10, 13P15, 68V05)/keywords footnote, Section 1 with Known results, Results (Theorem 1.1), "The proof has five parts", Table 1 (status column) and Table 2 (counts), Organization, Status; Discussion with "How the error is controlled"; Use of AI, Data and code, References; Appendices A (patterns and solutions), B (hashes), C (reproduction). No acknowledgements. The only placeholder is `% DOI: add after the Zenodo upload` in the bibliography entry of the repository.

Bibliography decisions: only data visible in the project files or earlier reports, except Bright–Keita–Stevens (title from the EJC issue page, Task C web search). Buchberger and Gebauer–Möller are credited in the text through Becker–Weispfenning, Ch. 5 (their own bibliographic data were not in the files). FLINT, python-flint and SymPy by title and URL. Clemen–Dumitrescu–Liu: Acta Math. Hungar. (2025) without volume/pages (not in the files) + arXiv. Lyfar and mathematiclover1337 by repository name. Rafik = R. Zeraoulia (working draft, ResearchGate, doi from the research report).

Model names: the orchestrator as given in the prompt (Claude Opus 5.5); for the workers I wrote "worker instances of Claude" and "this text was drafted by a Claude Opus 5.5 worker instance", because I cannot see which model wrote P01–P07.

## 3. Task C — priority re-check (3 Dec 2026, about 15 minutes)

Searched: erdosproblems.com/132 (page: still OPEN, no mention of n = 13/14 or SzÖ; it notes no solutions claimed in the comments); web search (SzÖ replication, planar 6-distance classification 2026, EJC/arXiv); GitHub repository search ("erdos 132", "erdos132", "distance sets" updated since 28 Nov).

Found:
- **Nothing that replicates SzÖ Theorem 16 or Table 9, classifies planar 6-distance sets, or reports an error in SzÖ.**
- New since 28 Nov (relevant to #132, not to Theorem 16; I could read only their GitHub descriptions — the pages were rate-limited and the API access is not enabled for this session):
  - `metavert-io/erdos-132-n11` (updated 30 Nov 2026): "Erdős Problem #132 for eleven points: a computer-assisted proof (exact, reproducible)". https://github.com/metavert-io/erdos-132-n11 — may be relevant to the n = 11 dependence on Wei 2011; worth a look by the orchestrator.
  - `rohanisgupta/erdos132-large-n` (updated 28 Nov 2026): "Erdős Problem 132 for all sufficiently large n: AI-generated proof with a Lean 4 check conditional on six published theorems. Verification requested." https://github.com/rohanisgupta/erdos132-large-n
- Seen, older: `lyfar/erdos132-wei-certificates` (Sep 2026; certificates for Wei's E11(5) chain), Tarłowski (22 Nov), Haislip (24 Nov).
- Not read: the erdosproblems.com forum thread (previously blocked), Google Scholar.
- Bibliographic detail found: Bright, Keita, Stevens, "Myrvold's Results on Orthogonal Triples of 10 × 10 Latin Squares: A SAT Investigation", EJC 33(1) (2026) #P1.30 (EJC issue page).

## 4. Task D — `p08_make_archive.py`

### 4.1 What it does
Read-only on P03 … P08; writes only `..\release\`. Selection by the manifest's roles and names: every `p0*.py` of P03 … P07; pattern lists (roles "input list"/"output list"), `*_labels.tsv` and their hash sidecars; all logs and summaries (reports, READMEs, JSON summaries, `.content.sha256`); the manifest files; the leaf certificates; the small `selftest_*` certificates (needed by the checkers' `--selftest`); the orchestrator's scripts; the paper; the P08 files. Excluded: certificate folders `certs*`, `certs*.jsonl(.gz)`, regenerated recipe text `regen_*.jsonl.gz`, run data, files above 100 MB, and the CM certificates (2.91 GB ≥ 1 GB). Every manifest file is checked (size + content/raw hash as listed) before copying, and the copy is hashed again. Files outside the manifest are checked against `P08\SHA256SUMS.txt` or the orchestrator's accepted hashes (manifest.tsv 3ad27d14…, manifest_summary.md 22880cec…); only P08's own PC outputs are marked "new". It also checks that `P07\p07_check2.py` and `p07_util.py` in the manifest are the fixed versions. It writes README.md, LICENSE (MIT), LICENSE-DATA.md (CC BY 4.0 notice + link to the legal code), CITATION.cff (with `# doi: add after the Zenodo upload`), SHA256SUMS.txt, `certificates_plan.md`, `certificates_hashes\*.tsv`.

### 4.2 Tests (sandbox)
- `--plan-only` on the PC's real `manifest.tsv` (hash 3ad27d14… checked): RESULT: PASS. Selected 997 files, 21.2 MB; certificates kept out 1,923 files, 55.95 GB; not copied: run data 7,403 files 2.71 GB, other 12 files 6.5 MB, 10 helper scripts not named `p0*.py`. Log and plan in `reference_logs/plan_from_PC_manifest/`.
- Full build on a mock tree (P04 … P07 from the uploaded packages, the PC results in P07, a mock P03, mock certificate folders, a sparse 101 MB file) with a manifest made by the real `p07_manifest.py`: RESULT: PASS (570 files, 10.7 MB); the 101 MB file and the certificate folders were kept out; the tiny mock CM folder was included (below 1 GB), as the rule says. Log in `reference_logs/mock_tree_test/`.
- Tamper test on the mock tree (one README changed after the manifest): SIZE MISMATCH, RESULT: FAIL, as it must.

### 4.3 Certificate plan (from the PC manifest; parts of at most 10 GB)

| group | folders | files | size |
|---|---|---|---|
| level 6, first pass (P04) | `P04/certs6` | 1,146 | 49.80 GB (5 parts: 9.98, 9.97, 9.99, 9.99, 9.86 GB) |
| Cayley–Menger (P07) | `P07/cm/certs`, `P07/cm_pilot/certs` | 449 | 2.91 GB |
| level 6, recertification | `P05/recert6/certs`, `P06/recert6b/certs` | 76 | 2.64 GB |
| level 7 | `P06/certs7` | 32 | 0.45 GB |
| P03 (levels 4–5 + level-6 benchmark certificates) | `P03`, `P03/reference_sandbox_logs` | 5 | 0.07 GB |
| level 6 pilot; level 7 pilots; regenerated pilot recipes; levels 8–13 (empty bundles) | … | 3 + 4 + 12 + 196 | 0.03 + 0.03 + 0.03 + 0.00 GB |
| **total** | 21 folders | **1,923** | **55.95 GB** |

Option A: one Zenodo record per level group (zip, store mode). Option B: one zip per folder, `P04/certs6` in 5 parts. The plan says "check the current limit before upload" and does not assert Zenodo's limits.

## 5. Doubts, gaps, possible errors
1. "333 MB" (largest certificate text) comes from the prompt; not traceable in the logs I have. [GAP]
2. The label counts of L6 (20,186 / 35 / 8) come from the prompt; `L6_v3_labels.tsv` is in the archive so readers can check.
3. The paper refers to proofs in the stage reports (formulation audit P04 §7; generator Lemmas A–C of P06b) instead of reproducing them. A referee may want them in an appendix. The reports are in the repository.
4. "Independent replication" means independent code, not an independent method: the formulation is SzÖ's Prop. 12. The paper says so ("We repeat the search of [SzÖ] with our own code").
5. Common-mode risk (one model family) and no human review — stated in the paper.
6. LICENSE-DATA.md is a notice with a link to the CC BY 4.0 legal code, not the full legal text (written from memory would be risky). If the full text is wanted, download it from creativecommons.org.
7. The archive includes the `selftest_*` certificate fixtures (small, needed for `--selftest`) and the `*_labels.tsv` files; the prompt's list does not name them explicitly. Ten helper scripts not named `p0*.py` (sandbox_tests) are left out, as the prompt says "all p0*.py".
8. Task C was short (rate limits); two new repositories were read only through their one-line descriptions.
9. The paper is 13 pages; Appendix C gives the main commands only (README_P0x files have the rest).
10. The paper's Status sentence says levels 7–14 and the leaves were also computed in the sandbox; the full level-6 run exists only on the PC.

## 6. Credits and disclosure
Szöllősi–Östergård (method, Prop. 12, Theorems 11 and 16, Table 9); Erdős–Fishburn; Wei; Shinohara; Clemen–Dumitrescu–Liu; Hopf–Pannwitz; Zeraoulia (Rafik); Marchetto; mathematiclover1337; Lyfar; Tarłowski; Read and Kaski–Östergård; Buchberger, Gebauer–Möller, Becker–Weispfenning; Cayley–Menger, Schoenberg, Liberti et al.; FLINT/python-flint and SymPy; Bright–Keita–Stevens. All code, runs and text in P08: Claude (Anthropic), AI-generated, not reviewed by a human. Third-party code was not read or run.

=== RETURN PACKAGE ===
Prompt: P08
Summary (3-6 lines):
Paper written (13 pages, amsart A4, compiled): computer-assisted replication of SzÖ Theorem 16 relative to H1–H10, all numbers from the PC logs and the prompt's accepted facts.
Task A: 10 variant systems of the R13 pattern (principal minors, CM, circle in 3 forms, other base points); none has a solution with v^2 - v + 1 = 0; all have the 6 13-gon solutions (+ a degenerate all-equal point in two circle forms, removed by Rabinowitsch).
Task C: no replication of Theorem 16/Table 9 and no error report found; two new #132 repositories (n = 11; large n) since 28 Nov.
Task D: p08_make_archive.py tested on the real PC manifest (plan) and on a mock tree (full build + tamper test); repo ~1,050 files ~23 MB; 1,923 certificate files (55.95 GB) go to a separate archive plan.
Claims (one per line, each with its label):
Theorem 1.1 = P07 §2.7 statement [PROVED-HERE, conditional on H1-H10; computer-assisted]
All counts n = 4..14 equal SzÖ Table 9; L13 = 3 known patterns; C14 empty [CODE-VERIFIED] (PC)
527,992 certificates accepted by the second checker, 0 rejected; L6, L7 recomputed [CODE-VERIFIED] (PC)
No tested variant of the R13 system has a solution with v^2 - v + 1 = 0 [CODE-VERIFIED] (sandbox, 42 checks)
(v-a) inner-product circle system: 13 = 6 + degenerate point (mult. 7); with Rabinowitsch 6 [CODE-VERIFIED] (sandbox)
No replication of SzÖ Theorem 16 found as of 3 Dec 2026 [CITED, search may be incomplete]
Archive selection and certificate plan from the PC manifest [CODE-VERIFIED] (sandbox)
Largest certificate text 333 MB [GAP: from the prompt, not found in available logs]
Files produced (name - purpose):
P08/paper/erdos132_six_distance_replication.tex, .pdf - the paper (bibliography inside)
P08/variant_test/p08_variants.py - Task A (exact; second check by pure Python and sympy)
P08/variant_test/reference_p08_variants_sandbox.log, reference_p08_variants_results_sandbox.json - sandbox run
P08/p08_make_archive.py - Task D archive builder (read-only on P03-P07)
P08/reference_logs/plan_from_PC_manifest/ - plan-only run on the real manifest (log, certificates_plan.md)
P08/reference_logs/mock_tree_test/ - full build on a mock tree (log)
P08/orchestrator_checks/*.py - copies of the orchestrator's scripts (for the archive)
P08/README_P08.txt - commands; P08/P08_report.md - this report; P08/SHA256SUMS.txt - package hashes
How to run (exact commands):
conda activate c7
cd /d "C:\Users\bakea\Desktop\big money problems\Erdos 132\P08\variant_test"
python p08_variants.py
cd /d "C:\Users\bakea\Desktop\big money problems\Erdos 132\P08"
python p08_make_archive.py
Expected output / runtime:
p08_variants.py: 42 checks, "NO tested variant has a solution with v^2 - v + 1 = 0", RESULT: PASS, about 5-12 min.
p08_make_archive.py: RESULT: PASS, about 1 min; repository folder about 1,050 files, about 23 MB; ..\release\certificates_plan.md with 1,923 files / 55.95 GB.
Doubts, gaps, possible errors:
333 MB figure not traceable; L6 label counts taken from the prompt; proofs of formulation/generators referenced to stage reports, not in the paper; LICENSE-DATA is a notice + link, not the full CC BY legal code; selftest fixtures and *_labels.tsv included beyond the prompt's explicit list; Task C limited by rate limits; common-mode AI risk; no human review.
Questions for the orchestrator:
1. Should the formulation audit (P04 §7) and the generator proofs (P06b Lemmas A-C) go into an appendix of the paper (about +2 pages)?
2. Should the full CC BY 4.0 legal code be added to the repository (downloaded by Bakeas), or is the notice + link enough?
3. Option A or B for the certificate archive, and which part size (check Zenodo's current limits first)?
4. Do you want the two new #132 repositories (metavert-io n = 11, rohanisgupta large n) examined before publication?
Suggested next step:
Run the two commands on the PC, send p08_variants.log, p08_make_archive.log and certificates_plan.md; orchestrator reviews the paper text and the release folder; then GitHub + Zenodo upload by Bakeas and the DOI line in the paper and CITATION.cff.
=== END ===
