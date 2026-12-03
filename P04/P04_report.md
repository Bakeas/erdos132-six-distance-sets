# P04 — Level-6 certified rank stage: production run built, pilot tested, STOPPED before the full run

Worker report, 28 Nov 2026. AI-generated (Claude, Anthropic). Unrefereed; the code has not been reviewed by a human.
Built over two worker sessions on 28 Nov. In the second session the code of the first was re-audited, 5 defects were fixed (§9), and every test was re-run from scratch with the final code.
All numbers marked "sandbox" come from my Linux sandbox (2 threads, Python 3.13, python-flint 0.9.0, zlib-ng 1.3.1), run from a folder whose path contains a space and "ő", on Bakeas's Windows P03 files. **The full run has NOT been started.** It needs the orchestrator's GO.

Abbreviations: **SzÖ** = Szöllősi–Östergård, *Constructions of maximum few-distance sets in Euclidean spaces*, EJC 27(1) (2020) #P1.23. Prop. 12 and eq. (5): p. 13. Lemma 7: p. 8. Table 9: p. 16 (#CGM n = 6: 537,230; "#CGM up to (5)": 20,229).

## 1. Verdict

| Task | Result | Label |
|---|---|---|
| T0 | The orchestrator's diagnosis is confirmed directly. I staged Bakeas's Windows `C6.txt.gz` (file hash cb69dd7b…) from his PC. Its content hash is 8f8e8379…0aba, the same as on Linux. Re-compressing that text here, exactly as P03 did (gzip, mtime 0, level 9), gives file hash **49c49eb2…b0f1, the Linux file hash**. Both files have the identical 10-byte gzip header `1f8b08000000000002ff`. The bytes first differ at offset 66, inside the deflate stream. Decompressing both gives the same 8,595,866 bytes. From P04 on, every cross-machine hash is a content hash; .gz file hashes are printed only as "local". | [CODE-VERIFIED] (sandbox, on the Windows file) |
| T1 | `p04_rank6.py` runs passes 0–4 with one command and resumes with the same command. The reference pilot (§5) was killed hard (SIGKILL of the whole process group) during pass 1 and interrupted with Ctrl+C during pass 3; the same command finished it with RESULT: PASS. A resumed journal now re-verifies every certificate on disk against its recorded SHA-256 (power-cut safety, unit-tested). The full-run code path was also tested at small scale (1 pattern from each of the 1,075 chunks, policy S1): PASS. | [CODE-VERIFIED] (sandbox) |
| T2 | `p04_verify6.py` uses only `p03_cert_check.py` and the standard library. At the end it asserts that no engine module was loaded. It re-checks every stored certificate in separate processes, regenerates recipe-only kills through `p04_regen6.py` in separate processes, and recomputes the kill list and L6. In every test run its content hashes were identical to T1's. | [CODE-VERIFIED] (sandbox) |
| T3 | Pass 4 (two more primes; E1 over Q on a seeded sample, or on all kept patterns if that is projected to take ≤ 8 h) with the labels KILL_CERT / SURV_PROVED_Q / SURV_3PRIMES / UNDECIDED. A kept pattern for which E1 finds a constant (no certificate) is UNDECIDED and is counted separately. | [CODE-VERIFIED] (sandbox, pilot) |
| T4 | Reference pilot (§5) plus the checker self-tests. 9 tampered chain certificates and 2 tampered recipes are all rejected; the genuine ones are accepted. | [CODE-VERIFIED] (sandbox) |
| T5 | Level-7 generation design (§8). | [CONJECTURE] (cost estimate; needs measuring) |

**Projected full run on Bakeas's PC (7 workers).** The bench is the P03 Windows benchmark. The pilot on his PC will print the exact figures.
- Pass 1: about 10 h (bench 10.3 h, CI 8.9–11.6).
- Pass 2: 0.42 % (bench) to 1.0 % (sandbox pilot) of the systems need it, about 2,300–5,400 systems, mean about 50–60 s each, so about 3–10 h.
  - The 40 h rule is applied with every pass-2 system at its full budget. At the bench rate the budget stays at 120 s. At the pilot rate it would be lowered to about 100 s (a synthetic test of the rule's arithmetic gave 103 s).
- Pass 3: about 2–3 h with S1 (bench: 14.6 CPU-h of checking).
- Pass 4: about 1–2 h.
- Total: about 17–25 h.
- Disk: about 47 GB (CI 40–56 GB), so with 150 GB free the policy is **S1**.

[CONJECTURE: projection]

## 2. Files

| File | What it does |
|---|---|
| `p04_rank6.py` | The production run: passes 0–4, `--pilot`, `--status`, `--go`, resume. |
| `p04_verify6.py` | The independent pass 3 (also runs standalone). |
| `p04_regen6.py` | Re-creates certificates from recipes; called by `p04_verify6.py` as a separate program. |
| `p04_engine.py` | Engine-side helpers: content hashes, environment record, keep-awake, the P03 pool with streaming task feed, the P04 tasks. |
| `p04_hashes.py` | T0 tool (standard library only). |
| `p03_core.py`, `p03_cert_check.py` | Byte-identical copies of the P03 files: content SHA-256 cba8a4e7… and 7eec8324…. Every run checks them against the copies in `..\P03`. |
| `README_P04.txt` | Plain-words instructions: (a) pilot now, (b) full run only after GO. |
| `reference_logs\` | Sandbox reference logs of this report (T0, pilot, pass 3, full-run code path, journal unit test). |
| `sandbox_tests\` | The two small test helpers I used in the sandbox (journal damage test; SIGINT wrapper). Bakeas does not need them. |

## 3. Design of the production run (T1)

**Input.** The script reads `..\P03\C6.txt.gz` and checks its content hash against 8f8e8379…0aba; it stops on a mismatch. C6 is split into **1,075 fixed chunks**: chunk *j* is every 1,075th pattern of the sorted list, starting at *j* (805 chunks of 500, 270 of 499). Strided chunks make every chunk, and so the pilot's two chunks (0 and 537), a representative sample. Contiguous slices of the sorted list would group patterns by parent.

**Passes.**
- **Pass 0.** The 341 controls run through the pass-1 pipeline. A kill stops everything at once (fatal). A mod-p "kill" on a control is a red flag.
- **Pass 1.** E2 (the P03 pipeline, unchanged), with a 10 s budget for stages (a)–(c) and a 60 s hard limit per worker. The certificate is checked in the worker.
- **Pass 2.** Every system whose pass-1 outcome was not `kill` or `kept_gb_complete` (caps, hard timeout or memory limit, errors, rejected certificates), with a 120 s budget and a hard limit at 300 s.
  - **40 h rule.** When pass 2 starts, the script adds the measured pass-1 time, the worst case for pass 2 (every system using its full budget + 15 s) and the projections for passes 3 and 4. If the sum is above 40 h, it lowers the budget so that the sum fits, and says so in the log.
  - Pass 3 is projected from the checker times measured in pass 1 (× 1.25). Pass 4a uses each system's own pass-1 mod-p time × 2 primes, capped at 15 s, or the full cap if pass 1's mod-p stage was itself capped. Pass 4b counts the 1,000-system E1 sample at its full 30 s cap.
- **Pass 3.** `p04_verify6.py` runs in a separate process (§4).
- **Pass 4.**
  - (a) Complete Gröbner bases of the full system (all minors + full Rabinowitsch polynomial) modulo 2^62 − 57 and 2^63 − 25, both checked prime. Cap 15 s per prime.
  - (b) E1 (flint `buchberger_naive`) with a 30 s hard cap on a seeded sample (seed 20261129) of min(1000, |L6|) kept systems. It is extended to all kept systems only if the sample projects to ≤ 8 h and the 40 h total still holds. The decision is saved, so a resume cannot flip it.

**Labels** (in `status6.tsv`, `L6_labels.tsv`, `summary6.json`):
- **KILL_CERT**: the certificate was verified in pass 3.
- **SURV_PROVED_Q**: E1 returned a complete basis without a constant. This relies on python-flint's routine; no certificate (see §9).
- **SURV_3PRIMES**: complete basis without a constant modulo all three primes, and E1 did not find a constant. Heuristic, not a proof.
- **UNDECIDED**: everything else. This includes the patterns for which E1 found a constant (1 ∈ ideal over Q according to flint) but no certificate exists. They are never killed (P04 rule) and are counted on their own line of the final report ("UNDECIDED where E1 over Q found a constant") and in `summary6.json`. They are the obvious targets for a better certifier in P05.

Red flags (the final RESULT is FAIL if any occur, although the outputs stay complete and safe):
- E1 finds a constant, but a prime gives a complete basis without one;
- the primes disagree;
- a certificate is rejected by the checker;
- a control gets a mod-p "kill".

**Crash safety.**
- Per chunk, an append-only journal records every finished system (flushed at once). Its certificate is written first, as one gzip member, into a second journal file.
- When a journal is reopened, a half-written last line or member is cut off. So a crash loses at most the systems in flight.
- **New in the second session:** on reopening, every certificate member is decompressed and its SHA-256 compared with the value recorded in its result line. A member that is missing, cut short or damaged (for example zeros after a power cut) makes its system run again. Before this fix such a member would have been copied into `certs6\` and caught only by pass 3, after about 12 hours. Unit test `sandbox_tests/t_journal.py`: zeros in a middle member, a cut-off last member, a garbage line and a half-written line → exactly the 4 intact systems are kept, the others are redone, and the final file holds exactly one correct certificate per pattern [CODE-VERIFIED].
- The small checkpoint files of passes 0 and 4 (`p03_core.Checkpoint`) are opened through `p04_engine.open_checkpoint`, which first cuts off a half-written last line (otherwise the next line would be glued to it).
- A finished chunk is moved into place atomically (tmp + fsync + rename; on Windows renames are retried, because a virus scanner can hold a new file for a moment). The results file goes last, because it marks the chunk as finished.
- Journals are opened only when the feed reaches a chunk. Opening all 1,075 at once would exceed the roughly 512 files the Windows C runtime allows per process; I found and fixed this before delivery.

**Other features.**
- Runs at BELOW_NORMAL priority with spawn-started workers (the P03 pool).
- Default 7 workers, `--workers 6` for comfort.
- RAM budget 7 GB in total: hard memory limit about 1 GB per worker, and a task stops if it grows by more than 70 % of that.
- Keep-awake via `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`, released at the end; it prints a fallback message if it fails.
- A progress line every 2 minutes (rate, ETA for this pass and all passes, free disk).
- `--status` reads only files: chunk counts, journal line counts and the heartbeat file.
- A lock file prevents two runs in one folder.
- The run stops cleanly if the free disk space drops below 10 GB.
- If the code files change in the middle of a run, it refuses to continue unless `--allow-code-change` is given.
- **Deviation:** the full run needs `--go`. Plain `python p04_rank6.py` only prints help, so the 1–2-day job cannot start by accident. Resuming uses the same `--go` command.

**Storage policy.** Chosen once, at the start:
- Need = the larger of the P03-bench upper bound (S1 54.8 GB, S3 14.5 GB) and the pilot's upper bound.
- **S1** if free ≥ need_S1 + 30 GB; **S3** if free ≥ need_S3 + 20 GB; otherwise the run refuses to start.
- **The pilot always stores with S3**, so the recipe path is also exercised on Windows. It prints the policy the full run would choose; on Bakeas's disk (150 GB free) that is S1.

**Recipe (S3).** Pattern, Rabinowitsch factor list, SHA-256 of the certificate text, text and gzip sizes, chain length, the Q-stage settings (Q, strategy "normal", inputs not pre-reduced, `chain_certificate_json`), triage prime, all budgets and caps, the content hashes of `p03_core.py` and `p04_engine.py`, and the python-flint version.

**Why the recipe is deterministic** [PROVED-HERE, by reading the code]. Regeneration re-runs exactly stage (c). Its only inputs are the pattern and the factor list. The time and memory caps can only stop the run, never change its path: they raise and abort, they do not choose. The pair ordering uses deterministic tie-breaks (a heap with a counter), and dictionaries keep insertion order. This was also tested: all 97 recipe certificates of the pilot were regenerated three times, in separate processes, with identical hashes [CODE-VERIFIED, same machine]. The cross-machine case is untested (§9).

**Outputs** in `P04\` (the pilot uses `P04\pilot\`):
- `L6.txt` + `L6.txt.content.sha256`;
- `kills6.txt.gz` + `.content.sha256`;
- `recipes6.jsonl`;
- `certs6\` (certificate chunks);
- `res6\` (per-chunk result records);
- `status6.tsv`: one line per C6 pattern, with label, decided-in pass, pass-1/2 status and times, the three mod-p results, E1 result and time, certificate storage and size, chain length, number of Rabinowitsch factors, control flag;
- `L6_labels.tsv`;
- `summary6.json`;
- a final report section in the log with the comparison to Table 9 and a breakdown by number of colours.

## 4. The independent re-check (T2)

`p04_verify6.py`:
- imports only the standard library and `p03_cert_check.py`; at the end it checks that `flint`, `p03_core`, `p04_engine`, `p04_rank6`, `p04_regen6` and `sympy` are not in `sys.modules`;
- has its own hash, list and log helpers, not shared with T1;
- checks the C6 content hash against its own constant;
- recomputes the pilot's pattern list itself from the chunk rule.

**Stored certificates.** It checks every stored certificate in a spawn-started process pool. It also compares each certificate's SHA-256 with the hash T1 recorded when the kill was made.

**Recipe kills.** It writes batches of recipes and starts `p04_regen6.py` (engine code) as separate programs, at most *W* at a time. It checks each regenerated text with the checker in its own pool and requires both acceptance and the recorded SHA-256.

**Kill list and L6.** It recomputes the kill list (verified certificates) and L6 = list − kills. It requires:
- no pattern killed twice;
- every kill in the list;
- no control killed;
- **content hashes identical to T1's `kills6.txt.gz` and `L6.txt`**, which it hashes itself.

Any failure is fatal for pass 3 (and so for `p04_rank6.py`).

**Resumable.** Per-file results are saved together with the file's size and time stamp; a changed file is checked again. `--fresh` re-checks everything.

**Self-tests, run every time.** One genuine level-6 chain certificate is accepted, and 9 tampered versions are rejected:
- one coefficient changed;
- one divisor changed;
- divisor 0 in the last step;
- a second Rabinowitsch polynomial;
- the inadmissible factor x2 − x1;
- a step referring to itself;
- a minor index outside the 5×5 matrix;
- a colour that does not exist;
- **the same certificate attached to an exact planar control with the same number of colours**.

With recipes present, 2 tampered recipes (one Rabinowitsch factor removed or added; a wrong certificate hash) are also rejected. They are built from the smallest recipe (a deterministic choice), and each regeneration is capped at 120 s: a capped regeneration produces no certificate, which counts as a rejection. Before this fix the tampered recipe could have run up to the default 1-hour cap.

## 5. Sandbox reference pilot (T4)

**Setup.** Final code, sandbox folder `…/ref/Erdős 132/P04` (space and "ő" in the path), Bakeas's Windows P03 files (C6 local file hash cb69dd7b…). Command `python p04_rank6.py --pilot --workers 2 --ram-gb 4`, started three times. Logs: `reference_logs/p04_rank6_pilot_sandbox.log` and `p04_verify6_pilot_sandbox.log`.

| Session | What happened |
|---|---|
| 1 (19:06) | Pass 0: 341 controls → 337 `kept_gb_complete`, 4 `kept_cap_time`; none killed; the mod-p triage never said "kill". Pass 1 at 302 of 1,000: `--status` from a second shell said RUNNING. Then **SIGKILL of the whole process group** (main process and workers), a simulated crash. `--status` then said "NOT running". |
| 2 (19:08) | Took over the stale lock and resumed pass 1 at 302. Pass 2: 10 systems (all `kept_q_cap_time` in pass 1), 9 killed within 120 s. Lists written, pass 3 started. **Ctrl+C to the whole process group** during the recipe regeneration: both programs and all child processes stopped cleanly. |
| 3 (19:17) | Pass 3 resumed (stored-certificate results reused) and passed. Pass 4, final report, **RESULT: PASS** at 19:23. |

**Results** (pilot = chunks c0000 and c0537, 1,000 patterns; not a level-6 result):
- **956 KILL_CERT, 44 kept** (43 SURV_PROVED_Q, 0 SURV_3PRIMES, 1 UNDECIDED).
  - The UNDECIDED pattern is 001023114523115. Its Q stage was capped in both passes (121 s in pass 2), while all three primes and E1 (1.2 s) say "1 ∈ ideal". It has no certificate, so it is kept.
- By number of colours (kills / kept): 3 colours 0 / 1; 4: 3 / 0; 5: 205 / 7; 6: 748 / 37.
- Pass 3: 859 stored certificates accepted, each with the SHA-256 recorded when it was made. 97 recipe kills were regenerated in separate engine processes, accepted and hash-matched. The checker self-test (1 genuine certificate, 9 tampered) and the recipe self-test (2 tampered) passed.
- **Kill list content hash 40ebb8a0…b7, L6 content hash 67b04452…8fd, identical in `p04_rank6.py` and `p04_verify6.py`.** They are also identical to the two earlier sandbox pilots (15:39 and 18:48), which were interrupted at other points. So the result did not depend on where the run was interrupted.
- Standalone `python p04_verify6.py --dir pilot`: PASS (it reused the saved results).
- Wall time on 2 sandbox threads: pass 0 1 min, pass 1 4 min, pass 2 4 min, pass 3 6 min, pass 4 under 1 min (about 15 min). Bakeas's PC has 7 workers; I expect 10–15 min [CONJECTURE].
- Largest worker memory: 301 MB.
- Storage projected from the pilot: S1 48.2 GB (95 % CI 40.5–56.4), S3 13.8 GB. P03 bench: 47.2 / 12.9 GB.

**Other checks with the final code** [CODE-VERIFIED, sandbox]:
- Full-run code path: `--go --debug-limit 1 --debug-policy S1` (hidden test options), 1 pattern from each of the 1,075 chunks. PASS: 929 kills / 146 kept, with hashes identical to the same test in the first session.
- `--go` on the sandbox disk (32 GB free) refuses to start: "not enough free disk space even for S3 (31.9 GB free, need 14.5 + 20 GB)". No run state is written.
- A plain `python p04_rank6.py` starts nothing.
- `sandbox_tests/t_journal.py` (journal damage and recovery): PASS.

The pilot kept 4.4 % (44/1000), while SzÖ's overall share is 3.77 %. It is a strided sample of 1,000 patterns, not a level-6 result, and I do not interpret it.

## 6. T0 details: content hash vs file hash

`p04_hashes.py --t0 ..\P03\C6.txt.gz` reproduces the demonstration in §1 on any machine. On Windows the re-compressed file hash will be cb69dd7b… (his zlib); here it is 49c49eb2… (zlib-ng 1.3.1). It uses only the standard library and appends everything to `p04_hashes.log`, which starts with the environment record (Python, zlib, package list, its own content and file hash).

The rules from now on:
- A **content hash** is SHA-256 of the uncompressed ASCII text with LF line endings. CRLF is turned into LF first, so a text file converted by an editor still hashes the same.
- Code files are hashed the same way.
- Lists are written with LF only. Plain `.txt` files therefore have file hash = content hash.
- A `.gz` file hash is printed only as "(local .gz file hash …, not comparable across machines)".

Every log starts with:
- the conda package list (`conda list -p <env>`, or the installed distributions if conda is not callable);
- the content and file SHA-256 of every code file;
- `zlib.ZLIB_VERSION` and `ZLIB_RUNTIME_VERSION`.

## 7. Formulation audit (watch item)

**What we impose** (identical in `p03_core.build_system` and, rebuilt independently, in `p03_cert_check`). For a pattern on points 0..n−1 (n = 6) with colours 0..k−1:
- variables x_1..x_{k−1} (squared distances of colours 1..k−1) and u;
- colour 0 normalised to 1;
- b = n−1;
- C[i][j] = x(i,b) + x(j,b) − x(i,j) for i ≠ j, and C[i][i] = 2x(i,b), for i, j = 0..n−2 (a 5×5 matrix);
- all 3×3 minors of C (row triple R ≤ column triple S; zero and duplicate minors dropped);
- one Rabinowitsch polynomial: 1 + u·P with P = ∏ x_i(x_i − 1) ∏_{i<j}(x_i − x_j) (triage, pass 4, E1), or 1 + u·Q with Q a product of some of these linear factors (certificates; the checker accepts only x_i, x_i − 1, x_i − x_j with 1 ≤ i < j ≤ k−1, and at most one such polynomial).

A kill is a certificate that 1 lies in this ideal over Q.

**Each condition is necessary for a real planar realisation** [PROVED-HERE]. Let X = {v_0, …, v_{n−1}} ⊂ ℝ² be distinct points whose distance pattern is the given one (same colour ⇔ same distance). Write d_c for the squared distance of colour c.
1. *Rank.* By polarisation, x(i,b) + x(j,b) − x(i,j) = 2⟨v_i − v_b, v_j − v_b⟩. So C = 2·Gram(v_0 − v_b, …, v_{n−2} − v_b). Vectors in ℝ² give a Gram matrix of rank ≤ 2, so every 3×3 minor vanishes (SzÖ Thm 11 is the same identity). Collinear sets (rank 1) and a point at the centre are allowed, as they must be.
2. *Normalisation.* d_0 > 0 because the points are distinct. Scaling X by d_0^{−1/2} keeps the pattern and makes d_0 = 1. Moreover the minors are homogeneous of degree 3, so they vanish at (d_c) if and only if they vanish at (d_c/d_0) (SzÖ Remark 4.2).
3. *Factors.* x_i ≠ 0 (distinct points). x_i ≠ 1 (colour i differs from colour 0). x_i ≠ x_j (different colours are different distances). So each admissible factor is nonzero at the real point. Then u = −1/Q(x) solves 1 + uQ = 0. One Rabinowitsch polynomial only: two would share u, which is unsound, and the checker forbids it.
4. *Sub-product.* If {minors, 1 + uQ} has no solution and Q divides P, then {minors, 1 + uP} has none either. From a solution (x, u) of the latter, P(x) ≠ 0, so Q(x) ≠ 0, and (x, −1/Q(x)) solves the former. So a RABQ kill is a kill of the full system.
5. *Complex relaxation.* We only require a complex solution. No reality, positive semidefiniteness or Cayley–Menger sign conditions are imposed. This can only keep too many patterns, never kill a realisable one.
6. *Heredity* (C6 built from L5). Any 5 points of a realisable 6-point set realise the induced pattern (SzÖ Lemma 7).

**Points where we could differ from SzÖ Prop. 12 / eq. (5)** (SzÖ p. 13).

| # | Point | SzÖ | Ours | Effect on the solution set |
|---|---|---|---|---|
| 1 | Matrix | C = [G_in + G_jn − G_ij + δ_ij], CGM G with diagonal 1, so C_ii = 2G_in − 1 + 1 = 2G_in | C_ii = 2x(i,b), off-diagonal the same | none (identical matrix) |
| 2 | Which minors | "all (d+1)×(d+1) submatrices", i.e. all 3×3 minors, not only principal | all pairs (R, S), R ≤ S; minor(S, R) = minor(R, S) because C is symmetric | none |
| 3 | Base point | the last point n | the last point n−1 (0-based) | none |
| 4 | Normalisation | x_1 := 1 (the first symbol of the canonical CGM) | colour 0 := 1 (the colour of edge (0,1) = the first symbol of our canonical vector) | none (any nonzero normalisation is equivalent by homogeneity) |
| 5 | Rabinowitsch variables | ∏_{i=2}^{s} x_i(x_i − 1) ∏_{2≤j<k≤s}(x_j − x_k), written for s variables; for a CGM with fewer than s values the text does not say whether unused variables enter | only the k−1 colours that occur | none [PROVED-HERE]: unused variables occur in no minor; over ℂ they can take fresh distinct values avoiding the finitely many forbidden ones; conversely restrict |
| 6 | Factor x_i (≠ 0) | included ("each different from 0 and 1") | included | none |
| 7 | Sub-product Q in certificates | — | RABQ | none (point 4 of the necessity argument above) |
| 8 | Duplicate or zero minors dropped | — | dropped | none (same ideal) |
| 9 | Field of the Gröbner basis | an exact reduced degrevlex Gröbner basis, computed with several computer algebra systems, e.g. their ref. [1] = Abbott–Bigatti, CoCoALib (Sec. 3.2, p. 8; p. 13: the general case works the same way); field not stated (presumably Q) | certificates over Q (integers) | if SzÖ worked modulo a prime they could only kill *more* |
| 10 | Undecided systems | "when the Gröbner basis is anything else than {1} … we keep the matrix"; no time limits or aborted runs reported | kept (UNDECIDED) | if SzÖ kept aborted computations, their count would be *larger* than the true count |
| 11 | C6 itself | 537,230 (count only; their lists are not public) | 537,230, same count; L5 = 922 also the same count | [GAP] element-wise equality cannot be checked |
| 12 | Equivalence (point and colour permutations) | Sec. 3.1, lexicographically smallest vec | the same; Table 3 (1205 at n = 5, s = 6) and Table 9 reproduced | none found |
| 13 | Conditions of Thm 11 (p. 12) that Prop. 12 drops: C positive semidefinite, C_ii > 0, C_ij < (C_ii + C_jj)/2 | not in (5) | not imposed either | none (both are complex relaxations of Thm 11's rank condition) |

**Consequence** (stated only as a list of possibilities, not interpreted; the analysis is P05). By the table, every pattern we kill also has no solution of SzÖ's system (5). So if the final |L6| (all labels together) comes out below 20,229, then at least one of the following holds:
- (a) SzÖ's 20,229 includes systems with no solution (rows 9–10);
- (b) the two C6 lists differ despite equal counts (row 11);
- (c) there is a difference I have missed.

The sandbox pilots kept 4.4 % (44/1000 and 47/1000) against SzÖ's 3.77 % overall. This is a small, strided sample, not a level-6 result.

## 8. T5 — design note for level-7 generation (becomes P05; no long code yet)

**Size.**
- Parents: all of L6, i.e. every label except KILL_CERT (expected 17–20k). Using UNDECIDED and SURV_3PRIMES parents too keeps the level-7 list a superset of the true one, which is the safe direction.
- A child appends a column (c_0..c_5) of colours: first-appearance rule, at most 6 colours, so at most 6^6 = 46,656 columns per parent.
- In total up to about 9 × 10^8 raw rows. P03's pure-Python canonicalisation ran at about 80 rows/s, which is far too slow.

**Proposal: table-driven, entry-by-entry pruning, no canonicalisation in the hot loop.**
1. **Relabelling table T6 of L6.** For every L6 member c and every one of the 720 point permutations τ, rename the relabelled vector by first appearance. Encode its 15 entries in 3 bits each (an int64 key). Store the sorted unique keys and a parallel int32 array with the canonical index.
   - Size: at most 20k × 720 = 14.4M entries, about 115 MB + 58 MB.
   - Build: vectorised with numpy, in blocks. Membership of any 6-point sub-pattern in L6 then becomes one `np.searchsorted`, with no canonical form computed.
2. **Prune at 5 entries.** For a parent p, enumerate all ≤ 6^5 = 7,776 prefixes (c_0..c_4) as one numpy array. The sub-pattern on points {0,1,2,3,4,new} is complete at this stage and must be in L6 (heredity, SzÖ Lemma 7): vectorised rename + encode + `searchsorted`. Optionally also prune at 4 entries with the 5-point sub-pattern {0,1,2,3,new} ∈ L5 (922 of 1205; weak).
3. **Complete.** For the surviving prefixes append c_5 (≤ 6 choices) and test the other five 6-point sub-patterns (delete point j = 0..4) in T6.
4. **Canonicity (orderly, as at level 6).** The child v is canonical iff canon(v − j) ≥ p for every point j, with ties resolved through the relabellings that map v − j to p. T6 already returns canon(v − j). Only the tie cases (expected to be rare) need the stored τ's, in plain Python.

**Cost estimate on Bakeas's PC** [CONJECTURE].
- Table build: about 1–3 min.
- Step 2: 20k × 7,776 ≈ 1.6 × 10^8 rows × about 30 numpy element-operations, about 5–15 min single-threaded; split over 7 workers by parent, a few minutes.
- Steps 3–4: depend on the survival rate after step 2; at about 2 %, about 2 × 10^7 rows, about 1–2 min.
- In total about 10–30 min, with RAM below 1 GB per worker.
- numba only if the per-parent numpy overhead dominates (20k calls × about 1 ms = 20 s, so probably not).

**Still to measure:**
- the survival rate after step 2;
- the build time and RAM of T6;
- the number of tie cases;
- numpy in env c7 (Anaconda normally has it);
- the total versus the estimate.

**Checks to plan.**
- |C7| against SzÖ's 14,732. This is only meaningful if our L6 equals theirs; with a smaller L6, C7 will be ≤ 14,732.
- Brute force over 5,040 relabellings for a sample of children and a few full parent lists, as Check B in P03.
- An independent second generation path, deferred to P08 as in P03. Rows can no longer be fully enumerated, so the Burnside check of P03 (Check A) has no analogue here; a sampled unfiltered count is possible.
- The level-7 rank test looks cheap: 14,732 × 0.12 s / 7 ≈ 4 min (P03 bench, small biased sample).

## 9. Doubts, gaps, possible errors

**Defects found in the second-session re-audit, all fixed, all re-tested:**
1. Labels: a kept pattern where E1 found a constant could be labelled SURV_3PRIMES (with a red flag). It is now UNDECIDED and counted separately.
2. Crash safety: a certificate damaged on disk by a power cut (not just cut short) would have survived a resume and been caught only in pass 3. Members are now re-verified on reopen (§3).
3. `p03_core.Checkpoint` (passes 0 and 4) glued a new line to a half-written one after a crash. It is now repaired on open; the P03 file itself is unchanged.
4. The tampered-recipe self-test had no short time cap, so it could take up to an hour under S3. Now: the smallest recipe and 120 s per regeneration.
5. The 40 h rule assumed the 15 s pass-4a cap for every pass-2 system. This was too pessimistic: about +6 h on his PC, which would have cut the pass-2 budget to about 73 s. It now uses each system's own pass-1 mod-p time (§3).

Also new: `p04_hashes.py` now writes a log with the environment record.

- **Windows-only parts are untested.** I could not run on Windows. Untested there:
  - `SetThreadExecutionState`;
  - `conda list` through `CONDA_EXE`;
  - Ctrl+C semantics in the console, where Windows sends Ctrl+C to all processes;
  - the rename retries;
  - the Windows file-handle limit (only reasoned about; journals are now opened lazily).

  The P03 pool, the priority setting and the memory calls already ran on his PC. The pilot will test the rest before any long run.
- **Sandbox interruption test.** Background jobs in this sandbox start with SIGINT ignored, so the Ctrl+C test runs through a small wrapper (`sandbox_tests/sigdfl.py`) that restores the default handling before starting the script. This is a property of the sandbox, not of the code.
- **Power cuts** were only simulated: the SIGKILL test and the journal damage unit test. There has been no real power cut and no NTFS-specific test.
- **Sleep.** Keep-awake stops the *idle* sleep only. Closing a laptop lid, choosing Sleep or Shut down by hand, or a Windows Update restart still stops the run. Resuming is safe.
- **Timing dependence.** Which systems are killed within a budget depends on the machine. An interrupted run can therefore legitimately differ from an uninterrupted one on borderline systems. The kill list only ever contains certified kills, so this affects |L6|, not soundness.
- **SURV_PROVED_Q** rests on python-flint's `buchberger_naive` (on `fmpz_mpoly`), without a certificate. A complete basis without a constant is a proof only if that routine is correct. The conclusion "1 ∉ ideal over Q" holds whether flint returns a Gröbner basis over Q (primitive integer polynomials) or a strong one over Z: in the second case, 1 ∈ ideal over Q would put a nonzero integer in the ideal over Z, so the basis would contain a constant [PROVED-HERE]. A checkable "proper ideal" certificate (e.g. a verified Gröbner basis, or an exact solution point) would be P05+.
- **E1 vs our Q stage.** In every pilot, E1 found a constant in about 1 s for 1 of the 1,000 patterns (always 001023114523115), where our Q stage failed within 120 s. It is UNDECIDED, which is consistent, but it shows that a different strategy (sugar, input reduction, the full Rabinowitsch product) could certify more in pass 2. This is not done in P04, as the task asked.
- **Recipes across machines.** Recipe regeneration was tested only on the same machine, but always in separate processes: 97 of 97 hash-matched in each sandbox pilot, and 3 extra repetitions in the first session. Regenerating on another OS or another python-flint version should give the same text, since the arithmetic is exact and canonical, but that is untested. Recipes record the code hashes and the flint version, and `p04_regen6.py` warns on a mismatch. Under S1 (expected on his PC) there are no recipes.
- **Projections** come from the P03 bench (1,200 systems) and a 1,000-system pilot. The pass-2 share differs: 0.42 % in the bench, 1.0 % in the sandbox pilot. The pass-2 time therefore has a wide uncertainty; the 40 h rule handles the worst case.
- **The pilot is not a level-6 result.**

## 10. Credits and disclosure

- Method and all reference counts: Szöllősi–Östergård (EJC 2020): Prop. 12 (p. 13), Thm 11 (p. 12), Lemma 7 (p. 8), Remark 4.2 (p. 13), Table 9 (p. 16).
- Orderly generation: Read; Kaski–Östergård.
- Gröbner bases: Buchberger; Gebauer–Möller criteria as in Becker–Weispfenning (1993).
- The Rabinowitsch trick.
- Controls: regular polygons with and without centre, the hexagram plus centre, and the 12-point 5-distance set (Shinohara 2008), as in P03.

All code was written by Claude (Anthropic). It is AI-generated and has not been reviewed by a human. No third-party code was read or copied.
