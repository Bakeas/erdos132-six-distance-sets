# P03 — Certified n = 5 stage, level-6 generation, engine benchmark, Gate G1

Worker report, 28 Nov 2026. AI-generated (Claude, Anthropic). Unrefereed; the code has not been reviewed by a human.
Built over two worker sessions (26 and 28 Nov). On 28 Nov the code was re-audited, several defects were fixed (listed in §7), and every script was re-run from scratch.

**Where the numbers come from.** Every number below is from the Linux sandbox:
- 2 threads, Python 3.13, python-flint 0.9.0;
- run from a folder whose path contains a space and "ő";
- reference logs in `P03_package.zip`.

Bakeas's Windows run is still pending, and it is the measurement that decides Gate G1.

Abbreviations:
- **SzÖ**: Szöllősi–Östergård, EJC 27(1) (2020) #P1.23.
- **Table 9**: SzÖ p. 16. #CGM for n = 4, 5, 6, 7: 25, 1193, 537,230, 14,732. "#CGM up to (5)": 24, 922, 20,229, 4,667.
- **Prop. 12**: SzÖ p. 13.

## 1. Verdict

| Task | Result | Label |
|---|---|---|
| T1 | \|L4\| = 24, \|C5\| = 1193, **\|L5\| = 922 = SzÖ**. Every one of the 271 kills at n = 5 (and the 1 at n = 4) has a Nullstellensatz certificate Σ c_k f_k = D ≠ 0, Rabinowitsch polynomial included. A separate pure-Python checker verifies each certificate twice. Everything runs natively in python-flint; WSL is not needed. **None of the 175 five-point controls is killed.** | [CODE-VERIFIED] (sandbox) |
| T2 | **\|C6\| = 537,230 = SzÖ.** Generation takes 7 s of wall time. With the hereditary test switched off, the same generator gives 968,093, which equals the independent Burnside count from P02. Brute-force checks pass. All 341 six-point controls are in C6. | [CODE-VERIFIED] (sandbox) |
| T3 | Two python-flint engines, run on the same 200 systems. **E2 (our certified pipeline)** is about 4× faster on average than **E1 (flint's `buchberger_naive`)**: 0.43 s vs 1.81 s per system. E2 kills more systems within each cap, and every E2 kill carries a checked certificate. **0 contradictions** on the 199 systems both engines decided. No control is killed. | [CODE-VERIFIED] (sandbox) |
| T4 | Projected level-6 wall time on Bakeas's PC (estimate): **19–33 h** for pass 1 (10 s budget per system) and **27–48 h** for a single 60 s pass. Recommendation: **GO with the engine change already made (E2, python-flint only, no Singular)**. This is conditional on the G1 line that `p03_bench6.py` prints on his PC, and on a decision about certificate storage (≈ 46 GB if every certificate is stored). | [CONJECTURE] (projection) |

## 2. How the certified kill works (plain words)

A pattern is killed only when we can write down an **explicit algebraic proof** that its equations have no complex solution, and a **second, tiny program that shares no code with the solver** confirms that proof. Everything else is kept, which is always safe.

**Equations.** These are SzÖ Prop. 12 with d = 2:
- C[i][j] = x(i,b) + x(j,b) − x(i,j), and C[i][i] = 2x(i,b), with b the last point. SzÖ write C = G_in + G_jn − G_ij + δ_ij with the CGM diagonal equal to 1; this is the same matrix.
- All 3×3 minors of C.
- Colour 0 is set to 1.
- The Rabinowitsch polynomial 1 + u·∏x_i(x_i−1)∏(x_i−x_j).

**Level 5 (certificate form "cof").** Our Buchberger (sugar strategy, Gebauer–Möller criteria) runs over Q and records how every basis element was made. When a nonzero constant appears, walking that record backwards gives the integer cofactors c_k of the input equations, with Σ c_k f_k = D.

**Level 6 (pipeline E2).**
- (a) Buchberger modulo p = 2^61 − 1 on the full system. This is **triage only**.
- (b) If (a) finds a constant, a search mod p for a *short* Rabinowitsch product Q (often Q = 1, or a single factor such as x_1).
- (c) Exact Buchberger over Q on {minors, 1 + u·Q}. This writes a **chain certificate**: a list of steps B·E_t = Σ P·(input or earlier E), each step an exact integer identity, ending in a nonzero constant.
- (d) The independent checker.

Mod-p results never kill anything (policy 2 is respected): they only choose what to try over Q.

**Why the chain form at level 6** [CODE-VERIFIED]. The chain *is* a Nullstellensatz certificate, written as a straight-line program; multiplying it out gives the c_k. Expanded, the certificates are **3× to 2,000× larger**. I tried this on 13 systems:
- 58 KB → 125 MB;
- 113 KB → 25 MB;
- one did not finish (it hit the 2-million-term cap).

So level 6 stores the chain form. Level 5 uses the expanded form (22 MB in total).

**Soundness of the checker** [PROVED-HERE].
- The checker rebuilds every input equation from the pattern string by itself.
- It accepts a "RABQ" factor only if it is x_i, x_i − 1 or x_i − x_j with i < j. Each of these is nonzero at every admissible point, so u = −1/Q(x) turns a genuine solution into a solution of the certified system.
- It allows at most one Rabinowitsch polynomial. Two would be unsound, because they share u.
- It verifies every step by exact integer arithmetic. Each E_t lies in the ideal over Q, because B ≠ 0 is a unit in Q.
- So a nonzero constant at the end means 1 ∈ I, and therefore no complex solution exists.

**Negative tests** [CODE-VERIFIED]. Two of these tests are built into the scripts, so Bakeas's run repeats them:
- `p03_n5_certified.py` Part E: 9 tampered versions of a level-5 ("cof") certificate are all rejected;
- `p03_bench6.py` Part G: 8 tampered versions of a level-6 chain certificate (1413 steps) are all rejected.

The tampered versions cover:
- D changed, or D = 0;
- a coefficient or divisor changed;
- a generator removed;
- two Rabinowitsch polynomials;
- an inadmissible factor;
- a minor index outside the matrix;
- a step referring to itself;
- the same certificate attached to a *proved* survivor (complete basis over Q).

Ad hoc tests in the sandbox, not in the package:
- A level-6 certificate relabelled to 75 other valid patterns: all 75 rejected.
- 30 level-5 certificates relabelled (520 patterns): 519 rejected. The one accepted is correct, not a bug: its two used minors do not involve the changed edge, and the engine kills that pattern too.
- Dropping the final rescaling step of a chain is still accepted, correctly: the step before it is already a nonzero constant.

## 3. T1 — `p03_n5_certified.py`

Run settings: cap 5 s per system, 2 workers, 1043 s.

- **Level 4:** 25 patterns → 24. The only kill is the monochromatic K4.
- **Level 5, hereditary test:**
  - 1193 patterns pass;
  - a second count gives the same: 1205 − 12 patterns with a monochromatic K4 = 1193.
- **Level 5, rank test:**
  - 271 certified kills, so **|L5| = 922**;
  - of the 922 kept, 587 are *decided* survivors (complete Gröbner basis with no constant) and 335 are undecided at the cap;
  - 0 certificates rejected, 0 worker errors.
- **Robustness:** the slowest kill took 0.24 s against the 5 s cap, so the kill set does not depend on machine speed.
- **Hashes:**
  - L5.txt SHA-256 `80d5abff73ffcf515d85ecfe9ae5cec504c8cdc55bb71520055eef6ab541a794`. This is identical in four separate runs (26 and 28 Nov, caps 1, 2 and 5 s).
  - certs_n5.jsonl.gz (272 certificates) SHA-256 `553cb5b67d04010dd52b68883d160a51213ed897242deace691c1ac52b54eb59`.
  - The standalone checker (`python p03_cert_check.py certs_n5.jsonl.gz`) verifies all 272. SHA-256 of the sorted list of verified patterns: `ea6025bd73920e13cac468f057cdfa29b0d7ed21c5734546f69d82674512a3d1`.
- **Second check:** the saved certificate file is re-read and re-checked in the main process: 272 ok. They are exactly the killed patterns, and L5 = C5 minus them.
- **Certificate sizes at n = 5:**
  - median 174 terms, max 134,861 terms;
  - largest coefficient 1566 bits;
  - checking time: median 1 ms, max 1.1 s, 3.8 s for all of them.
- **Positive controls:** the control sets are R5–R13, R5⁺–R12⁺ (including R9⁺ and R12⁺), H13, E12, 10 random triangular-lattice sets and 5 random square-lattice sets, every one with ≤ 6 distances (checked exactly).
  - They give **175 distinct 5-point patterns, all in L5, none killed**.
  - They give 23 four-point patterns, all in L4.
  - E12 is a 12-point 5-distance subset of the Eisenstein lattice with squared distances {1, 3, 4, 7, 9}, found by an exact search. By Shinohara 2008 [CITED; refereed; uniqueness theorem; page not checked] the 12-point 5-distance set is unique up to similarity, so this is that set.

## 4. T2 — `p03_gen6.py`

- **Method:** orderly generation with a table-driven canonicity test. A child is canonical iff, for every point j, canon(child − j) ≥ parent; equality cases are resolved through the stored relabellings. The hereditary test is applied entry by entry.
- **Result:** 922 parents → **537,230** in 7.3 s wall on 2 workers.
  - By number of colours: 3: 7, 4: 4,939, 5: 117,807, 6: 414,477.
  - C6.txt.gz SHA-256 `49c49eb21f2dc2d9902a041e1159a0c8299587c8974b43f5d81fa9ab3ae2b0f1`.
- **Check A:** the same code with the hereditary test off, run on all 1205 canonical 5-patterns, gives **968,093 = the Burnside count** (P02 Part B, which shares no code). Filtering that list afterwards gives exactly C6.
- **Check B:** brute force over all 720 relabellings:
  - 300 sampled members are canonical and hereditary;
  - the full child lists of 4 parents are identical (1342, 127, 0, 79 children).
- **Check C:** 341 distinct six-point control patterns, all in C6.
- **Independence caveat:** Check A uses the same canonicity routine. The independent second generation path is deferred to P08, as instructed.

## 5. T3 — `p03_bench6.py`

**Setup.**
- Main sample: 200 systems, seed 20261126; SHA-256 of the sorted list `293c5c56…6f13`.
- Colours used in the main sample: 4: 1, 5: 47, 6: 152.
- E2 was also run on a disjoint sample of 1000 more systems (seed 20261128), to tighten the mean.
- Hard cap 60 s per engine and system.
- One process pool per engine, so peak memory belongs to one engine only.

| | E1 flint `buchberger_naive` over Z | E2 certified pipeline |
|---|---|---|
| Outcomes (200 systems) | 193 kill, 6 complete basis, 1 timeout | 194 kill, 6 kept (complete basis mod p) |
| Time per system: median / 90% / max | 0.073 / 4.5 / 60.1 s (timeout) | 0.098 / 1.06 / 15.0 s |
| Mean, 200 systems | 1.81 s | 0.43 s |
| Mean, 1200 systems | — | 0.674 s (95% CI 0.485–0.896) |
| Kill rate, cap 1 s | 78.5% | 86.5% (n = 1200: 85.7%) |
| Kill rate, cap 10 s | 91.5% | 96.5% (96.25%) |
| Kill rate, cap 60 s | 96.5% | 97.0% (96.92%) |
| Certificate | none | chain; checked in the worker and again from disk (194/194 ok, 16.8 s) |
| Certificate time (kills, n = 1163) | — | writing: median 0.006 s, max 9.5 s. Checking: median 0.022 s, max 9.5 s |
| Certificate size (kills) | — | gzip: median 9.8 KB, 90% 321 KB, max 2.96 MB, mean 89 KB. Largest integer: median 762 bits, max 737,468 bits |
| Peak RAM per task | **2.5 GB** | **≤ 0.38 GB** |

For comparison, SzÖ's killable fraction is 96.23%.

**Agreement** [CODE-VERIFIED].
- Both engines decided 199 systems and agree on all 199. **There are no contradictions.**
- 1 system was killed by E2 only: E1 timed out on it.

**Positive controls at n = 6.** 40 controls: 39 kept with a complete basis mod p, 1 undecided at a 10 s cap. None was killed, and the mod-p triage never said "kill" for any of them.

**Other observations.**
- 55% of the kills need *no* Rabinowitsch factor at all: the minors alone have no solution with colour 0 = 1.
- Restricting the Q stage to the minors that the mod-p proof used changes neither the time nor the size (tested on 70 systems). The size comes from coefficient growth over Q.
- xz compression saves only 20% compared with gzip and is about 50× slower. Not worth it.

## 6. T4 — Gate G1

**Projection on Bakeas's PC** [CONJECTURE, estimate].

The sandbox needs 100.5 CPU-hours for all 537,230 systems with the 60 s budget (95% CI 72–134) and 70.3 CPU-hours with a 10 s budget (60–81).

Two things about his PC are unknown:
- **Per-thread speed.** In P02 the same single-threaded job took 245.6 s on his PC and 131 s here, so his PC is about **1.9×** slower per thread. Uncertain range 1.5–2.5.
- **Effective parallelism of 7 workers on 8 threads.** It is 7 if the CPU has 8 real cores, and about 4–5 if it has 4 cores with hyper-threading.

| Speed factor / effective workers | 60 s single pass (CI) | 10 s pass 1 |
|---|---|---|
| 1.5 / 7 | 21.6 h (15.5–28.6) | 15.1 h |
| 1.9 / 7 | 27.3 h (19.7–36.3) | 19.1 h |
| 1.9 / 5 | 38.2 h (27.5–50.8) | 26.7 h |
| 1.9 / 4 | 47.8 h (34.4–63.5) | 33.4 h |
| 2.5 / 4 | 62.9 h (45.2–83.6) | 43.9 h |

**What decides the gate.** `p03_bench6.py` on his PC prints the line "GATE G1 on this machine (7 workers)" for both budgets. It uses times measured under full load, so it already includes his CPU speed and hyper-threading. **That line decides G1.**

**Undecided systems, which make L6 larger than 20,229** [CODE-VERIFIED proportions; extrapolated].

| Budget per system | Not killed | Of these, undecided (no complete mod-p basis) |
|---|---|---|
| 10 s | 3.75% → about 20,100 | 0.83% → about 4,500 |
| 60 s | 3.08% → about 16,600 (±3,000) | 0.17% → about 900 |

- Surviving with a complete mod-p basis means "almost surely a survivor". The policy keeps these.
- SzÖ's 3.77% is about 1.3 standard errors from our 3.08%.
- **Pre-registered check:** the final |L6| must be ≥ the true count. If our final |L6| (with all survivors proved) came out *below* 20,229, either SzÖ kept undecided systems or the two formulations differ. Our certificates make our side checkable.

**Certificate storage** [CODE-VERIFIED sizes; extrapolated]. Storing every chain certificate as gzip would take **46 GB (CI 40–53 GB)**. Options for the orchestrator:

| Option | What is stored | Disk |
|---|---|---|
| S1 | everything | about 46 GB |
| S2 | certificates ≤ 100 KB gz (82.5% of kills); for the rest a recipe: pattern, factor list and the SHA-256 of the certificate text. The engine is deterministic, so anyone can regenerate the certificate and check it with the independent checker. | 5.9 GB |
| S3 | as S2, with the threshold at 300 KB | 12.8 GB |

Every certificate is checked **at creation** in every option.

**Rough level-7 estimate** [CONJECTURE].
- The rank test looks cheap:
  - 4 exact 7-point controls: kept, 0.03–0.06 s each;
  - 4 "C7-like" samples (extensions of likely-L6 bases): 3 certified kills and 1 kept, all ≤ 0.07 s;
  - this suggests minutes to about an hour for 14,732 systems.
- **The cost at level 7 is generation, not ranking** [GAP]. Pure-Python canonicalisation of 6-point sub-patterns ran at about 80 columns per second, and there are up to 6^6 columns for each of about 20k parents.
- P05 needs a lookup design. My proposal: a sorted int64 array of all relabellings of L6 members (about 20k × 720 ≈ 15M entries, about 120 MB), so membership becomes a binary search with no canonicalisation. Plus numba.

**Recommendation: GO** — python-flint only, with the engine change already made (E2 instead of `buchberger_naive`). Singular is not needed. Run as two passes:
- pass 1 with a 10 s budget, which should meet the 48 h gate even in the pessimistic case;
- pass 2 with a 120 s budget, only on the ≈ 4,500 undecided systems.

Conditions:
- (i) Bakeas's bench prints "within the threshold" for pass 1;
- (ii) the orchestrator chooses a storage option;
- (iii) approval, since the run is longer than 2 h.

If his bench is above 48 h even for pass 1, the fallback is a 5 s pass 1 (61.5 sandbox CPU-h; about 9,800 systems left for pass 2), or UTH HPC.

## 7. P04 long-run plan (written, NOT started; needs approval)

`p04_rank6.py`, built only from P03 code that has already been run:

1. **Input:** C6.txt.gz (hash-checked against `49c49eb2…`); L5 hash recorded. C6 sorted and split into 1,075 fixed chunks of 500.
2. **Pass 1:** E2 with a 10 s total budget per system (stage caps 10 s for mod p, 2 s per factor test, 10 s for Q); hard kill at 60 s; 7 workers; RAM budget 7 GB; BELOW_NORMAL priority; spawn workers; per-task checkpoint in JSONL.
   - A chunk is finalised atomically (tmp + rename) into `res6/chunk_XXXX.jsonl.gz` and `certs6/chunk_XXXX.jsonl.gz`, with SHA-256 in the result line.
   - A crash loses at most the systems in flight (seconds to a minute).
   - A progress line every 2 min, with rate and ETA.
3. **Pass 2:** systems undecided in pass 1 (cap or hard limit, in either the mod-p or the Q stage), with a 120 s budget. Estimate: ≤ 10 h on 5 effective workers.
4. **Pass 3 (independent):** a separate process re-reads every certificate file and checks it with `p03_cert_check.py` only (no flint). Estimate: 14.6 sandbox CPU-h, about 4–6 h on his PC. The kill set must be identical.
5. **Second opinion on survivors:** E1 (flint over Q) on all kept systems (about 20k, 60 s cap), to turn "kept" into "proved survivor" where possible. Minutes to an hour.
6. **Outputs:** L6.txt.gz + .sha256 (C6 minus verified kills); L6_proved.txt; L6_undecided.txt; counts against 20,229; all 341 six-point controls must be in L6.
7. **Bakeas, before starting:**
   - set Sleep to "Never" while plugged in;
   - check the free disk space for the chosen storage option;
   - keep the PC on for 1–2 days. Stopping and resuming is safe.

## 8. Doubts, gaps, possible errors

- **Nothing has run on Windows yet.** These Windows-specific parts are untested:
  - the ctypes memory calls (I fixed their handle types today);
  - spawn with a "ő" path;
  - BELOW_NORMAL priority.

  The Linux sandbox run used a path with "ő" and a space.
- **Shared library.** E1 and E2 both use python-flint polynomial arithmetic, so they are not independent "engines" in the strong sense. Kills do not rely on either, only on the pure-Python checker. Survivors are *kept*, which needs no proof.
- **"Kept, complete basis mod p"** is not a proof of survival. An unlucky prime could keep a killable system, which would only make L6 larger. Step 5 of P04 addresses this.
- **Speed factor.** The 1.9× figure comes from one P02 comparison of pure-Python code. Flint-heavy code may scale differently. His bench replaces this estimate.
- **Sample size for |L6|.** The estimate of |L6| from 1,200 samples has ±3,000 uncertainty. The tail (2 of 1,200 systems at 60 s) dominates the mean, so the CI on time is wide.
- **Level-7 samples are biased:** they are extensions of likely-L6 bases, and there are only 8. The sampler is time-limited, so a slower PC gets fewer samples.
- **Reference logs.** The logs in the package come from the delivered files. The n = 5 and benchmark logs are resumed runs: the engine results come from the complete runs earlier on 28 Nov, with the same engine code. After those runs, only the Windows-only memory helper changed (DLL lookups cached). If memory measurement fails on Windows, the logs show −1 MB and the memory caps switch off; the results stay valid.
- **Defects found and fixed today, in code from 26 Nov:**
  - the time of killed workers was counted as 0 s in the benchmark;
  - the memory limits could exceed 8 GB with 7 workers;
  - a latent crash in certificate writing when an input equation is a nonzero constant (tested now);
  - one memory number mixed both engines;
  - Windows handle truncation risk.

## 9. Credits and disclosure

- Method and all reference counts: Szöllősi–Östergård (EJC 2020): Prop. 12 p. 13, Lemma 7 p. 8, Table 9 p. 16.
- Orderly generation: Read; Kaski–Östergård.
- Burnside / power-group counting: de Bruijn, Harary–Palmer.
- Gröbner bases: Buchberger. Sugar strategy: Giovini et al. Criteria: Gebauer–Möller, as in Becker–Weispfenning 1993, p. 230.
- Rabinowitsch's trick.
- 12-point 5-distance set: Shinohara 2008.
- Regular polygons with and without centre, and the hexagram plus centre, as in SzÖ Theorem 16 and Wei 2012.

All code was written by Claude (Anthropic). It is AI-generated and has not been reviewed by a human. No third-party code was read or copied for P03.
