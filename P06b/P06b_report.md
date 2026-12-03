# P06b — Finish the chain: T0 sandbox reference of the full level-7 run, T1 level-n pipeline, T2 controls 8–13, T3 generator for n ≥ 9, T4 the chain n = 8 … 14

Worker report, 30 Nov / 1 Dec 2026. AI-generated (Claude, Anthropic). Unrefereed; the code has not been reviewed by a human.

All numbers marked "sandbox" come from my Linux sandbox (2 threads, 8 GB RAM shared by all processes, Python 3.13.18, python-flint 0.9.0, numpy 2.5.3, sympy 1.14.0), in a folder tree `…/Erdos 132/P03, P04, P05, P06, P06b` that mirrors Bakeas's, on his accepted files (hashes below). Sandbox times are inflated: several jobs shared the 2 threads most of the time. **Nothing was run on Bakeas's PC. Nothing in P03, P04, P05 or P06 was changed.** Kills count only after the engine-free re-checks on his PC.

Abbreviations: **SzÖ** = Szöllősi–Östergård, *Constructions of maximum few-distance sets in Euclidean spaces*, Electron. J. Combin. 27(1) (2020) #P1.23 (refereed). Table 9 is on p. 16. **RABQ/RAB** = Rabinowitsch sub-product / full product (P04 §7.4). Pattern lists are compared by **content SHA-256** (uncompressed ASCII, LF); "pattern lines" = the list without the three `#` header lines.

## 1. Verdict

| Task | Result (sandbox) | Label |
|---|---|---|
| T0 | Unchanged P06 code, sandbox L6_v3 = the accepted list: C7 = 14,732 (same hashes as Windows); pilot = the Windows pilot (c85c5a3a…, dcb21245…, d78c494f…); **full run: 10,065 KILL_CERT, \|L7\| = 4,667** (kills7 6824f0e7…, L7 89b0f642…, labels 0bd39b01…: PROVED_Q 4,664, 3PRIMES 3); recertification: the 3 upgraded, 0 new kills → **\|L7_v2\| = 4,667**, all SURV_PROVED_Q (L7_v2 89b0f642…, labels 3dad98a8…). Equal to SzÖ's 4,667 (not interpreted). | [CODE-VERIFIED] (sandbox) |
| T1 | `p06b_rankn.py` / `p06b_verifyn.py` / `p06b_regenn.py` / `p06b_recertify.py` / `p06b_verify_recert.py` for `--level n`, inputs read and hash-checked at run time. **Regression `--level 7 --pilot` reproduces c85c5a3a…, dcb21245…, d78c494f… exactly.** Unchanged checker at n = 8: genuine certificate accepted, **13 tampered rejected** (incl. a controls8 pattern and column 7 outside the 7 × 7 matrix); n = 8 … 14: checker equations = engine equations, index limits; reading: no limit for n ≤ 14 besides ≤ 6 colours. | [CODE-VERIFIED] (sandbox); reading [PROVED-HERE] |
| T2 | controls8 … controls13 = **267, 157, 68, 24, 8, 3** patterns (own exact canonical-form code; = P05's controls7 at n = 7; = brute force on samples). **Exactly three control sets reach 13 points: R13, R12 + centre, H13 (hexagram + centre)**; controls13 = their 3 patterns. | [CODE-VERIFIED] (sandbox) |
| T3 | `p06b_gen.py`: level 8 via the unchanged p05_gen.py; level ≥ 9 own generator (recursive canonical forms with all achieving orders, join construction). Proofs of completeness/soundness. **Identical to p05_gen.py at n = 6 (537,230), 7 (14,732), 8 (1,565)**; identical to brute force on small lists; **full independent second generation of C9 … C14: identical**. | [PROVED-HERE] (algorithm); [CODE-VERIFIED] (sandbox) |
| T4 | SzÖ reading with quotes (§7.1). **Sandbox chain from the sandbox L7_v2: \|C_n\| = 1,565, 635, 228, 62, 15, 3, 0 for n = 8 … 14 — equal to every #CGM of Table 9; no kill at any level ≥ 8; \|L8_v2\| = 1,565 (= "up to (5)")**; every kept pattern SURV_PROVED_Q. **Final L13 = exactly the three canonical patterns of R13, R12 + centre, hexagram + centre (= controls13); C14 = ∅.** The orchestrator's remark is correct, with hidden assumptions H1–H8 and refinements for P07 (§7.4). | [CODE-VERIFIED] (sandbox); remark [PROVED-HERE, conditional] |

Nothing requested is missing. The Windows chain is planned (README, §8); it starts after the orchestrator has accepted the P06 full level-7 run and its recertification. Not done (scope): solving the 13-point systems (P07), a second independent pipeline (P08).

## 2. Files (P06b_package.zip → `…\Erdos 132\P06b\`)

| File | What it does |
|---|---|
| `README_P06b.txt` | Plain-words instructions: exact commands in order, runtimes, what to send, where to stop. |
| `p06b_rankn.py` | T1: the certified rank stage for `--level n` (passes 0–4, pass M, projection, pilot/go/status, resume), generalised from `p06_rank7.py`; `--level 7 --pilot` is the regression test. |
| `p06b_verifyn.py` | T1: engine-free pass 3 (standard library + checker): self-test at the run's level, all certificates, recipes, lists, heredity against L_{n−1} with an exact canonical-form search. |
| `p06b_regenn.py` | Re-creates certificates from recipes (engine; started by pass 3). |
| `p06b_recertify.py`, `p06b_verify_recert.py` | T1: survivor upgrade + certificates for any level n ≥ 8, and its engine-free re-check. |
| `p06b_checker_tests.py` | T1: the unchanged checker at n = 8 … 14 (equations vs the engine, limits, genuine + 13 tampered certificates per level, canonical-form search vs brute force). |
| `p06b_controls.py` | T2: builds/re-checks `controls8.txt` … `controls13.txt` from `p03_core.control_sets()` (seed 20261126) with its own canonical-form code. |
| `p06b_gen.py` | T3: C_n from L_{n−1}: level 8 runs the unchanged `..\P05\p05_gen.py`; level ≥ 9 the own generator (plain Python). Fatal control check. |
| `p06b_gen_validate.py` | T3 validation harness (sandbox; optional for Bakeas). |
| `p06b_chain.py` | T4: levels 9, 10, … one after the other (gen → pilot if > 300 → full → recert), stop rules, `--status` table, `--szo-convention` lists. |
| `p06b_util.py` | Standard-library helpers; the input rules of every level (`prev_list`), SzÖ Table 9, the shipped control hashes. |
| `p06_engine.py`, `p05_engine.py`, `p03_core.py`, `p03_cert_check.py` | Byte-identical copies (b866af7e…, ee04d663…, cba8a4e7…, 7eec8324…), checked at every start and compared with `..\P05`, `..\P06`. |
| `controls8.txt` … `controls13.txt` (+ `.content.sha256`) | T2 control lists. |
| `selftest_cert7.json` … `selftest_cert14.json` (+ `.content.sha256`) | Genuine certificates for the self-tests (7: P06's; 8, 9: found by the engine; 10–14: a level-7 certificate re-indexed to an n-point pattern, see §4.3). |
| `reference_logs\` | The sandbox logs and summaries cited here (index in `reference_logs\README.txt`). |
| `sandbox_tests\` | The small sandbox helpers (fixtures, chain driver). |

## 3. T0 — sandbox reference of the full level-7 run (unchanged P06 code)

Inputs: the attached `L6_v3.txt` (content 171fd4dc…9b67, = the accepted value) in `P06\recert6b\`. Because the level-6 recertification folder itself was not attached, `recert6b\verify_recert_summary.json` is a **sandbox stand-in** written by me (it says so inside; it records the hash that your Windows re-check computed). Then exactly as on Windows: `p06_gen_check.py --t1` → C7, `p06_rank7.py --pilot`, `p06_rank7.py --go` (RABQ-first, S1: free disk 31.9 GB ≥ 0.6 + 30 GB), `p06_recertify.py --level 7 --go`; 2 workers, 5 GB.

| | Sandbox reference | Windows (orchestrator, 30 Nov) |
|---|---|---|
| C7 | 14,732; content 9c243f8f…496c; pattern lines 17b44174…a781 | same |
| pilot (2 chunks, 918) | kills7 c85c5a3a…5f4d, L7 dcb21245…7564, L7_labels d78c494f…d32d; RABQ-first recommended | same three hashes |
| **full run** pass 0 | 350 × kept_gb_complete (3 s) | — |
| pass 1 (10 s) | 10,063 kill, 4,667 kept_gb_complete, 2 kept_q_cap; 21 min; largest worker 1,164 MB | — |
| pass 2 (120 s) | the 2 capped systems, both killed (19 s): 001023032111425141524, 001102113323245324251 | — |
| **kills7.txt.gz** | **10,065**, content **6824f0e783bea3521ea803c70b485515e2c022552eabb113913f43c0ab5db0fe** (all by replay-normal-RABQ; 10,065 stored, 0 recipes, 0.45 GB) | (pending) |
| **L7.txt** | **4,667**, content **89b0f6421788dac3162666d64e3da18a972e1a5685e31da2a1440c08318aa7d8** | (pending) |
| pass 3 | PASS: 10,065 certificates accepted and hash-matched, heredity 32,669 sub-patterns in L6_v3, no engine module loaded (404 s) | — |
| pass 4 | 3 primes on all 4,667; E1 sample 1,000: 998 complete, 2 timeouts → E1 on all | — |
| **L7_labels.tsv** | SURV_PROVED_Q 4,664, SURV_3PRIMES 3, UNDECIDED 0; content **0bd39b0139f12f01d5e23b7a8ace925d7bd0c8860c8941543cf63fd31e1889b2** | (pending) |
| status7.tsv | d030bf73…762f (contains times: never comparable) | — |
| by colours (kills / kept) | 3: 0 / 2; 4: 1 / 34; 5: 30 / 362; 6: 10,034 / 4,269 | — |
| time per pass (2 workers, shared CPU) | pass 0 3 s, pass 1 21 min, pass 2 19 s, pass 3 7 min, pass 4 16 min (≈ 45 min) | — |
| **recertification** (`p06_recertify.py --level 7`) | stage 1: the 3 SURV_3PRIMES (001023100411404204530, 001023103414400452154, 001102120034534354431) → E1 complete in 33–67 s → SURV_PROVED_Q (largest worker 1,833 MB); stage 2: 0 targets | — |
| **kills7_add.txt** | **0** patterns, content e3b0c442…b855 (the empty list) | — |
| **L7_v2.txt** | **4,667** = L7, content **89b0f642…a7d8**; re-check PASS | — |
| **L7_v2_labels.tsv** | **SURV_PROVED_Q 4,667**; content **3dad98a8d78fa4ebbbb3397d8c62a1883b648ca8a1484d9a5e371c4170120c8c**; by colours 3: 2, 4: 34, 5: 362, 6: 4,269 | — |
| upgrade7.tsv / recert7.tsv | 617461aa…846e / 439ef110…2484 | — |
| **|L7_v2| next to SzÖ** | **4,667 vs 4,667 (difference 0)** — numbers only | — |

How to compare with Windows: kills7, L7 and L7_v2 must be identical. A difference is acceptable only on borderline timing cases (e.g. the two pass-2 systems above needed more than the 10 s of pass 1); a pattern that is KILL_CERT here and SURV_PROVED_Q there (or vice versa) would be a contradiction. The labels file can differ only between SURV_3PRIMES and SURV_PROVED_Q (E1 timeouts). [CODE-VERIFIED] (sandbox)

All later sandbox work (T1–T4) uses this L7_v2.

## 4. T1 — the level-n pipeline

### 4.1 Design (what changed against P06; nothing in P06 itself)
`p06b_rankn.py`, `p06b_verifyn.py`, `p06b_regenn.py`, `p06b_recertify.py`, `p06b_verify_recert.py` are the P06 files with the level as a parameter. The engine is not touched: `p03_core.py`, `p05_engine.py`, `p06_engine.py` and the checker `p03_cert_check.py` are byte-identical copies (checked at every start and compared with `..\P05`, `..\P06`).

| P06 (level 7) | P06b (level n) |
|---|---|
| inputs hard-wired (`recert6b\L6_v3.txt`, `gen7\C7.txt.gz`, `..\P05\controls7.txt`) | `p06b_util.prev_list(n)` (Decision 3): L_{n−1} = `..\P06\recert7\L7_v2.txt` (n = 8) or `recert<n−1>\L<n−1>_v2.txt` (n ≥ 9). It must be the list recomputed by its engine-free re-check (`verify_recert_summary.json`: PASS, same content hash), equal `recert<n−1>_summary.json` (whose re-check passed), and the level-(n−1) run must be a FULL run whose pass 3 passed and whose L<n−1>.txt is the recertification's base (`..\P06\summary7.json` for n = 8). **No level-7 hash is hard-coded.** n = 7 (regression only): `..\P06\recert6b\L6_v3.txt` = 171fd4dc…. |
| C7 header must name L6_v3 | C_n's header must name L_{n−1} with its content hash; sorted, distinct, C(n,2) entries, header count |
| controls7 (350) | `controls<n>.txt` with the shipped hash and count (T2); every pattern in C_n (fatal) |
| run folder `P06\` / `pilot7\` | `rank<n>\` / `pilot<n>\`; all file names carry n (`status<n>.tsv`, `kills<n>.txt.gz`, `L<n>.txt`, `L<n>_labels.tsv`, `summary<n>.json`, `certs<n>\`, `res<n>\`, `recipes<n>.jsonl`) |
| pass 3 `p06_verify7.py` | `p06b_verifyn.py`: level from `run_config.json`; self-test with `selftest_cert<n>.json` (or the highest level below, with a note); tamper battery adapted to n; **heredity** of every (n−1)-point sub-pattern against L_{n−1} with an exact search over point orders (own code, prefix pruning) — brute force over (n−1)! orders is impossible at n = 14 |
| `--go` needs a pilot | the same; a level with ≤ 300 candidates may run without a pilot (README) |
| pilot projection | + recommended `--workers` if the largest worker came within 80 % of its per-worker limit; + the 2 h cost-rule verdict; + if no pilot system reaches the Q stage, the default order RABQ-first is kept (a bug found here: with an empty pass M the tie-break chose RAB-first; fixed, and ties now prefer RABQ-first) |
| — | `--level 7 --pilot` checks the result against the accepted P06 pilot hashes (fatal if different) |
| `p06_recertify.py --level 6/7` | `p06b_recertify.py --level n` (n ≥ 8): base `rank<n>\L<n>.txt` checked against `summary<n>.json` (FULL, pass 3 PASS); outputs in `recert<n>\` (`kills<n>_add.txt`, `L<n>_v2.txt`, `L<n>_v2_labels.tsv`, `recert<n>.tsv`, `upgrade<n>.tsv`, `recert<n>_summary.json`, `comparison<n>.md`, `second_path_sample200_L<n>.txt`). It always runs the re-check, even when nothing is to be done, so the next level always reads a re-checked list. Level 6/7 logic (HARD6, L6_v2, the P05 inputs) was removed. |
| memory | the same pools and retry rounds; `--workers`/`--ram-gb` as before (7 / 7 GB default) |

### 4.2 Regression at n = 7 [CODE-VERIFIED] (sandbox)
`p06b_rankn.py --level 7 --pilot` (the same 918 patterns, all 350 controls, policy S3, RABQ-first): **kills c85c5a3a…5f4d, L7 dcb21245…7564, L7_labels d78c494f…d32d — identical to the P06 pilot** (the script checks this itself: three `[OK] REGRESSION` lines). Pass 3 with `p06b_verifyn.py`: 623 stored + 31 recipes (regenerated by `p06b_regenn.py`), self-test at level 7 with 12 tampered versions rejected, heredity 1,848 sub-patterns by the new exact search. Pass M: all three methods 654/654 (end-to-end run; in the development run the P04 method had 1 cap) → RABQ-first. (Log: `reference_logs/t1_regression7/`, made with the final package.)

### 4.3 The unchanged checker at n = 8 … 14 [CODE-VERIFIED] (sandbox) + reading
`p06b_checker_tests.py` (13 s, RESULT: PASS; log `reference_logs/t1_checker_tests.log`):
- **(A) Equations.** For one control pattern per n (n = 14: a 13-point control plus one more point), the checker's own rebuild (its matrix C with base point n−1, its `_det3`, its Rabinowitsch polynomial) equals the engine's system (`p03_core.build_system`, python-flint): n = 8: 630 minor pairs, 526 kept by the engine and identical, 104 zero/duplicate; n = 9: 1,596 / 1,363; n = 10: 3,570 / 2,371; n = 11: 7,260 / 5,011; n = 12: 13,695 / 7,110; n = 13: 24,310 / 8,265; n = 14: 41,041 / 40,325. Rabinowitsch identical at every n.
- **(B) Limits, n = 8 … 14.** Minor index n−1 rejected ("bad minor index set"); index n−2 accepted as an index; a 7th colour, a length ≠ C(n,2), and an exponent 2^22 are rejected.
- **(C) Certificates.** n = 8 (required): the genuine certificate `selftest_cert8.json` (pattern 0000011200223343544354533215, 285 steps, RABQ factor x1, minor indices up to 6, found by the engine; it is an 8-point pattern containing the level-7 kill 000012311435412453355 — C8 itself has no kills, see T4) is **accepted, and all 13 tampered versions are rejected**: a coefficient changed, a divisor changed, divisor 0, a second Rabinowitsch polynomial, factor x2 − x1, a self-reference, **column index 7 (outside the 7 × 7 matrix)**, row index 7, a colour that does not exist, the certificate for its own first 7 points, the last 3 steps removed, the generators reordered, and **the same certificate for the controls8 pattern** 0000010102012010… . The same battery passes at n = 9 (engine-found, 285 steps, indices up to 7) and n = 10 … 13 (13 tampered each), and at n = 14 (12 tampered; there is no controls14).
- **(D)** The exact canonical-form search of `p06b_verifyn.py` equals brute force over all 8! and 9! orders on shuffled control patterns.

Fixtures for n = 10 … 14 are **embedded** certificates: the P06 level-7 certificate (284 steps, RABQ) re-indexed by a monotone map of its 6 non-base points into 0 … n−2 (largest index n−2 used) on an n-point pattern whose sub-pattern on those points plus the base point n−1 is the killed 7-point pattern. Every minor keeps its polynomial, so the chain stays valid; the checker verifies it from scratch on the n-point pattern. They test the checker at level n (matrix size, index range), not the engine. (The engine found only trivial 5-step certificates for padded patterns at n = 10, 11 and ran out of memory at n = 12, so I did not use it there.)

**Reading of `p03_cert_check.py` (limits for n ≤ 14).** n is read from the pattern length (C(n,2), n ≥ 4); nothing else depends on n except the allowed minor indices 0 ≤ t < n−1 and the number of possible minors. Colours: characters 0–5 only (≤ 6 colours), variables x1 … x_{k−1}, u (≤ 6 variables, independent of n). Exponent packing: 24 bits per variable, every exponent checked below 2^22 (chains) / 2^23 (expanded form) before multiplying, so no carries for any n. Integers unbounded; no limit on generators or steps. **Conclusion: no limit for n = 8 … 14 besides ≤ 6 colours; only the cost grows.** [PROVED-HERE by reading + CODE-VERIFIED by (A)–(C)]

### 4.4 Recertifier at level n [CODE-VERIFIED] (sandbox)
Used at every level of the sandbox chain (T4): level 8: 1 SURV_3PRIMES → E1 complete in 19 s → SURV_PROVED_Q; re-check PASS (0 new kills). Levels 10 and 11: 1 SURV_3PRIMES each, level 12: 2 → E1 complete (9–28 s) → SURV_PROVED_Q; levels 9 and 13: nothing to do (the re-check ran anyway). Every re-check PASS; no new kill at any level.

## 5. T2 — exact positive controls for n = 8 … 13 [CODE-VERIFIED] (sandbox)

`p06b_controls.py` takes all n-point subsets of the exact control sets of `p03_core.control_sets()` (seed 20261126; only the point sets are taken from P03 code) and computes canonical forms with its **own** exact search (no code shared with either generator). Checks: at n = 7 it reproduces P05's controls7.txt exactly (350, a44127de…1934, made by brute force over 5,040 orders); at n = 8 (40 seeded subsets, all 40,320 orders) and n = 9 (3 subsets, all 362,880 orders) it equals plain brute force; 20 random relabellings give the same form.

| n | count | content SHA-256 | colours | first source sets |
|---|---|---|---|---|
| 8 | **267** | f262c2a88b7830fbf792f4e6f577d43de56d5993fb3cbfa548223a9bcadcfe65 | 4: 11, 5: 94, 6: 162 | H13 (hexagram+centre), R12+centre, E12, R13, … |
| 9 | **157** | 60802935587a2d61f013640b785a2ded20f08ed20d299795d1a5e1ac7c6b318b | 4: 3, 5: 47, 6: 107 | |
| 10 | **68** | 4f27d36960481a7f30a5325ea38b4dd480b26858f9e22895f8c5777cc7211204 | 5: 18, 6: 50 | |
| 11 | **24** | c62dcb43a94fe844873ab6f671ea2a4ced160b3d7caae5d9b203ffb2e4f9841f | 5: 4, 6: 20 | H13 11, R12+centre 5, E12 3, R10+centre, R11, R11+centre, R12, R13 1 each |
| 12 | **8** | a60e10cc3c5f70f4978d50716aeb807a1ec957e018b5786368db371c5f67ae63 | 5: 1, 6: 7 | H13 3, E12 1 (5 colours), R11+centre, R12, R12+centre, R13 1 each |
| 13 | **3** | fb0a3f12f5be59500b60503c9102eb9c8ec92bb7b6faa996b672311add04bb17 | 6: 3 | R13, R12+centre, H13 |

**Control sets that reach 13 points: exactly three — R13, R12 + centre, and the hexagram + centre (H13)**; so controls13 contains exactly the three maximum sets of SzÖ Theorem 16:
- R12 + centre: `000001010201201021100033445503435450043535401045353410205453431201055443321100`
- H13: `000001010201201021100100223310203231120303214123030241513230204514133220054411`
- R13: `001102120321304231405324150534251504435251403453524130254534231201554433221100`

(The 12-point sets with ≤ 6 distances are R12, R11+centre, E12 and three random triangular-lattice sets that reproduce E12's pattern.) A cross-check that was not planned: C8 generated from controls7 as the parent list (both p05_gen.py and the own generator) is exactly controls8 (267, f262c2a8…). In production these lists are fatal checks: every controls<n> pattern must be in C_n, and pass 0 must never kill one.

## 6. T3 — `p06b_gen.py`: generation for n ≥ 9

### 6.1 Design
- **Level 8** runs the unchanged `..\P05\p05_gen.py` (content hashes of it and of the files it imports checked first), as P06 did for level 7. **Level ≥ 9** uses the own generator (plain Python, no numpy), because p05_gen.py's 64-bit keys cannot hold 3·C(8,2) = 84 bits (P05 report §5(h)). Both write the P05 format: three `#` header lines (the second names the input and its content hash — `p06b_rankn.py` checks it), sorted, LF, gzip mtime 0, `.content.sha256`, `perparent<n>.tsv`, plus `gen<n>_summary.json`. `--controls` is fatal; resumable (chunk files with their own content hash, re-verified at the merge); spawn workers at BELOW_NORMAL; `--status`.
- **Canonical forms (option 2 of P05 §5(h)).** `Canon.co(w, k)` returns canon(w) **and all point orders achieving it**, computed from canon(w − i) and their achieving orders — the rule of `canon6_via_table5`, applied recursively down to 3 points (brute force there), with memoisation instead of a stored table T_{n−2} (memo per size, cleared at 600,000 entries). No full table of L_{n−1} or T_{n−2} is built.
- **Candidates (join construction).** Every child v of a parent p has v − (n−2) ∈ L. The first n−2 points of v carry the canonical prefix r of p, so the new point's colours towards 0 … n−3 must form an "extension column" turning r into a member of L. These columns are collected once (`build_ext`) from every member q and every point i of q, along every order of q − i that gives r. Colours not in r are matched in every injective way to the colours of p not in r or to new colours (numbered by first appearance); the last edge (n−2, new) takes every colour. Each candidate is then checked exactly: a colour-multiplicity invariant of every v − j against those of L (quick filter), then canon(v − j) ∈ L for all j, and canonicity (no order whose first n−1 points give p yields a smaller vector).

### 6.2 Proofs [PROVED-HERE]
**Lemma A (prefix).** The first C(k−1,2) entries of canon(w) are min_i canon(w − i). *Proof.* For a point order o, those entries are the edges among its first k−1 points, and first-appearance renaming of a prefix is the renaming of that prefix; so they equal rename(w restricted to o's first k−1 points) ≥ canon(w − o_last) ≥ min_i canon(w − i), with equality for i achieving the minimum, an achieving order of w − i, and i last. The lexicographic minimum first minimises the prefix. ∎ Hence the achieving orders of w are exactly (o′, i) with canon(w − i) minimal, o′ achieving for w − i, and the full vector minimal; and the prefix of a canonical vector is canonical.

**Lemma B (completeness of the candidates).** If v ∈ C_n(L) with parent p = v − (n−1), the construction produces v. *Proof.* p is canonical (Lemma A) and in L. Let r = p's first n−2 points (canonical). v − (n−2) ∈ L, so some q ∈ L, point i, bijection φ (new ↦ i) and colour bijection ψ match them; φ restricted to 0 … n−3 maps r onto q − i, so (φ(0), …, φ(n−3)) is an achieving order of q − i (canon(q − i) = r). Along it `build_ext` stores i's column with q's colours mapped to r's names (forced by first-appearance renaming, = ψ⁻¹ there) and the other colours named by first appearance. In v those other colours are distinct and each is a colour of p outside r or new; `children` tries every such injective assignment and every colour of the last edge. ∎

**Lemma C (soundness).** Every output has ≤ 6 colours, v − (n−1) = p ∈ L, canon(v − j) ∈ L for all j (exact, Lemma A), and canon(v) = v: by Lemma A the minimal prefix is p (all canon(v − j) ≥ p) and the achieving orders are (o′, j) with canon(v − j) = p; none gives a smaller vector (j = n−1 contributes the automorphisms of p). The invariant filter only rejects v with some v − j whose invariant no member of L has. ∎ So the output is exactly C_n(L), each child once.

### 6.3 Validation [CODE-VERIFIED] (sandbox; logs `reference_logs/t3_*`)
| Test | Input | Result |
|---|---|---|
| (a) vs p05_gen.py, n = 6 | L5 (922; P03's pattern list af6db080…, re-built as the canonical 5-point sub-patterns of L6_v3, which gives exactly P03's list) | **537,230, pattern lines a8eb9ace…c137 = P03/P06 T0(a) C6** (8f8e8379…0aba with P03's header); 2 min, 1 worker; 5.1 M candidates |
| (a) vs p05_gen.py, n = 7 | L6_v3 (20,229) | **14,732, identical list (17b44174…a781)**; 37 min, 1 worker on a shared CPU |
| (a) vs p05_gen.py, n = 8 | sandbox L7_v2 (4,667) | **1,565, identical list (23fbb9d5…69bf)**; 22 s |
| (a′) vs p05_gen.py, n = 8 | controls7 (350) as the parent list | 267 = 267, identical (and = controls8) |
| (b) vs p05_gen_ref.py (brute force) | L4 (24) → C5 | **1,193 = 1,193**, identical (59b3bfef…, = P05's) |
| (b) vs p05_gen_ref.py | P05's 144-pattern test list (6 points) → C7 | **16 = 16**, identical |
| (c) soundness + completeness, n = 9 | C9 from sandbox L8_v2 | 200 seeded outputs canonical and hereditary; 20 seeded parents (11 with children): the independent search finds the same 18 children |
| (c) soundness + completeness, n = 10 | C10 from sandbox L9_v2 | all 228 outputs canonical and hereditary; all 635 parents: the same 228 children (91 s) |
| (c′) all parents, n = 9 … 14 | every level of the sandbox chain | **identical at every level**: n = 9: all 1,565 parents → 635 children (210 s); n = 10: 635 → 228 (91 s); n = 11: 228 → 62 (30 s); n = 12: 62 → 15 (11 s); n = 13: 15 → 3 (4 s); **n = 14: all 3 parents of L13 → 0 children = \|C14\|** (1 s); all outputs canonical and hereditary |

The independent search used in (c) shares no code with the generator: canonical forms by `p06b_verifyn.canon_search` (exact prefix search), candidate columns enumerated entry by entry, pruned only by the necessary condition "the pattern on the points seen so far plus the new point is a sub-pattern of some member of L" (canonical forms of all sub-patterns of the members), then the full definition.

**Time and memory.** n = 9 from 1,565 parents: 5 s with 2 workers (111,254 candidates: 105,713 rejected by the invariant, 4,813 not canonical, 93 not hereditary, 635 children); n = 10 … 14: seconds each. The own generator's memory stayed far below 1 GB (the memo and the extension table are small at these list sizes). On Bakeas's PC (7 workers) the generation of levels 9–14 should take seconds to a minute each [CONJECTURE].

## 7. T4 — the chain n = 8 … 14

### 7.1 What SzÖ's Table 9 counts (read first; quotes with page numbers)
All quotations from SzÖ (EJC 27(1) 2020 #P1.23, refereed); page numbers are the journal's.

1. **"6-distance" = exactly 6 in their definition; the search covers at most 6.**
   - p. 1 (abstract), p. 2: a set is an s-distance set "if the set of mutual distances … has cardinality exactly s".
   - p. 10, footnote 1: "Several authors, see e.g. [30], prefer to call a set X an s-distance set if |A(X)| ⩽ s."
   - p. 7, §3.1: "We generate the candidate Gram matrices G of order n with at most s distinct off-diagonal entries with orderly generation".
   - So both rows of Table 9 count patterns with **at most** 6 colours, as our lists do. Theorem 16 (p. 15) is about exactly 6; at 13 points the two readings agree because no 13-point planar set has ≤ 5 distances (g(5) = 12, Erdős–Fishburn 1996 [CITED, refereed]).
2. **#CGM at n is generated from the filtered list of the level below.**
   - p. 9, §3.3: "Now given a set L_i …, we inductively build up larger matrices via the orderly generating algorithm, and we test whether (a) each of their i × i principal submatrices belong to the set L_i up to equivalence (see Lemma 7); and (b) whether they themselves satisfy the system of equations (3) of Proposition 8. The matrices surviving both tests then form the set L_{i+1}."
   - p. 13: "The search in the general case is analogous to what is described in Section 3.3, with the only difference that it starts with the (d + 2) × (d + 2) candidate Gram matrices, and then it uses Proposition 12 for pruning."
   - p. 10 (the only explanation of the two rows, given for Table 4): "the entry in the first row shows the number of i × i candidate Gram matrices (CGM) found during the augmentation step, while the entry in the second row shows the number of matrices surviving the rank condition".
   - Reading: **#CGM at n = |C_n(L_{n−1})|** (heredity test (a) only), **"#CGM up to (5)" at n = |L_n|** (also test (b) with system (5) of Prop. 12). These are exactly our C_n and our (fully decided) L_n.
3. **No filter counts for n ≥ 9.** p. 10, for Table 4: "Since for i = 8 this second round of filtering was not effective, we stopped performing it on larger matrices." For Table 9 there is no such sentence (p. 16: "Refer to Table 9 for the number of intermediate objects found."), but in all five tables (4, 6, 7, 8, 9) the second row stops right after the first column where both rows are equal (Table 9: 1,565 = 1,565 at n = 8). **Reading [CONJECTURE about their procedure; not stated for Table 9]:** from n = 9 on they did not run test (b), so their L_n = C_n for n ≥ 8, and #CGM at n ≥ 10 is generated from the unfiltered C_{n−1}.
4. **Adapted comparisons.** n = 8: |C8| ↔ 1,565 and |L8_v2| ↔ 1,565. n = 9: |C9| (from our L8_v2) ↔ 635. n ≥ 10: our filtered chain is comparable with their #CGM only where our filter at n−1 removed nothing; so `p06b_chain.py --szo-convention` also generates C_n(C_{n−1}) for n ≥ 10 without any rank test ("SzÖ convention") and compares those.

### 7.2 The sandbox chain from the sandbox L7_v2 (numbers only; not interpreted)
`p06b_gen.py --level 8` (unchanged p05_gen.py), `p06b_rankn.py --level 8 --pilot/--go`, `p06b_recertify.py --level 8 --go`, then levels 9–14 the same way (own generator; pilots at 8 and 9, levels ≤ 300 without a pilot). 2 workers, 5 GB, shared CPU. This is the development run (logs `reference_logs/t4_chain_dev/`); the end-to-end run of the final package (§7.5, logs `reference_logs/t4_chain/`) gave identical lists at every level. [CODE-VERIFIED] (sandbox)

| n | \|C_n\| | SzÖ #CGM | C_n pattern lines (SHA-256) | kills (certified) | \|L_n\| | labels after the run | \|L_n_v2\| after recert | SzÖ "up to (5)" | labels of L_n_v2 |
|---|---|---|---|---|---|---|---|---|---|
| 8 | **1,565** | 1,565 | 23fbb9d5…69bf | **0** | 1,565 | PROVED_Q 1,564, 3PRIMES 1 | **1,565** | 1,565 | PROVED_Q 1,565 |
| 9 | **635** | 635 | 6cd4b870…db6e | 0 | 635 | PROVED_Q 635 | **635** | — | PROVED_Q 635 |
| 10 | **228** | 228 | 57e66504…467a | 0 | 228 | PROVED_Q 227, 3PRIMES 1 | **228** | — | PROVED_Q 228 |
| 11 | **62** | 62 | ae99a6ff…dfe1 | 0 | 62 | PROVED_Q 61, 3PRIMES 1 | **62** | — | PROVED_Q 62 |
| 12 | **15** | 15 | 0ad68752…d26b | 0 | 15 | PROVED_Q 13, 3PRIMES 2 | **15** | — | PROVED_Q 15 |
| 13 | **3** | 3 | fb0a3f12…bb17 | 0 | 3 | PROVED_Q 3 | **3** | — | PROVED_Q 3 |
| 14 | **0** | 0 | e3b0c442…b855 (empty) | — | — | — | — | — | — |

- By colours: C8 4: 14, 5: 143, 6: 1,408; C9 4: 4, 5: 53, 6: 578; C10 5: 19, 6: 209; C11 5: 4, 6: 58; C12 5: 1, 6: 14; C13 6: 3.
- **Every candidate of every level 8 … 13 was kept**: the mod-p triage gave a complete basis without a constant for all of them (and for all controls), and E1 over Q proved every one solvable over ℂ (after the recertifier's longer E1 for the 5 SURV_3PRIMES: 1 at n = 8, 10, 11, and 2 at n = 12, 9–28 s per round). So L_n_v2 = L_n = C_n for n = 8 … 13; the "SzÖ convention" lists are therefore the same: 635, 228, 62, 15, 3, 0.
- **No certified level-8 kill** (none to check twice; SzÖ's filter also removed nothing at n = 8).
- Every controls<n> pattern was in C_n (fatal checks passed) and none was killed (pass 0 and the list).
- Every pass 3 passed (heredity of all L_n against L_{n−1}, self-tests at the run's level with fixtures 8 … 13); every recertification re-check passed.
- Content hashes of L_n_v2: L8 23fbb9d5…, L9 6cd4b870…, L10 57e66504…, L11 ae99a6ff…, L12 0ad68752…, L13 fb0a3f12… (equal to the C_n pattern lines, since nothing was killed). Labels files of the development run (they also record where each label came from, so they differ between runs even when the labels agree): L8_v2 2db2dfe5…, L9_v2 f314b4c3…, L10_v2 9a6e8176…, L11_v2 291954c8…, L12_v2 486c6049…, L13_v2 6daf3031….
- **Independent second generation of every level 9 … 14** (`p06b_gen_validate.py --samples … --n-parents 0`, different method, no shared code; §6.3): identical lists, including **C14 = ∅** (from the 3 parents of L13: 18 candidates in the generator, all rejected; the independent search over all columns of all 3 parents finds none).
- Time per level (sandbox, 2 workers, shared CPU): level 8: gen 18 s, pilot ≈ 1 min, full run ≈ 10 min (pass 1 27 s, pass 4 9 min = E1 on 1,565), recert 1 min; level 9: gen 5 s, pilot ≈ 1 min, full ≈ 10 min (pass 4 9 min); level 10: ≈ 13 min (pass 4 12 min); level 11: ≈ 8 min; level 12: ≈ 3 min; level 13: ≈ 1 min; level 14: 1 s. Total ≈ 50 min, almost all of it E1 (labels only).

### 7.3 The leaves
**Final L13 = exactly the three canonical control patterns of controls13**, i.e. the patterns of R13, R12 + centre and the hexagram + centre (H13), each labelled **SURV_PROVED_Q** (E1 complete basis without a constant; python-flint):
- `000001010201201021100033445503435450043535401045353410205453431201055443321100` (R12 + centre)
- `000001010201201021100100223310203231120303214123030241513230204514133220054411` (H13)
- `001102120321304231405324150534251504435251403453524130254534231201554433221100` (R13)

**C14 is empty** (both generators). Not done (P07): solving the three 13-point systems.

### 7.4 The orchestrator's remark — checked
**(i) "If C14 generated from our L13 is empty, no 14-point 6-distance pattern has a complex solution; this gives g(6) ≤ 13 relative to the soundness of the checker and the completeness of the generators."** — **Correct**, and the sandbox chain does end with C14 = ∅. Precisely:

*Statement [PROVED-HERE, conditional on H1–H8 below].* If C14(L13) = ∅, then no 14-point pattern with at most 6 colours has a complex solution of its system S, and in particular no 14 distinct points in ℝ² have at most 6 distinct distances. Hence a planar set with at most 6 (in particular exactly 6) distances has at most 13 points.

*Proof.* Let v be a 14-point pattern (≤ 6 colours) whose system S(v) has a complex solution (a planar point set gives a real one: squared distances, scaled so that colour 0 is 1; nonzero and pairwise distinct, so every Rabinowitsch factor is nonzero; C = 2·Gram(v_i − v_base) has rank ≤ 2). By heredity (P05 T4(a), over ℂ) every sub-pattern on k points also has a complex solution. By induction on k = 4 … 14 every such sub-pattern's canonical form is in L_k: for k = 4 by P03's L4; for k > 4 all its (k−1)-point sub-patterns are in L_{k−1}, so its canonical form is in C_k(L_{k−1}) (generator completeness), and it is not killed (a verified certificate would prove S unsolvable). At k = 14 this puts canon(v) in C14(L13) = ∅. ∎

*Hidden assumptions (each is needed):*
- **H1 Checker soundness.** An accepted certificate proves that S has no complex solution. `p03_cert_check.py` rebuilds every equation itself from the pattern string and multiplies out exactly; tamper batteries run at every pass 3 and now at n = 8 … 14. No human review and no second, independent checker program yet. [GAP]
- **H2 Formulation at every n.** The checker's equations are necessary conditions for a planar realisation: base point n−1, all 3 × 3 minors of the (n−1) × (n−1) matrix, colour 0 = 1, the allowed factors x_i, x_i − 1, x_i − x_j (P04 §7 [PROVED-HERE there], for all n); RABQ kills imply RAB kills; test (A) shows that checker and engine build the same system for n = 8 … 14 [CODE-VERIFIED].
- **H3 Generator completeness at every level**: P03 (n ≤ 6), p05_gen.py (n = 7, 8), p06b_gen.py (n ≥ 9). Proofs: P05 T1 and Lemmas A–C here; tests: §6.3, including full independent second generations of C9 … C14 and C14 = ∅ by both. [PROVED-HERE for the algorithms; CODE-VERIFIED; not a formal verification of the code — P08's independent pipeline addresses this]
- **H4 Input bookkeeping.** C_n is generated from exactly the list that was kept and re-checked at level n−1, and every kill at every level was verified by an engine-free re-check. Enforced by the hash chain (`prev_list` refuses anything else) and by the levels 4–7 history (P03–P06, accepted).
- **H5 Base of the induction**: L4 = all 25 canonical 4-point patterns except the monochromatic K4 (its 3 × 3 matrix C has determinant 4 ≠ 0 at d = 1, so no complex solution) — P03.
- **H6 "≤ 6 colours" convention.** Lists contain patterns with 1 … 6 colours (characters 0–5); the generators never create a 7th colour; the checker refuses one. A 14-point set with exactly 6 distances and one with fewer are both covered; patterns with ≥ 7 distances are outside the statement, as they should be.
- **H7 Degenerate cases.** Coincident points are excluded (distances nonzero); collinear sets are included (rank 1); a centre point is not special; the normalisation uses only that colour 0 is a nonzero distance (the minors are homogeneous).
- **H8 Decisions are exact.** python-flint only finds certificates and gives SURV_PROVED_Q labels; no kill and no list depends on floating point or on flint's answers.
- **Not needed for (i):** the labels SURV_PROVED_Q / SURV_3PRIMES / UNDECIDED (keeping is always sound), and reality / positive semidefiniteness (the complex relaxation only keeps more).

**(ii) "If our final L13 consists exactly of the canonical patterns of R13, R12 + centre and hexagram + centre, the classification needs one more step (P07): each of these patterns has, up to similarity, exactly one real planar realisation."** — **Correct, with refinements.** In the sandbox, L13 is exactly these three patterns.
1. By the induction above, the pattern of every 13-point planar set with ≤ 6 distances is in L13; so every such set realises one of the three patterns, and P07 must find **all** real planar realisations of each.
2. "Exactly one up to similarity" must be read for **point sets**, not for solutions: one pattern can have several solutions (x_1, …, x_5) that give the same point set with another labelling, and also non-real or non-planar solutions. SzÖ p. 16 describe exactly this: for the 13-gon pattern they discard "the meaningless complex solutions satisfying v² − v + 1 = 0" and obtain six values of v (roots of one degree-6 polynomial), and "All these solutions correspond to the regular convex 13-gon"; for R12 + centre, two solutions "are permutation equivalent, thus represent isometric configurations". So P07 must (a) find all complex solutions of each zero-dimensional system, (b) keep the real ones with positive squared distances and C positive semidefinite of rank ≤ 2 (conditions the complex relaxation did not use), (c) reconstruct the points (SzÖ Theorem 11) and show they are all similar to the known set.
3. Theorem 16 says "exactly 6 distances"; at 13 points this equals "at most 6" (g(5) = 12), so (ii) gives SzÖ's Theorem 16 for both readings.
4. If L13 had contained more patterns (e.g. UNDECIDED ones), (ii) would still work, but P07 would also have to show that those have no real planar realisation.

**"Survivor proofs matter only for the intermediate count comparisons."** — **Correct** for (i) and (ii): keeping is always sound, so no label changes a logical conclusion. Labels matter (1) for comparing |L_n| with SzÖ's "up to (5)" counts (20,229, 4,667, 1,565), which needs fully decided lists (P05 T4(b), assumption A4); (2) for the amount of work left in P07 (every UNDECIDED 13-point leaf would have to be handled there; here there are none); (3) for the size of later C_n (an unsolvable pattern that is kept can only add candidates). In this chain every kept pattern of every level 7 … 13 is SURV_PROVED_Q, so (1) holds in our sense — still resting on python-flint ([GAP]).

### 7.5 End-to-end test of the final package [CODE-VERIFIED] (sandbox)
A fresh folder tree: `P05\` (unchanged), `P06\` (with the T0 outputs above), `P06b\` from the package; then exactly the README's commands, in this order: `p06b_controls.py --out-dir controls_check` (PASS, the six lists identical to the shipped ones), `p06b_checker_tests.py` (PASS), `p06b_gen.py --level 8`, `p06b_rankn.py --level 8 --pilot` (102 systems, 0 kills; pass M empty → order stays RABQ-first), `--go`, `p06b_recertify.py --level 8 --go`, `p06b_chain.py --auto --from 9` (pilot at 9; levels 10–13 without a pilot; stopped by itself at "C14 is EMPTY"), `--szo-convention`, `--status`, and finally the regression `p06b_rankn.py --level 7 --pilot`. **Every step ended with RESULT: PASS.** C_n and L_n_v2 are identical to the development run at every level (the C_n files are identical including their header lines), C14 = ∅, the SzÖ-convention lists are 635 / 228 / 62 / 15 / 3 / 0, and the regression reproduced c85c5a3a…, dcb21245…, d78c494f…. Only the labels before recertification differ (E1 timeouts): level 8 had PROVED_Q 1,565 here (dev: 1 SURV_3PRIMES), level 10 PROVED_Q 228 (dev: 227 + 1); levels 11 and 12 as in the dev run (1 and 2 SURV_3PRIMES); after recertification every pattern is SURV_PROVED_Q in both runs. Times (2 workers, less sharing than before): controls 15 s, checker tests 13 s; level 8: gen 16 s, pilot 23 s, full run 5 min, recertification < 1 s; levels 9–14 with `--auto`: 31 min; `--szo-convention` 15 s; regression ≈ 13 min. Logs: `reference_logs/t4_chain/` (this run) and `reference_logs/t4_chain_dev/` (the development run).

## 8. Plan for Bakeas's PC, projections

Order (README_P06b.txt has the exact commands and the files to send after each step):
1. **Now, any time** (1 process, low priority, ≈ 1 min each): `p06b_controls.py --out-dir controls_check` and `p06b_checker_tests.py`.
2. **After the P06 full level-7 run has finished**: `p06b_rankn.py --level 7 --pilot` (regression; ≈ 5–15 min; three `[OK] REGRESSION` lines expected).
3. **After the orchestrator accepted the P06 full run and P06's `recert7`**: `p06b_gen.py --level 8` (≈ 1 min) and `p06b_rankn.py --level 8 --pilot` (≈ 1–3 min). **STOP: send gen8 + pilot8 and wait for GO.**
4. After GO: `p06b_rankn.py --level 8 --go` and `p06b_recertify.py --level 8 --go`.
5. After GO: `p06b_chain.py --auto --from 9`, then `--szo-convention` and `--status`.

Projections [CONJECTURE; from the sandbox. In P06 a Windows worker was about half as fast as a sandbox thread (level-7 pilot, pass 1: 38 s × 7 workers on Windows against 63 s × 2 in the sandbox), so 7 Windows workers ≈ 1.7 × 2 sandbox threads]:

| Step | Sandbox (2 workers, shared) | His PC (7 workers), expected |
|---|---|---|
| controls + checker tests | 15 s + 13 s | ≈ 1 min |
| regression pilot level 7 | ≈ 13 min (pass M ≈ 8 min) | ≈ 5–10 min (P06's own pilot took 4 min) |
| level 8: gen / pilot / full / recert | 16 s / 23 s / 5 min / < 1 s (end-to-end run) | ≈ 1 / 1 / 3–5 / 1 min |
| levels 9–14 (`--auto`) | 31 min (end-to-end run; ≈ 90 % E1 labels in pass 4) | ≈ 15–25 min |
| `--szo-convention` | ≈ 10 s | seconds |
| disk | < 10 MB per level ≥ 8 (no certificates: no kills) | the same |
| memory | largest measured worker 1.2 GB (level 7); levels ≥ 8 small | fine with 7 workers / 7 GB |

The level-8 pilot's own projection (sandbox) said "pass 4: 3 min"; the real pass 4 took 9 min — the pilot's 102 systems were faster than average for E1. Nothing here approaches the 2 h rule; `p06b_chain.py --auto` stops by itself if a pilot projects more than 2 h. One bound is not covered by a pilot: the recertifier's stage 1 (E1 with up to 180 s for every SURV_3PRIMES) is limited by design to 1.5 h per level; in the sandbox it took seconds (0–2 targets per level). If a slower PC lets many E1 runs of pass 4 hit their 30 s cap, stage 1 grows towards that bound — the log prints its own projection first.

**What could differ on Windows.** Only if his L7_v2 differs from the sandbox L7_v2 (89b0f642…, 4,667). Then everything from level 8 on is computed from his list; the scripts check his hashes at run time. Labels can differ between SURV_PROVED_Q and SURV_3PRIMES (E1 timeouts); kills and lists must not differ except on capped borderline systems.

## 9. Doubts, gaps, possible errors
- **Windows is untested for all new code.** The pools, job chains, journals and spawn workers are P06's (run on his PC); new on Windows are the own generator's spawn pool (`multiprocessing.Pool` with an initializer that loads a pickle written by the same run) and the new folders `gen<n>\`, `pilot<n>\`, `rank<n>\`, `recert<n>\` (short paths).
- **The level-7 inputs on Windows are not known to me.** Everything after level 7 in this report is computed from the SANDBOX L7_v2. If the Windows L7_v2 differs, the Windows chain will differ from my reference from level 8 on; the scripts read and check the Windows hashes at run time (Decision 3).
- **The sandbox level-6 re-check stand-in.** `P06\recert6b\verify_recert_summary.json` in my sandbox was written by me (the folder was not attached); the list itself is the attached L6_v3.txt with the accepted hash. On Windows the real file exists.
- **Label caveats.** SURV_PROVED_Q rests on python-flint's `buchberger_naive` ([GAP], as in P04–P06). After recertification every kept pattern of levels 7 … 13 is SURV_PROVED_Q (5 of them needed the recertifier's longer E1 cap).
- **Fixtures 10–14 are embedded level-7 certificates** (§4.3); they test the checker at those n, not the engine. Fixture 8 and 9 were found by the engine for padded patterns (C8 and C9 have no kills of their own).
- **Generator completeness rests on proofs (Lemmas A–C) plus tests.** The tests are strong (identical to p05_gen.py at n = 6, 7, 8 on full lists; identical to brute force on small lists; a full independent second generation at n = 9 … 14 by a different method), but they are not a formal verification of the code.
- **SzÖ's procedure for n ≥ 9 is inferred** (they wrote the stopping rule only for Table 4). If they did run the rank test at n ≥ 9, their #CGM would still equal ours here, because our rank test removed nothing at any level ≥ 8.
- **Pass M at levels without kills** measures nothing; the order then stays RABQ-first (fixed in this package; the sandbox level-8 full run was made before the fix with the tie-break order RAB-first, which made no difference because no level-8 system reached the Q stage).
- **"largest worker memory 0 MB"** at levels ≥ 8: the pool samples worker memory only during longer tasks; the triage tasks finished too fast to be sampled. In the pipeline itself memory was never a problem. (One sandbox-only helper ran out of memory: the engine on a padded 12-point pattern while making a self-test fixture; that is why fixtures 10–14 are embedded certificates. It is not part of the Windows steps.)
- **Sandbox times are not projections for Windows**; each level has its own pilot projection on his PC.
- **Memory recommendation in the projection counts pass M.** The "recommended --workers" line uses the largest worker of the whole pilot, including pass M, whose full-product (RAB) replays can use 2 GB; pass M is not part of the full run. At level 7 (regression) the sandbox pilot therefore printed "--workers 1"; at levels ≥ 8 pass M was empty and nothing was recommended. Harmless, but read that line with this in mind.

## 10. Credits and disclosure
- Method and all reference counts: Szöllősi–Östergård (EJC 2020): Prop. 12 and eq. (5) (p. 13), Lemma 7 (p. 8), §3.1 orderly generation (p. 7), §3.3 the search (p. 9), Table 9 (p. 16), Theorem 16 (p. 15).
- g(6) = 13: Wei (EJC 2012), hand proof; g(5) = 12: Erdős–Fishburn (Discrete Math. 160, 1996); uniqueness of the 12-point 5-distance set: Shinohara (2008).
- Orderly generation: Read; Kaski–Östergård. Gröbner bases: Buchberger; Gebauer–Möller criteria (Becker–Weispfenning 1993); sugar strategy: Giovini et al. Trace and modular ideas: Traverso, Arnold (the idea only; our code is our own).
- Controls: regular polygons with and without centre, hexagram plus centre, the 12-point 5-distance set (Shinohara 2008), random lattice sets (P03/P05).

All code and text were written by Claude (Anthropic). AI-generated; not reviewed by a human. No third-party code was read or copied. Nothing is public.
