# P05 — Tools for after the level-6 run: analysis (T3), recertification (T2), level-n generator (T1), two arguments (T4)

Worker report, 28 Nov 2026. AI-generated (Claude, Anthropic). Unrefereed; the code has not been reviewed by a human.

All numbers marked "sandbox" come from my Linux sandbox (2 threads, Python 3.13, python-flint 0.9.0, numpy 2.5.3), run from a folder whose path contains a space and "ő", on Bakeas's Windows P03 inputs (C6.txt.gz, L5.txt, controls6.txt), on a fresh sandbox copy of the P04 pilot (same code as on his PC), and on his Windows pilot files (status6.tsv, summary6.json). **Nothing was run on Bakeas's PC, and nothing in P03 or P04 was changed.** P05 ships byte-identical copies of `p03_core.py` (content SHA-256 cba8a4e7…) and `p03_cert_check.py` (7eec8324…); every P05 script checks them.

Abbreviations: **SzÖ** = Szöllősi–Östergård, EJC 27(1) (2020) #P1.23: Prop. 12 and eq. (5) p. 13, Lemma 7 p. 8, Table 9 p. 16. **Sol_n** = the set of canonical n-point patterns with ≤ 6 colours whose system (5) (our P04 formulation, full Rabinowitsch product) has a complex solution.

## 1. Verdict

| Task | Result | Label |
|---|---|---|
| T3 | `p05_l6_analysis.py`: one process, standard library only, read-only on P04. It checks the content hashes of status6.tsv, L6.txt, kills6.txt.gz and L6_labels.tsv against summary6.json and the internal consistency of the files, then reports (a) counts, (b) the time profile three ways, (c) the second-path design with a seeded sample, (d) the explanations and separating tests. Tested on the sandbox pilot (all files, res6\ included), on Bakeas's Windows pilot files (status6.tsv + summary6.json only), and on the full-run branch with a fake reference count. All PASS. | [CODE-VERIFIED] (sandbox) |
| T2 | `p05_recertify.py` + `p05_engine.py` + `p05_verify_recert.py`. New main method: **trace-guided replay** (Buchberger mod p with a recorded trace, then only the needed steps redone over Q, emitted as a P03 chain certificate). **The UNDECIDED pilot pattern 001023114523115 is now certified** (1,115-step chain, about 17 s, accepted by the checker in the worker and again by the independent verifier). All 13 sandbox-pilot pass-2 systems (a superset of the 7 Windows pass-2 systems) and all 12 capped non-control systems of the P03 bench: certified, 0.1–35 s each. Controls smoke test: **0 of 341 controls certified**, every method exercised. | [CODE-VERIFIED] (sandbox) |
| T1 | `p05_gen.py` (numpy, table-driven, any n ≤ 8) and `p05_gen_ref.py` (pure-Python brute force, no shared code). (a) C5 from L4 = 1,193. **(b) C6 from L5 = 537,230 with content hash 8f8e8379…0aba exactly.** (c) 1,205 (identical to P03's brute-force list) and 968,093. (d) controls7 = 350 patterns, all present when L6 := controls6. (e) reference agrees on L4 and on a 144-pattern level-7 test list. (f) samples on a 20,000-parent run: 354/354 sound, 15 + 3 parents complete. (g) 20,000 parents in about 40 s on 2 sandbox workers. (h) n = 8 already works; plan for n ≥ 9. | [CODE-VERIFIED] (sandbox); projections [CONJECTURE] |
| T4(a) | Heredity of unsolvability: the orchestrator's sketch is correct after one small repair (use the n × n matrices padded with the zero row/column of the base point). | [PROVED-HERE] |
| T4(b) | Under hypothesis (a′) and stated assumptions, our fully decided \|L7\| = 4,667 and \|C8\| = 1,565. The implication is proved; the hypothesis is not. | implication [PROVED-HERE]; prediction [CONJECTURE] |

Nothing is missing from the requested deliverables. The level-7 production run is not done (it belongs to P06).

## 2. Files (P05_package.zip → P05\)

| File | What it does |
|---|---|
| `README_P05.txt` | Plain-words instructions. Top: run nothing from P05 while the level-6 run is going (except `python p05_recertify.py --selftest`). Then (1) T3, (2) T2 after GO, (3) level 7 = P06. |
| `p05_l6_analysis.py` | T3 (standard library + `p05_util.py`). |
| `p05_recertify.py`, `p05_engine.py` | T2 runner and engine. |
| `p05_verify_recert.py`, `selftest_cert6.json` | T2 independent re-check (standard library + `p03_cert_check.py` only) and its self-test fixture (content SHA-256 7b7c361d…). |
| `p05_gen.py` | T1 generator. |
| `p05_gen_ref.py` | T1 brute-force reference; also builds `controls7.txt`. |
| `p05_gen_validate.py` | T1 validation runs (a)–(d), (g). Optional. |
| `controls7.txt` | 350 canonical 7-point control patterns, content SHA-256 a44127de…1934. |
| `p05_util.py` | Standard-library helpers (content hashes, lists, environment record, logs). |
| `p03_core.py`, `p03_cert_check.py` | Unchanged P03 copies. |
| `sandbox_tests\p05_cm_probe.py` | The probe behind the T3(c) cost estimate (sandbox only). |
| `reference_logs\` | All sandbox logs cited here (index in `reference_logs\README.txt`). |

## 3. T3 — `p05_l6_analysis.py` (discrepancy analysis)

**What it does.**
1. Hash checks against summary6.json (status6.tsv, L6.txt, kills6.txt.gz, L6_labels.tsv). Consistency: label counts = summary6.json; L6.txt = the non-KILL_CERT rows; kills6 = the KILL_CERT rows; every row has one pass-1 record in res6\ and, if it went to pass 2, one pass-2 record; statuses agree. Any mismatch is RESULT: FAIL and nothing is reported.
2. (a) Counts by label and by number of colours; kept vs 20,229, the difference and its sign. It also writes `undecided6.txt` (the T2 targets, the E1-constant ones first).
3. (b) For T = 1, 10, 60, 120 s (and a finer grid in the JSON): the number of certified kills that needed more than T seconds, measured as (i) pass 1 + pass 2 time, (ii) the Q-stage time of the deciding pass, (iii) the mod-p Gröbner time of the deciding pass. Next to it, |L6| + that number vs 20,229. In the full run it also prints the exact T at which |L6| + (kills slower than T) = 20,229, if there is one (the (20,229 − |L6|)-th slowest kill).
4. (c) The design below, and a seeded sample of 200 kills (seed 20261130) in `second_path_sample200.txt`.
5. (d) The explanations and the tests that separate them. Different text if |L6| is below, equal to, or above 20,229.

Memory: the status6.tsv and res6\ readers keep only the columns they use. A synthetic 537,230-row status6.tsv takes 1.5 s and 120 MB.

**Tests** [CODE-VERIFIED, sandbox]. All RESULT: PASS.
- Sandbox pilot (all files): hashes = summary6.json (kills 40ebb8a0…, L6 67b04452…, L6_labels 03754d9d…). 1,000 res6 records + 13 pass-2 records, consistent with status6.tsv. 956 / 43 / 0 / 1.
- Windows pilot (`--partial`, status6.tsv + summary6.json): status6 hash 0c30348f… = summary6.json; labels 956 / 43 / 1; (ii) and (iii) are skipped because res6\ is not available.
- The full-run branch, with the hidden test option `--debug-full-szo 100` on the sandbox pilot: the comparison text and the exact-T line are produced.

**Pilot time profiles** (pilot numbers only; they are not the level-6 result):

| T | (i) total, Windows pilot | (i) total, sandbox pilot | (ii) Q stage, sandbox | (iii) mod p, sandbox |
|---|---|---|---|---|
| 1 s | 148 | 190 | 87 | 0 |
| 10 s | 9 | 23 | 9 | 0 |
| 60 s | 1 | 3 | 1 | 0 |
| 120 s | 0 | 1 | 0 | 0 |

Two observations for the orchestrator (pilot data, [CODE-VERIFIED] as measurements; their meaning is a [CONJECTURE]):
- Modulo p, **every** pilot kill reaches the constant within 0.52 s. Measure (iii) is therefore useless for T ≥ 1 s: our "slow" kills are slow because of coefficient growth over Q in our Q-stage strategy, not because the systems are intrinsically hard.
- T2 confirms this: the replay certifies the slowest pass-2 kills in seconds. So "hardness" is strongly engine-dependent. This weakens even further any reading of (i)/(ii) as a model of SzÖ's engine.

**(c) Design of an independent second certificate path** (design only).
- *Formulation 2: Cayley–Menger / principal minors.* For a symmetric matrix over any field, the rank equals the size of its largest non-singular principal submatrix. So rank C ≤ 2 iff all principal minors of order 3, 4, 5 vanish. With base b these are, up to sign, the Cayley–Menger determinants of the 4-, 5-, 6-point sets containing b: CM(S ∪ {b}) = (−1)^{|S|+1} det C_S, a polynomial identity. So the system {CM of all 4-, 5-, 6-point subsets (15 + 6 + 1 = 22), colour 0 = 1, the same Rabinowitsch product} has the same complex zero set as ours, and by the Nullstellensatz it kills exactly the same patterns. But its polynomials, its construction code and its certificates are all different. [PROVED-HERE, using the classical principal-rank theorem for symmetric matrices]
- *Engine 2:* the P05 replay engine with a new system builder (or Singular/msolve in WSL, if the orchestrator approves installing them).
- *Checker 2:* a new pure-Python checker that rebuilds the CM determinants by its own Laplace expansion of the bordered matrices; no code from p03_cert_check.py.
- *Alternative:* pinned isotropic coordinates (z, w) = (x + iy, x − iy), point 0 at the origin, point 1 at (1, 1). This is also equivalent over ℂ (the complex orthogonal group is transitive on vectors of norm 1), but P02 found it slower.
- *Cost estimate.* Sandbox probe `sandbox_tests/p05_cm_probe.py` (log `reference_logs/t3c_cm_probe.log`): 20 seeded pilot kills and 5 seeded controls.
  - All 20 kills reach 1 mod p in the CM formulation too, and all 5 controls stay proper. This is consistent with the equal-zero-set argument.
  - A direct Buchberger over Q (normal strategy, 30 s cap) reaches a constant for 17 of the 20 kills (mean 0.9 s); 3 hit the cap (they would go to the replay).
  - For 200 kills: about 200 × (0.85 × 1 s + 0.15 × 30 s) ≈ 18 CPU-minutes plus checking, so **under 30 min with 7 workers**. [CONJECTURE]
  - Development: one worker session (system builder, checker 2 of about 150 lines, reuse of the replay).
- *Expected outcome* if our kills are sound: every sampled kill is re-certified, or (rarely) path 2 runs out of time. A **complete basis without a constant** in path 2 for a pattern we killed would be a contradiction: stop and report.

**(d) Explanations** (printed by the script; "below" case). Every one of our kills has a verified certificate, and every condition we impose is necessary for a planar configuration (P04 §7). So if |L6| < 20,229, at least one of the following holds:
- (a) SzÖ kept systems without a solution (aborted or time-limited computations).
  - Tests: (b) above (weak); T4(b), where (a) plus exact level-7 decisions predict our fully decided |L7| = 4,667 and |C8| = 1,565; our |C7| ≤ 14,732 if our L6 ⊆ theirs.
- (b) The two C6 lists differ despite equal counts.
  - Tests: a second generation path (P08); the Burnside count (P03); T1(e) here. A difference would propagate to level 7.
- (c) Our kills are unsound (a checker bug, or a system stronger than planar realisability).
  - Tests: (c) above; the controls at levels 6 and 7; the formulation audit (P04 §7); by T4(a), an unsound level-6 kill of a pattern that extends to a solvable 7-point pattern would make our fully decided |L7| **smaller** than 4,667.
- (d) Something else (an unstated filter in SzÖ, a typo in Table 9).
  - Test: re-read SzÖ Sec. 3–4; compare levels 7 and 8. No public action.

## 4. T2 — `p05_recertify.py`: a stronger certifier

**Methods**, tried in this order within a budget per pattern:
1. `replay-normal-RAB`
2. `replay-normal-RABQ`
3. `replay-normal-RAB-p2` (prime 2^62 − 57)
4. `replay-sugar-RAB`
5. `q-normal-RAB` (direct Buchberger over Q)
6. `q-sugar-reduced-RAB` (direct over Q, sugar selection, inter-reduced inputs: the setting closest to "E1-like" that we have)

All of them use Gebauer–Möller criteria (the P03 Buchberger). RAB is the full Rabinowitsch product; RABQ is the small sub-product from P03's mod-p factor search. The run stops at the first certificate. It also stops as soon as a replay method finds a **complete basis without a constant modulo p for the full system** (`modp_proper`): then 1 is not in the ideal mod p for any sub-product either, so the pattern is almost surely a survivor and is kept.

**Trace-guided replay** (in `p05_engine.py`):
1. Run the P03 Buchberger modulo p with one change: every reduction records the sequence of basis elements it divided by.
2. When the constant appears, take the elements it depends on (through S-pairs and divisions). These are typically 50–100 of the basis.
3. Redo exactly those steps over Q: the same S-pairs, the same divisor sequences, with python-flint's exact `divmod`, and every element made primitive.
4. If the last element is a nonzero constant, emit it with the **unchanged** `p03_core.chain_certificate_json`, because the replay produces trace records of the P03 shape.

Every replayed element is, by construction, an integer combination of earlier elements, whatever happened mod p. So soundness never depends on the prime; the checker re-verifies everything from the pattern.

**Why the replay succeeds for almost every prime** [PROVED-HERE]. Our Buchberger over Q (same strategy, same input handling) is deterministic and terminates. Let P be the finite set of primes that divide a numerator or denominator of some nonzero coefficient occurring in that Q-run (elements, quotients, scale factors). For p ∉ P:
- reduction mod p maps every polynomial of the Q-run to a nonzero scalar multiple of the corresponding mod-p polynomial, with the same support;
- so the leading monomials, sugars, pair choices, Gebauer–Möller decisions (all monomial-only), zero tests and divisor sequences coincide. A single-divisor remainder is unique, so `divmod` commutes with reduction mod p.
- Hence the mod-p trace is the Q-run's trace, and the replay recomputes exactly the Q-run's elements, ending in its nonzero constant.

This relies on python-flint's `divmod` returning the standard remainder (its documented behaviour), and only matters for completeness, never for soundness. The replay is much faster than the Q-run itself because it skips every element the constant does not depend on.

**Safety and robustness.**
- A kill counts only if the certificate is accepted (1) by `p03_cert_check` inside the worker and (2) by `p05_verify_recert.py`, a separate program. The latter uses only the standard library and the checker, asserts that no engine module was loaded, and checks every certificate in spawn-started processes.
  - It requires the certificate's SHA-256 to equal the hash recorded when it was found, and the certificate to be for that very pattern.
  - It recomputes kills6_add and L6_v2 from `base_L6.txt`, whose content hash must equal L6_content_sha256 in ..\P04\summary6.json.
  - Its content hashes must equal those of p05_recertify.py.
  - Self-test: the genuine fixture certificate is accepted, and 7 tampered versions are rejected (coefficient, divisor 0, second Rabinowitsch polynomial, factor x2 − x1, self-reference, attached to the planar control 000001010203435, last 3 steps removed).
- A verified certificate for a positive control is a fatal error.
- Windows-safe (spawn pool of P03), BELOW_NORMAL priority.
  - Budget 300 s per pattern (hard limit 420 s), lowered automatically so that "every pattern uses its full budget" fits in 8 h.
  - RAM: `--ram-gb` total over the workers.
  - **One retry round** with ⌊W/3⌋ workers (3× the memory each) for patterns that hit a memory cap or were killed by the pool.
  - Resumable (append-only journal; a certificate file that is missing or damaged makes its pattern run again).
  - `--status`; the log starts with the environment record.
- `--selftest`: the known pattern in one process, about 17 s here. This is the only P05 command allowed during the level-6 run.

**Tests** [CODE-VERIFIED, sandbox; final code; logs in reference_logs/t2_*]. All RESULT: PASS.

| Test | Result |
|---|---|
| `--selftest` | 001023114523115 certified by replay-normal-RAB in 16.5 s; 1,115 steps, 54,066,203 bytes (23.1 MB gzip); the same certificate attached to control 000001010203435 is rejected. The certificate text is byte-identical in every run (same size and SHA-256 in 6 runs). |
| `--go --pilot` (P04 mode on the sandbox pilot) | 1 target (E1-constant) → 1 verified kill; L6_v2 = 43 (content SHA-256 730e1e76…), kills6_add 47a3ede3…; the verifier's hashes are equal. |
| 13 pass-2 systems of the sandbox pilot (includes all 7 Windows pass-2 systems) | 13/13 certified by replay-normal-RAB, 0.1–35.1 s each (median 1.7 s). P04 needed 10 s + 16.7–65.5 s for these, or failed at 120 s. Certificates: 0.09–98 MB of text, 665–1,405 steps (mean 8.4 MB gzip). Verifier: 13/13. |
| P03 bench: the 13 systems with a cap or a hard stop in any engine | 12/12 non-controls certified (0.1–30.1 s; 11 were E1 hard timeouts or memory stops, 1 was the E2 Q-stage cap). The control 001203230145533 is kept: `modp_proper` after 1.3 s. |
| Controls smoke test: all 341 controls, budget 9 s, 1.5 s per method, every method tried (stop rule off) | **0 certificates.** Per method, "no constant" / cap: replay-normal-RAB 334/7, replay-normal-RABQ 272/69, replay-p2 335/6, replay-sugar 333/8, q-normal 290/51, q-sugar-reduced 247/94. Largest worker 746 MB. |
| Forced memory caps (3 workers, 0.75 GB in total) | 2 hard memory stops → retry round with 1 worker → both certified; 3/3. |
| SIGKILL after 12 s, then the same command | resumed ("already done: 5 of 13"); the final kill list has the same content hash as the uninterrupted run (36cf0920…). |

**Projection for Bakeas's PC** [CONJECTURE].
- *Targets.* The pilot rate is 1 UNDECIDED per 1,000 patterns; the P03 bench had 1 capped per 1,000 (at 60 s). So about **500 targets** (rough 95 % range 60–1,800).
- *Time.* The measured mean is about 7 s per certified hard system in the sandbox, perhaps 9 s on his PC (a 7-worker pool on 8 threads is slower per worker). So the typical total is **10–30 min**.
- *Worst case* (every target uses the full 300 s): 500 × 315 s / 7 ≈ **6.3 h ≤ 8 h**. Above about 640 targets the budget is lowered automatically (1,800 targets → about 95 s each).
- *Disk:* about 7 MB gzip per new certificate, so about 3–4 GB for 500 (largest seen 45 MB).
- *RAM:* largest worker in the tests: 552–592 MB for the 98 MB certificate, 746 MB in the controls smoke test (direct-Q methods). This fits 1 GB per worker; anything larger goes to the retry round.
- *Proposed caps:* budget 300 s per pattern, hard limit 420 s, the 8 h rule, 7 workers, 7 GB.

Not implemented: modular lifting of cofactors (CRT + rational reconstruction). The replay made it unnecessary on every test system.

## 5. T1 — `p05_gen.py`: level n from L_{n−1}

**Design** (P04 §8, generalised).
- *Table T_{n−1}.* For each member of L and each of the (n−1)! point orders: the relabelled vector, renamed by first appearance, packed 3 bits per entry into an int64 (entry 0 most significant, so key order = lex order). The keys are sorted and unique, with the member index alongside.
  - The build is fatal if a member is not canonical (its own key must be the orbit minimum) or if two members share an orbit, so the input is validated too.
  - Saved as .npy files and memory-mapped by the workers (shared through the OS page cache).
- *Early pruning, exact for any input L.* After m entries of the new column, the sub-pattern on {0, …, m−1, new} must be a sub-pattern of a member of L. If v ∈ C_n(L), this set lies in v − j for every j ∈ {m, …, n−2}, and v − j ∈ L. The "shadow" tables are just the key prefixes, `unique(keys >> 3·(E − C(s,2)))`.
  - At m = n − 2 the sub-pattern is v − (n−2) itself and is looked up in T_{n−1}, together with the canonicity test.
  - This is the "prune at 5 entries" step for n = 7; shadows at 3 and 4 points prune earlier.
- *Canonicity.* The exact criterion of `p03_core.children6`: for every point j, canon(v − j) ≥ p (= comparison of member indices); ties with j = new are resolved with the automorphisms of p; other ties by trying all (n−1)! relabellings that put j last (rare: 178 tie checks for 20,000 parents).
- *Output, same format as P03's C6.* Three `#` header lines (`# Cn: …`, the input's SHA-256, `# count: N`), then sorted vectors, LF, gzip with mtime 0, a `.content.sha256` sidecar. The log also gives the hash of the pattern lines without the header, the per-parent counts (every parent with ≥ 1 child; the full table in `perparent<n>.tsv`), the colour split and the pruning statistics.
- *Run.* Spawn-started workers (the P03 pool), BELOW_NORMAL, chunks of parents with atomic chunk files plus a JSON record holding each chunk's content hash (re-verified at the merge), resumable, `--status`, `--controls FILE` (fatal; for controls7.txt its content hash is checked too).

**Validation** [CODE-VERIFIED, sandbox; logs in reference_logs/t1_*]:

| | Result |
|---|---|
| (a) C5 from L4 (24 = 25 − monochromatic K4) | **1,193**; pattern-list SHA-256 59b3bfef…; identical in the reference. (P03's C5 file is not in my inputs, so there is no file-hash comparison.) |
| (b) C6 from L5 | **537,230; content SHA-256 8f8e837962dae215…0aba**, identical pattern list. The P03 header line is reproduced with `--header-tag "P03 T2"`. Colours 3: 7, 4: 4,939, 5: 117,807, 6: 414,477, as in P03. |
| (c) unfiltered | n = 5 from all 25: **1,205**, identical to P03's brute-force orderly list; n = 6 from all 1,205: **968,093** (the Burnside count). |
| (d) controls | controls7 (brute force, `p05_gen_ref.py --controls7`, seed 20261126): **350** canonical 7-point patterns. Generator with L6 := controls6 (341): 351 children; **all 350 controls7 present**. |
| (e) reference | (i) L4 → 1,193, same SHA-256 59b3bfef…; (ii) a 144-pattern list (all 6-point sub-patterns of 15 seeded controls7 patterns + the 44 pilot-L6 patterns + 20 random C6) → **16 = 16, identical** (reference 271 s). A 103-pattern list with an empty output was rejected as too weak. |
| (f) samples on the 20,000-parent run | soundness: all **354/354** outputs canonical and hereditary by brute force; completeness: **15 parents** (the 5 with most children + 10 random; 47 children) identical with pruning, **3 parents** (24 children) identical with no pruning (the pure definition). |
| (g) timing | Synthetic L6 = 341 controls ∪ 44 pilot-L6 ∪ 19,617 seeded random C6 patterns = 20,000 (content SHA-256 fd1f5fe9…). Table: 14.09 M keys, 169 MB, 6.9 s. Generation: 29 s on 2 workers (36 s in total); output 354. Memory: main process peak 723 MB (table build); workers at most 199 MB at the end of a task. (On Linux a spawned worker's reported peak includes its parent's, so that number is not used; Windows reports per process.) |
| n = 8 smoke | L7 := the 351 children of the controls: table 1.40 M keys in 1.1 s, C8 = 267; 4 parents (the 3 with most children + 1 with none) checked by brute force over 8! orders: 22 children, identical. |
| crash and resume | n = 6 unfiltered, SIGKILL after 4 s (158 of 302 chunks done) → the same command reused the table and the 158 chunks; identical result (pattern-list SHA-256 3fb79e1f…). |

**Projection for level 7 on Bakeas's PC** (7 workers; |L6| ≈ 17–20k) [CONJECTURE]:
- table about 10–15 s;
- enumeration about 10–20 s;
- merge seconds;
- **about 1 min in total**, RAM below 1 GB per process.

Caveat: the synthetic list is not closed under heredity, so far fewer candidates survive to the last stages (354 children) than with the real L6 (|C7| up to 14,732). The early stages (123 M rows at level 5) dominate and are representative; the late stages and the tie checks can only be under-estimated. Even 100× more late work would add minutes, not hours.

**(h) n ≥ 8 feasibility.**
- *n = 8.* |T_7| = |L7| · 7! ≈ 4,667 × 5,040 ≈ 23.5 M keys ≈ 190 MB + 94 MB. The key needs 3 · C(7,2) = 63 bits; colours ≤ 5 keep it below 2^63, so the current code works (tested above). The table block size adapts to (n−1)!.
- *n ≥ 9.* 3 · C(8,2) = 84 bits > 63, and |L8| · 8! ≈ 1,565 × 40,320 ≈ 63 M entries. `p05_gen.py` refuses n ≥ 9 with a clear message. Plan (no code):
  1. Multi-word keys as fixed 16-byte big-endian strings (numpy `S16` sorts and searches lexicographically), table ≈ 1.3 GB, memory-mapped; or
  2. **no full table:** compute canon(v − j) the way `canon6_via_table5` does, from the canonical forms of its (n−2)-point sub-patterns through T_{n−2} (key ≤ 63 bits up to n = 9) and the relabellings that achieve the minimal prefix. Since |L_n| shrinks (635, 228, 62, … by Table 9), plain Python with memoisation is fast enough.

  I recommend (2).

## 6. T4 — two written arguments

### (a) Heredity of unsolvability [PROVED-HERE]

**Claim.** Let v be an n-point pattern and w the canonical form of v − j (point j deleted). If S(w) has no complex solution, then S(v) has none. (S = our system: all 3 × 3 minors of C, colour 0 = 1, Rabinowitsch with the full product P.)

**Proof** (the orchestrator's sketch, checked step by step and repaired in step 2).
1. Let (d, u) solve S(v); d_c is the value of colour c, with d_0 = 1. Since P(d) ≠ 0, all d_c are nonzero and pairwise distinct. Put D_ik = d_{v(i,k)} for i ≠ k and D_ii = 0.
2. For a base point b define the **n × n** matrix Ĉ^{(b)}_{ik} = D_ib + D_kb − D_ik (all i, k, including b). Then Ĉ^{(b)}_{ib} = 0 for every i, so Ĉ^{(b)} is the system's (n−1) × (n−1) matrix C^{(b)} padded with a zero row and column, and rank Ĉ^{(b)} = rank C^{(b)}.
   - Direct expansion with D_{b′b′} = 0 gives Ĉ^{(b′)}_{ik} = Ĉ^{(b)}_{ik} − Ĉ^{(b)}_{ib′} − Ĉ^{(b)}_{kb′} + Ĉ^{(b)}_{b′b′} for all i, k.
   - So Ĉ^{(b′)} = T Ĉ^{(b)} Tᵀ with the integer matrix T = I − (column of ones at position b′), i.e. T_il = δ_il − δ_{l b′}.
   - The sketch states this congruence for the (n−1) × (n−1) matrices; it holds for the padded n × n ones (the (n−1) × (n−1) matrices for different bases do not even have the same index sets). With that repair: rank C^{(b′)} = rank Ĉ^{(b′)} ≤ rank Ĉ^{(b)} = rank C^{(b)} ≤ 2, the last because all 3 × 3 minors of C^{(b)} vanish (a matrix has rank ≤ 2 iff all its 3 × 3 minors vanish).
3. Let σ be the relabelling with w = rename(v − j relabelled by σ), and b′ the point of v that becomes w's last point (b′ ≠ j). Before normalisation, w's matrix is the principal submatrix of Ĉ^{(b′)} on the points ≠ j, b′, simultaneously permuted by σ. So its rank is ≤ 2 and all its 3 × 3 minors vanish.
4. Let φ map w's colours to v's colours (injective; colours of v that do not occur in w disappear). Put x^w_c = d_{φ(c)} / d_{φ(0)}, using d_{φ(0)} ≠ 0. The entries of C_w are homogeneous linear in the D's (no constant terms, since D_ii = 0), so the minors are homogeneous of degree 3 and still vanish after the scaling.
   - The scaled values are nonzero, differ from 1 = x^w_0 (φ is injective and the d's are distinct), and are pairwise distinct. So P_w(x^w) ≠ 0, and u_w = −1/P_w(x^w) solves the Rabinowitsch equation. Hence S(w) has a solution. ∎

**Checked degenerate cases.**
- Collinear configurations (rank 1) and a point at a "centre" are not excluded by the argument, as required.
- If w has a single colour, P_w = 1 and its minors are constants; step 4 shows they are 0 at our point.
- Dropped zero or duplicate minors do not change the solution set.
- RABQ kills imply RAB kills (P04 §7.4), so the statement covers our certificates.
- The converse is false (otherwise level n would never kill new patterns).

**Consequence used in (b).** By induction from L4, any list built with sound kills from the start contains Sol_n, and a fully decided L_n equals Sol_n (generation from a superset of Sol_{n−1} still produces every canonical v ∈ Sol_n: its prefix is canonical, and by (a) all its (n−1)-point sub-patterns are solvable).

### (b) The level-7 prediction

**Hypothesis (a′).** SzÖ's C6 equals ours; their kills are correct; they kept some unsolvable systems at level 6; at level 7 they decided every one of the 14,732 systems exactly.

**Claim.** Assume (a′) and also:
- (A1) both generators are correct (orderly generation with the heredity test returns exactly C_n(L));
- (A2) their Table 9 counts are those of their own lists;
- (A3) our kills are sound (certificates verified by the pure checker);
- (A4) our L7 is *fully decided*, i.e. every kept pattern is proved solvable (no UNDECIDED or SURV_3PRIMES, and SURV_PROVED_Q accepted as a proof);
- (A5) both systems are the same complex system up to equivalence (P04 §7 audit).

Then our |L7| = |their L7| = 4,667 and our |C8| = their |C8| = 1,565.

**Proof** [PROVED-HERE, conditional on (a′), A1–A5].
- Their kills are correct, so their L6 ⊇ Sol_6.
- Every v ∈ Sol_7 has a canonical prefix p, and by T4(a) all its 6-point sub-patterns are in Sol_6 ⊆ their L6. So by (A1) v ∈ their C7.
- Exact decisions at level 7 then give their L7 = C7 ∩ Sol_7 = Sol_7, so |Sol_7| = 4,667 (A2).
- The same argument with our L6 ⊇ Sol_6 (A3) and (A4) gives our L7 = Sol_7.
- C8 is a function of L7 alone, so both C8 lists equal C_8(Sol_7), with 1,565 members (A2). ∎

Note: the prediction does **not** need our C7 to equal theirs; our |C7| can be smaller than 14,732 (it is, whenever our L6 ⊊ theirs).

**What other outcomes would tell us.**
- *|L7| = 4,667 and |C8| = 1,565.* Consistent with (a′): a level-6 deficit would then most likely come from unsolvable systems kept by SzÖ at level 6, not from C6 differences or unsound kills of ours that matter at level 7.
  - Unsound kills of 6-point patterns that extend to no solvable 7-point pattern would remain undetected, so this is evidence, not proof.
- *|L7| < 4,667.* Either SzÖ also kept unsolvable systems at level 7 (then (a′) is false, but "time limits" would be natural at both levels), or we lost a solvable 7-point pattern (an unsound level-6 or level-7 kill, or a generator gap).
  - The second-path test (T3(c)) and controls7 separate these.
- *|L7| > 4,667.* We have a proved-solvable 7-point pattern that SzÖ do not have. Possible reasons:
  - SzÖ killed a solvable pattern at level 6 or 7, contradicting "kills correct";
  - flint's survivor proof is wrong;
  - the C6 lists differ.
  - Test: exact solution points for the extra patterns (they would be decisive).
- *|L7| = 4,667 but |C8| ≠ 1,565.* A generator difference at level 8, or equal counts of different lists.

**Practical condition.** (A4) needs our L7 to be fully decided. UNDECIDED level-7 patterns should go through the T2 tools before |L7| is compared with 4,667.

## 7. Doubts, gaps, possible errors

- **Windows is untested for all new code.** The pools are the P03 pool already used on his PC. New on Windows:
  - numpy memory-mapped tables in spawned workers;
  - `os.replace` of .npy files (with retries);
  - the generator's worker main is defined in the `__main__` script (standard spawn usage; tested only on Linux with the spawn context).
- **Replay certificates are large** (full Rabinowitsch product; up to 98 MB of text). A RABQ replay would probably be smaller; I did not measure it as a first choice. The verifier checks the 13 pass-2 test certificates (253 MB of text, 109 MB gzip) in about 10 s on 2 workers, so checking is not a problem.
- **The replay's completeness argument** relies on python-flint's documented `divmod` semantics. Soundness does not.
- **`modp_proper` stops** keep a pattern after a mod-p complete basis without a constant. This is sound (keeping is always sound); in principle a pattern whose certificate denominator is divisible by 2^61 − 1 would be missed (probability negligible).
- **T3 time profile:** different engine, different hardware, no time limits reported by SzÖ. At best weak evidence. The pilot shows that "slow" is mostly an artefact of our Q strategy.
- **T1:** the synthetic timing list is not hereditary (the late stages are under-estimated); n ≥ 9 is not implemented. controls7 relies on p03_core.control_sets (the P03 point sets), but its canonical forms come from p05_gen_ref's own brute force, and the generator does not use them.
- **T4(b)** is a conditional statement. (A4) treats SURV_PROVED_Q (python-flint's buchberger_naive) as a proof; that is a [GAP] until we have checkable survivor certificates (exact solution points or verified Gröbner bases).
- **Pilots are not results.** Nothing here interprets the level-6 run, which has not ended.
- **Projections** [CONJECTURE]. The Windows per-worker speed is assumed to be about 1.3× slower than the sandbox's (from the P04 pilots).

## 8. Credits and disclosure

- Method and reference counts: Szöllősi–Östergård (EJC 2020): Prop. 12, Lemma 7, Table 9, Remark 4.2, Thm 11.
- Orderly generation: Read; Kaski–Östergård.
- Gröbner bases: Buchberger; Gebauer–Möller criteria (Becker–Weispfenning 1993); sugar strategy (Giovini et al.).
- Rabinowitsch trick; Cayley–Menger determinants; the principal-rank property of symmetric matrices (classical linear algebra).
- Modular/trace-guided methods are a standard idea in computer algebra (e.g. Traverso's Gröbner trace algorithms; Arnold's modular methods). Our replay was written from scratch; I did not consult or copy any implementation.
- Controls: regular polygons with and without centre, hexagram plus centre, the 12-point 5-distance set (Shinohara 2008), random lattice sets, as in P03.

All code and text were written by Claude (Anthropic). AI-generated; not reviewed by a human. No third-party code was read or copied. Nothing is public.
