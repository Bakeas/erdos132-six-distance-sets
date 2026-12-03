# P06a — Close level 6, generate level 7, the certified level-7 pipeline (pilot first), and the level-7 recertification tools

Worker report, 30 Nov 2026. AI-generated (Claude, Anthropic). Unrefereed; the code has not been reviewed by a human.

All numbers marked "sandbox" come from my Linux sandbox (2 threads, 8 GB RAM, Python 3.13, python-flint 0.9.0, numpy 2.5.3), run in a folder tree that mirrors Bakeas's (`…/Erdős 132/P03, P04, P05, P06`, with a space and "ő" in the path), on his accepted files (hashes below). **Nothing was run on Bakeas's PC. Nothing in P03, P04 or P05 was changed.** A kill counts only after the engine-free re-check accepts it on his PC.

Abbreviations: **SzÖ** = Szöllősi–Östergård, EJC 27(1) (2020) #P1.23 (Prop. 12 and eq. (5) p. 13, Lemma 7 p. 8, Table 9 p. 16). **HARD6** = 001023145143223. **RAB** = the full Rabinowitsch product, **RABQ** = a sub-product found by the mod-p factor search (P04 §7.4).

## 1. Verdict

| Task | Result (sandbox) | Label |
|---|---|---|
| T0(a) | `p06_gen_check.py --t0a` runs the unchanged `..\P05\p05_gen.py` on `..\P03\L5.txt`: **537,230 patterns, content SHA-256 8f8e8379…0aba**, the `.npy` tables written and renamed, spawn workers. 4 s on 2 workers. | [CODE-VERIFIED] (sandbox) |
| T0(b) | **HARD6 is certified by `replay-normal-RABQ`** (sub-product `x1`): 854-step chain, 12,752,293 bytes, SHA-256 90f5061f…2912, 77–82 s in the worker; accepted in the worker and by the engine-free `p06_verify_recert.py`. Sandbox L6_v3 = **20,229** patterns (content SHA-256 171fd4dc…9b67). Counts only after the Windows re-check. | [CODE-VERIFIED] (sandbox) |
| T0(b), the two P05 `fail` cases | Neither an unlucky prime nor a `divmod` subtlety: both replays reached a nonzero constant (`lm_mismatch` 0), but the chain certificate was **968,251,432 and 832,656,635 bytes**, above P05's 600 MB text cap (`CERT_TEXT_CAP` in `p05_engine.run_method`), so the method reported `fail`. | [CODE-VERIFIED] (sandbox re-run) |
| T0(c) | `p06_recertify.py --level 6` stage 1: E1 with cap 180 s (lowered to 170 s for 216 patterns and 7 workers so it fits 1.5 h), retry round for memory stops (itself bounded by 1.5 h). Sandbox sample of 10 SURV_3PRIMES at 180 s: see §3.3. | [CODE-VERIFIED] (sandbox, sample) |
| T1 | **|C7| = 14,732** both from L6_v2 and from L6_v2 − {HARD6}: the two C7 pattern lists are identical (SHA-256 of the pattern lines 17b44174…a781); **no C7 pattern has HARD6 as a 6-point sub-pattern**; all 350 controls7 present. Independent check (`p05_gen_ref.py`, samples): 500/500 outputs sound, 50 parents (452 children) complete, 2 parents complete without pruning. | [CODE-VERIFIED] (sandbox) |
| T2 | `p06_rank7.py` (passes 0–4, pass M, projection), `p06_verify7.py` (engine-free pass 3 + heredity check), `p06_regen7.py`. Unchanged checker at n = 7: 1 genuine accepted, 11 tampered rejected. **Sandbox reference pilot (918 patterns + 350 controls): 654 KILL_CERT, 264 kept (all SURV_PROVED_Q), 0 controls killed, pass 3 PASS.** Hard kill + resume: identical hashes. Projection: 42 min on 2 sandbox workers (about 15–30 min on his PC); **recommended order RABQ-first**. | [CODE-VERIFIED] (sandbox); projections [CONJECTURE] |
| T3 | `p06_recertify.py --level 7` + `p06_verify_recert.py`: tested on a sandbox-only level-7 folder (6 killed patterns relabelled UNDECIDED, 3 survivors relabelled SURV_3PRIMES): 3/3 upgraded, 6/6 certified and re-verified, comparison text and seeded 200-kill sample written. Runs on Bakeas's PC only after the full level-7 run is accepted. | [CODE-VERIFIED] (sandbox test folder) |

Nothing requested is missing. Modular lifting (CRT + rational reconstruction) is **not implemented**: the RABQ replay certified HARD6, and every level-7 sandbox system was certified by the first method (§7).

## 2. Files (P06_package.zip → `…\Erdos 132\P06\`)

| File | What it does |
|---|---|
| `README_P06a.txt` | Plain-words instructions, steps (0)–(6), runtimes, which files to send. |
| `p06_gen_check.py` | T0(a), T1: runs the unchanged `..\P05\p05_gen.py` (and `p05_gen_ref.py` for `--t1-ref`) as separate programs after checking their content hashes; checks and summarises the output. |
| `p06_recertify.py` | T0(c)+T0(b) (`--level 6`) and T3 (`--level 7`): stage 1 E1 upgrade, stage 2 certificates, lists, labels, comparison (level 7). `--selftest`. |
| `p06_verify_recert.py` | Engine-free re-check of `p06_recertify.py` (standard library + `p03_cert_check.py` only). |
| `p06_rank7.py` | T2 pipeline: passes 0–4, pass M (pilot), projection, `--pilot`, `--go`, `--status`, resume. |
| `p06_verify7.py` | T2 pass 3, engine-free: self-test at n = 7, every certificate, recipes (through `p06_regen7.py`), kill list and L7, heredity check. |
| `p06_regen7.py` | Re-creates a certificate from a recipe (engine). |
| `p06_engine.py` | Engine side: each method as its own pool task; job chains; the pool (P03 pool + streaming feed). |
| `p06_util.py` | Standard-library helpers (content hashes, lists, logs, keep-awake, accepted input hashes). |
| `p05_engine.py`, `p03_core.py`, `p03_cert_check.py` | Byte-identical copies (ee04d663…, cba8a4e7…, 7eec8324…), checked by every script and compared with the P05 copies. |
| `selftest_cert6.json` | Copy of the P05 fixture (7b7c361d…). |
| `selftest_cert7.json` (+ `.content.sha256`) | A genuine level-7 chain certificate (000012311435412453355, 284 steps, 22,205 bytes, content SHA-256 3d028f93…745b). |
| `reference_logs\` | The sandbox logs cited here (index in `reference_logs\README.txt`). |

Inputs checked at start (content SHA-256): L5 80d5abff…, controls6 748d2634…, controls7 a44127de…, L6 fcf7d775…, status6 98514fae…, L6_v2 bc6a16db…, kills6_add cac7ac28…, recert6.tsv e29c8046… — all equal to the accepted values (I recomputed them from the attached files; L6_v2.txt and L6_labels.tsv were processed by script, not read by eye).

## 3. T0 — Windows checks and the last level-6 decisions

### 3.1 T0(a)
`python p06_gen_check.py --t0a` checks the content hashes of `..\P05\p05_gen.py`, `p05_gen_ref.py`, `p05_util.py`, `p05_engine.py`, `p03_core.py`, `p03_cert_check.py`, then runs `..\P05\p05_gen.py --input ..\P03\L5.txt --out gen6_check --header-tag "P03 T2"` (the P03 header line is needed for the file hash). Sandbox: 537,230 patterns, content SHA-256 **8f8e837962dae215…0aba**, 4 s. Expected on Windows: about 1 minute.

### 3.2 T0(b) — HARD6 and the replay

**Why P05 never certified HARD6.** Sandbox re-runs of the P05 methods one by one (single process, no pool):

| Method | mod p | replay over Q | certificate assembly | result |
|---|---|---|---|---|
| replay-normal-RAB | 0.04 s | 31.1 s | **480.5 s** | 722 steps, 258,656,488 bytes; checker 52 s; total 512 s |
| replay-normal-RABQ (sub-product `x1`) | 0.09 s | 16.6 s | 45.9 s | 854 steps, 12,752,293 bytes; checker 18 s; total 63 s |

So with the full product the replay itself is fast, but turning it into an integer chain (`p03_core.chain_certificate_json`) takes 8 minutes; on Windows this exceeded the 420 s hard limit in both P05 rounds, and since all methods ran inside one task, the pool killed the task and the RABQ method never ran. [CODE-VERIFIED] (sandbox)

**P06 design.** Every method is now its own pool task with its own cap (cooperative deadline) and hard limit (`cap + max(30 s, cap)`, the pool kills the worker); the runner chains the methods in the main process and records per method what happened (status, time, cap, `why`). The factor list of the first RABQ method is passed on to later RABQ methods and recorded. Order and shares of the remaining budget for the recertifier: replay-normal-RABQ 25 %, replay-normal-RABQ-p2 (2^62−57) 10 %, replay-sugar-RABQ 10 %, replay-normal-RAB 15 %, replay-normal-RAB-p2 10 %, replay-sugar-RAB 10 %, q-normal-RABQ (= P04 Q stage) 10 %, q-sugar-reduced-RAB 10 %; unused time carries over. Stop at the first accepted certificate, or at `modp_proper` (a replay of the full system finds a complete basis without a constant mod p).

**Sandbox result** (`reference_logs/final_s2_t0bc.log`, `final_s2_verify_recert6.log`): HARD6 → `kill` by replay-normal-RABQ in 76.8 s (cap 900 s; 2 workers, the other one idle; 81.7 s in an earlier run), 854 steps, 12,752,293 bytes (5,945,079 gzip), certificate SHA-256 **90f5061f01b8ec233ed92c66574aabec154b19b18a480191122e22510b572912** (the same text in every sandbox run: deterministic). `p06_verify_recert.py`: self-test (1 genuine level-6 certificate accepted, 10 tampered rejected), base = L6_v2 (bc6a16db…), 1/1 certificate verified, no control, no engine module loaded, identical hashes. Outputs: kills6_add_b.txt 4a5d9b5d…039c (1 pattern), **L6_v3.txt 171fd4dc16a364c727d476a9dd82e8a9190c76b61908ee11bce789b4daf39b67 (20,229)**. [CODE-VERIFIED] (sandbox)

On Windows the certificate's SHA-256 should be the same (exact arithmetic, deterministic method); I have not compared across machines.

**The two P05 `fail` cases.** I re-ran replay-normal-RAB on both (sandbox, no memory cap):

| Pattern | mod p | replay | assembly | why `fail` | peak memory |
|---|---|---|---|---|---|
| 001102334545342 | 0.07 s | 50.6 s | 164.0 s | certificate text too large (968,251,432 bytes) | 2.5 GB |
| 001123230231245 | 0.05 s | 27.2 s | 98.9 s | certificate text too large (832,656,635 bytes) | 2.2 GB |

In both, `lm_mismatch` = 0 (every replayed leading monomial equals the mod-p one) and the last element was a nonzero constant; the method gave up only because of P05's 600 MB cap on the certificate text (a memory-safety cap). So it is **neither an unlucky prime nor a `divmod` subtlety**. The peak memory matches the Windows retry round (largest worker 2,490 MB). For completeness at level 7: P05's `fail` status covers two different things (a bad prime, and a size cap); P06 records the reason per method (`why`), and RABQ first avoids the size problem (the RABQ certificates of these two patterns were 14.8 MB and 5.1 MB in P05). Soundness is not affected either way. [CODE-VERIFIED] (sandbox)

### 3.3 T0(c) — survivor upgrade

Stage 1 of `p06_recertify.py --level 6`: the 216 heuristic survivors (208 SURV_3PRIMES of status6.tsv, plus the 8 UNDECIDED without an E1 constant, which are exactly the 8 `modp_proper` patterns of recert6.tsv) go through E1 (`flint_naive`, python-flint's `buchberger_naive` over Z, as in P04 pass 4b). Cap 180 s per pattern, lowered so that 216 × (cap + 2 s) / 7 ≤ 1.5 h → **170 s**; the pool's hard timeout is the cap (flint cannot be interrupted otherwise). Memory stops get one retry round with ⌊W/3⌋ workers, whose cap is lowered so that the retry round also fits 1.5 h. Results: `gb_complete` → SURV_PROVED_Q (source column says so); a constant → a stage-2 target (never a kill by itself; a constant for a SURV_3PRIMES pattern would also be a red flag); a stop → label unchanged. Outputs: `upgrade6b.tsv`, and `L6_v3_labels.tsv` (pattern, colours, label, source) with its content hash.

**Sandbox measurements** [CODE-VERIFIED as measurements; the projection is a CONJECTURE]:
- `reference_logs/dev_e1_sample10.log`: the first 10 SURV_3PRIMES targets, cap 180 s, 2 workers: **6 complete bases without a constant** (43–161 s) and 4 timeouts; no constant; largest worker 949 MB.
- `reference_logs/final_s2_t0bc.log` (final code, first 4 targets): 4/4 complete (labels of that limited run: SURV_PROVED_Q 20,017, SURV_3PRIMES 204, UNDECIDED 8).
- So E1 with 30 s (P04) was simply too short for many of these systems. On his PC I expect stage 1 to take close to its limit, about 1–1.5 h (216 × ≤ 172 s / 7 workers ≤ 1.48 h). One sampled task used 949 MB, so with 1 GB per worker some may be memory-stopped; they get the retry round (2 workers, at most another 1.5 h).

Expected labels of L6_v3 if T0(b) kills HARD6 and stage 1 upgrades u patterns: SURV_PROVED_Q 20,013 + u, SURV_3PRIMES 208 − u′, UNDECIDED 8 − u″ (u = u′ + u″); by colours 3: 7, 4: 104, 5: 1,509, 6: 18,609 (total 20,229). The sandbox stage-1 test runs were limited to the first 6 and 10 targets (the full stage 1 needs about 5 h on 2 sandbox threads), so the sandbox `L6_v3_labels.tsv` hash is not a reference for Windows; `L6_v3.txt` is.

## 4. T1 — level-7 generation

`python p06_gen_check.py --t1` checks that `recert6b\L6_v3.txt` is the list recomputed by the engine-free re-check of T0(b), then runs the unchanged `..\P05\p05_gen.py --input recert6b\L6_v3.txt --out gen7 --controls ..\P05\controls7.txt` (fatal if a control is missing; the controls7 hash is checked) and summarises.

**Sandbox, both variants** (`reference_logs/dev_gen7_from_L6_v2*.log`; the wrapper run: `final_s3_t1.log`):

| | C7 from L6_v2 (20,230) | C7 from L6_v2 − {HARD6} (20,229) |
|---|---|---|
| \|C7\| | **14,732** | **14,732** |
| pattern lines (without header), SHA-256 | 17b441740dddf7cd…a781 | 17b441740dddf7cd…a781 (identical list) |
| whole file (header names the input `L6_v3.txt` and its hash) | 0a7e286f740eba08…0d16 | 9c243f8f115d48c7…496c |

- By colours: 3: 2, 4: 35, 5: 392, 6: 14,303.
- C7 patterns with HARD6 as a 6-point sub-pattern: **0** (checked against the 720-element orbit of HARD6). So C7 does not depend on the T0(b) outcome.
- Parents with at least one child: 5,393 of 20,229 (14,836 with none); maximum 86 children (000012120313221); top 10: 86, 47, 37, 36, 35, 32, 32, 31, 29, 27.
- Pruning (rows after each entry of the new column): 121,256 → 727,071 → 4,360,587 → 26,114,806 → 122,694,541 → 14,024,545 (after the T_6 lookup) → 16,753 complete candidates → 14,732 children; 666 parents with automorphisms; 8,286 tie checks.
- All 350 controls7 present. Time: 51 s on 1 sandbox worker (table T_6: 13,785,904 keys, 166 MB, 6 s).

The Windows run prints SAME/DIFFERENT against these sandbox hashes. Reading, as the orchestrator asked, without going further: C7 is a function of the level-6 list alone; equal counts do not mean equal lists.

**Independent check — samples, not a full second generation.** I measured `p05_gen_ref.py` on this L6: building its tables takes 5 s, but children of one parent take about 4 s for random parents and about 7 s on average in the completeness set (150 random parents did not finish in 10 minutes). A full run would be about 20,229 × ≥4 s ≈ 22+ CPU-hours, i.e. more than 3 h with 7 workers on his PC, so above the "about 2 h" bound. `python p06_gen_check.py --t1-ref` therefore runs, as up to 7 separate `p05_gen_ref.py` programs at once:
- soundness of 500 seeded C7 outputs (seed 20261201): canonical by brute force over 5,040 orders and every 6-point sub-pattern in L6_v3 — **500/500** (4 s);
- completeness for 50 parents: the 10 with most children, 20 seeded parents with children, 20 seeded parents of any kind — **identical, 452 children** (two programs, 3 min each);
- completeness with pruning switched off (the pure definition) for 2 seeded parents with ≤ 2 children — identical.
[CODE-VERIFIED] (sandbox)

## 5. T2 — `p06_rank7.py`, the certified level-7 rank pipeline

### 5.1 Formulation audit for n = 7
The system builder (`p03_core.build_system`) and the checker (`p03_cert_check._build_matrix`, own code) are written for any n: base point b = n − 1 = 6, the 6 × 6 matrix C[i][j] = x(i,6) + x(j,6) − x(i,j), C[i][i] = 2x(i,6) (i, j = 0..5), all 3 × 3 minors over pairs of row/column triples R ≤ S (20 triples, 210 pairs; zero and duplicate minors dropped: 96–210 kept, median 186, on 200 sampled C7 systems, against 27–55 at n = 6), colour 0 = 1, and one Rabinowitsch polynomial with the full product over the colours that occur (or a sub-product: RABQ). This is SzÖ Prop. 12 / eq. (5) for n = 7 with the same points of comparison as P04 §7 (identical matrix since C_ii = 2G_in; all (d+1)×(d+1) minors; another base point and normalisation, which change nothing; unused variables omitted [PROVED-HERE in P04]; no PSD/sign conditions in either). The necessity argument of P04 §7 is independent of n [PROVED-HERE there]: C = 2·Gram(v_0 − v_6, …, v_5 − v_6) has rank ≤ 2 for points in ℝ²; scaling makes d_0 = 1 and the minors are homogeneous; every admissible factor is nonzero at a realisation; a RABQ kill implies a RAB kill; the complex relaxation can only keep too many; heredity: SzÖ Lemma 7, and P05 T4(a) for our lists. The checker accepts minor indices 0 ≤ t < n − 1 = 6, reads n from the pattern length (21 → 7), and packs exponents below 2^22 (checked). [PROVED-HERE for the audit; CODE-VERIFIED for the tests below]

**Checker at n = 7** (`p06_verify7.py` self-test, every run; fixture `selftest_cert7.json`): the genuine certificate is accepted; rejected are a changed coefficient, a changed divisor, divisor 0, a second Rabinowitsch polynomial, the factor x2 − x1, a self-reference, **a minor with column index 6 (outside the 6 × 6 matrix)**, a colour that does not exist, the same certificate for its own first 6 points, the last 3 steps removed, and **the same certificate attached to the controls7 pattern 000001010201201033445**. 11/11 rejected. [CODE-VERIFIED] (sandbox)

### 5.2 Design (what changed from P04)
- **Input.** `gen7\C7.txt.gz`: its content hash must equal its sidecar, its header must name `L6_v3.txt` with the content hash of `recert6b\L6_v3.txt`, which must be the list recomputed by the T0(b) re-check. controls7 (a44127de…) must be entirely in C7 (fatal otherwise).
- **Chunks.** 32 chunks; the chunk of a pattern is the first 48 bits of SHA-256(pattern) mod 32 (sizes 412–501). The pilot is chunks 0 and 1 (918 patterns) — independent of the rest of the list, so the pilot sample is the same whatever T0(b) gives (C7's pattern list is identical anyway).
- **Pass 0:** all 350 controls7 through the pass-1 pipeline. A kill **or a mod-p "kill"** of a control is fatal.
- **Passes 1/2:** each system is a job: the P04 triage (Buchberger mod 2^61−1, full system, sugar, reduced inputs) as one task, then up to three methods as separate tasks, in the order chosen from the pilot: method 1 may use half of the remaining budget, method 2 half of the rest, method 3 the rest. Budget 10 s (pass 1) and 120 s (pass 2; the 40 h rule as in P04, counting a 50 % allowance for the retry round). Then a **memory retry round** with ⌊W/3⌋ workers for every system still not killed whose pass-2 record shows a memory stop.
- **Pass 3:** `p06_verify7.py` (asserts that flint, numpy, sympy and every engine module are not loaded); recipes are regenerated by `p06_regen7.py` in separate processes, with a recipe self-test (changed factor list; wrong hash). New: the **heredity check** (every 6-point sub-pattern of every L7 pattern, canonical form by its own brute force over 720 orders, is in L6_v3).
- **Pass 4:** two more primes (cap 15 s) and E1 (cap 30 s) on all kept patterns if projected ≤ 8 h.
- **Outputs** as in P04: `status7.tsv` (status6 columns + `method` + `methods_tried`), `kills7.txt.gz`, `L7.txt`, `L7_labels.tsv`, `summary7.json`, each with `.content.sha256`; `certs7\`, `res7\`, `recipes7.jsonl`.
- **Pilot:** S3 storage (so the recipe path runs on Windows), then **pass M**: on every pilot system where the triage said kill, the three methods replay-normal-RAB, replay-normal-RABQ and q-normal-RABQ (= the P04 Q stage) each separately, cap 60 s (hard 120 s), recording time, certificate size and check time (the factor search time is counted for both RABQ methods). From these it simulates each order (first method in the order that certified) and recommends: S1 must fit the disk rule, then most kills within the caps, then the shortest Q stage, then the least storage. `pilot_projection7.json` holds the per-pass projections, the worst case, storage per policy and per order, memory, the 40 h verdict and the disk-rule verdict. `--go` uses the pilot's recommended order (or `--order`) and refuses to start without a finished pilot.
- Crash safety, lock file, `--status`, BELOW_NORMAL, spawn, keep-awake, refusal on code changes: as in P04.

### 5.3 Sandbox reference pilot (`reference_logs/final_s5_pilot7.log`, `final_s5_verify7_pilot.log`)
Final code, 2 workers, 5 GB, policy S3, code default order RABQ-first.

| | Sandbox reference pilot |
|---|---|
| Sample | chunks 0 and 1 of 32 (SHA-256 rule): **918 patterns** (22 of them controls) + pass 0 on all 350 controls |
| Pass 0 | 350 × `kept_gb_complete` (triage never said kill) |
| Pass 1 (10 s) | 654 `kill`, 264 `kept_gb_complete`, 77 s wall; nothing went to pass 2; largest worker 813 MB |
| Pass 3 | PASS: 623 stored + 31 recipes (regenerated in separate processes, hash-matched; 2 tampered recipes rejected); self-test 11/11; heredity 264 × 7 sub-patterns in L6_v3; no engine module loaded |
| Pass 4 | 3 primes + E1 on all 264 kept: 264 `gb_complete` (E1 mean 0.23 s) |
| Labels | **KILL_CERT 654, SURV_PROVED_Q 264**, SURV_3PRIMES 0, UNDECIDED 0. By colours (kills/kept): 4: 0/1, 5: 2/21, 6: 652/242. All kills by replay-normal-RABQ |
| **Hashes to compare with Windows** | kills7 **c85c5a3a7fa1b5d9…5f4d**, L7 **dcb2124529a4d8c0…7564**, L7_labels **d78c494f3ed7cabf…d32d** |
| Kill + resume | SIGKILL after 50 s (pass 1 with one chunk finished, 667 of 918 systems done); the same command finished with the identical three hashes (`final_s6_*`) |
| Full-run code path | `--go --debug-limit 3 --debug-policy S1` (96 patterns): PASS; T3 on that folder (mode "full"): PASS |

**Pass M (same 654 systems, each method separately, cap 60 s):**

| Method | certified | mean time | median gz | max gz | max text |
|---|---|---|---|---|---|
| replay-normal-RAB | 654/654 | 0.55 s | 11 KB | 131,264 KB | 281 MB |
| replay-normal-RABQ | 654/654 | 0.20 s | 9 KB | 1,426 KB | 3.1 MB |
| q-normal-RABQ (P04 Q stage) | 654/654 | 0.33 s | 9 KB | 1,426 KB | 3.1 MB |

When the factor search finds that no factor is needed, all three give the same certificate; when the Rabinowitsch polynomial is needed, the full product makes the certificate larger and slower (largest: 131 MB against 1.4 MB gzip; on one system of the 30-system probe 4.97 MB against 0.21 MB). Projected full-run Q stage per order (pilot × 16.0, 2 sandbox workers): RAB-first 48 min, S1 11.8 GB (upper 18.0 GB); **RABQ-first 18 min, S1 0.48 GB (upper 0.60 GB)**; P04-first 29 min, 0.48 GB. **Recommendation: RABQ-first** (the code default, so the pilot already used it). Largest worker in pass M: 2,183 MB (a RAB replay).

### 5.4 Projection for Bakeas's PC [CONJECTURE]
- Sandbox, 2 workers (from the pilot): pass 1 21 min, pass 2 0, pass 3 11 min, pass 4 10 min, **total about 42 min**; storage S1 0.6 GB (upper bound) → policy S1.
- His PC, 7 workers, assuming a worker is about 1.3× slower than a sandbox thread (P04 experience): **about 15–30 minutes**, far below the 40 h rule and below the 2 h cost rule. The Windows pilot prints its own projection in `pilot_projection7.json`; the full run still needs GO.
- Memory: the pipeline's largest worker was 813 MB (limit 1,024 MB with 7 workers and 7 GB); a memory stop goes to the retry round with 2 workers.
- Pilot on his PC: about 5–15 minutes (most of it pass M).

## 6. T3 — recertification at level 7 and the comparison with 4,667
`p06_recertify.py --level 7 --go` (after the full run is accepted): base = `L7.txt` of the full run (hashes checked against `summary7.json`, which must be of mode "full"); stage 1 = E1 upgrade (cap 180 s, 1.5 h rule) for every kept pattern that is SURV_3PRIMES or UNDECIDED without an E1 constant; stage 2 = certificates for every UNDECIDED pattern (E1 constants first), budget 300 s per pattern, 7 workers, the same per-method tasks as T0(b); then `p06_verify_recert.py`. Outputs in `recert7\`: `kills7_add.txt`, `L7_v2.txt`, `L7_v2_labels.tsv`, `recert7.tsv`, `upgrade7.tsv`, `recert7_summary.json`, `comparison7.md`, `second_path_sample200_L7.txt` (seed 20261201, drawn from all level-7 kills: kills7 ∪ kills7_add).

The comparison prints |L7_v2| next to 4,667 with the label breakdown, whether L7_v2 is fully decided (every kept pattern SURV_PROVED_Q; that label relies on python-flint: [GAP]), |L7_v2| restricted to patterns without HARD6 as a 6-point sub-pattern (relevant only if T0(b) did not kill it; by T1 the restriction removes nothing from C7), and the reading of P05_report §6(b) with the separating tests (below / equal / above). No claim.

**Test** (sandbox only, `reference_logs/final_s8_t3_test.log`): a test folder made from the sandbox pilot, with 6 killed patterns relabelled UNDECIDED (E1 constant) and 3 SURV_PROVED_Q patterns relabelled SURV_3PRIMES. Stage 1: 3/3 `gb_complete` → SURV_PROVED_Q. Stage 2: 6/6 certified by replay-normal-RABQ in 0.1–0.3 s each; re-check PASS (level-7 self-test 10/10 tampered rejected), identical hashes; L7_v2 = the pilot's L7 again (dcb21245…). [CODE-VERIFIED] (sandbox)

## 7. Doubts, gaps, possible errors
- **Windows is untested for all new code.** The pools are the P03/P04 pool with a streaming feed (run on his PC before). New on Windows: the per-method job chains, `concurrent.futures` with spawn in `p06_verify_recert.py` (as P05), `p06_gen_check.py` running P05 scripts as subprocesses.
- **Kills of T0(b) count only after the Windows re-check.** The HARD6 certificate is deterministic; its SHA-256 (90f5061f…2912) is recorded in `recert6b\journal.jsonl`, so it can be compared.
- **Stage 1 at level 6 is only sampled in the sandbox** (full: about 5 h on 2 threads). Its result changes labels only (and possibly adds stage-2 targets), never the list by itself.
- **The sandbox and Windows pilots can legitimately differ** on borderline systems (time caps); at level 7 every sandbox pilot system finished far below its caps (largest method time 3.5 s in a 30-system probe), so I expect identical kill/L7/label hashes. `status7.tsv` contains times and is never comparable.
- **Memory.** In pass M a RAB replay used up to 1.8 GB (a 131 MB gzip certificate). With 7 workers and 7 GB on his PC, such tasks will be memory-stopped in pass M (recorded as a failure of that method; harmless). The pipeline itself (RABQ-first) used at most 0.8 GB per worker in the sandbox pilot.
- **Pass M simulation** uses 60 s per method, not the 10 s / 120 s budget split of passes 1/2; it can only overstate a method's success. The recommendation is printed, the orchestrator decides (`--order`).
- **Recipes** were regenerated only on the same machine (31/31 in the sandbox pilot); cross-machine regeneration is untested, as in P04.
- **SURV_PROVED_Q** rests on python-flint's `buchberger_naive` ([GAP], as in P04/P05).
- **Modular lifting not implemented** (not needed so far). If the full level-7 run leaves certifiable-looking patterns (E1 constant) that every replay fails on, it is the next tool.
- **No interpretation.** Equal counts (|C7| = 14,732; sandbox |L6_v3| = 20,229) do not mean equal lists.

## 8. Credits and disclosure
- Method and all reference counts: Szöllősi–Östergård (EJC 2020): Prop. 12 and eq. (5) (p. 13), Lemma 7 (p. 8), Table 9 (p. 16), Thm 11 (p. 12).
- Orderly generation: Read; Kaski–Östergård.
- Gröbner bases: Buchberger; Gebauer–Möller criteria (Becker–Weispfenning 1993); sugar strategy (Giovini et al.).
- Trace and modular methods: the idea is Traverso's Gröbner trace algorithms and Arnold's modular methods; our replay (P05) and its use here were written from scratch.
- Controls: regular polygons with and without centre, hexagram plus centre, the 12-point 5-distance set (Shinohara 2008), random lattice sets (P03/P05).

All code and text were written by Claude (Anthropic). AI-generated; not reviewed by a human. No third-party code was read or copied. Nothing is public.
