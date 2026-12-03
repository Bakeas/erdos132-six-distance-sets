# -*- coding: utf-8 -*-
"""
p03_bench6.py   (Erdos #132, worker prompt P03, task T3)

AI-generated (Claude, Anthropic), 26-28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
Input: C6.txt.gz and controls6.txt from p03_gen6.py (the hash of C6 is checked).
It takes a FIXED random sample (seed 20261126) of 200 six-point patterns and
runs two engines on each, with at most 60 s per system:

  E1 "flint"   python-flint's built-in Buchberger over Z (C code).  It can say
               "kill" (basis contains a constant) or "complete basis without
               constants" (= certainly not killable).  It gives NO certificate.

  E2 "pipe"    our certified pipeline (all in python-flint, runs natively on Windows):
               (a) triage modulo the prime 2^61-1 with our own Buchberger
                   (fast; NOT a proof of anything),
               (b) if (a) says kill: find a short product Q of forbidden
                   linear forms that still kills mod p (also not a proof),
               (c) exact computation over Q with {all 3x3 minors, 1 + u*Q};
                   on a kill it writes a CHAIN CERTIFICATE (a straight-line
                   proof that 1 is in the ideal),
               (d) the independent checker p03_cert_check.py verifies it.
               Only (d) can make a kill.

Then E2 alone on 1,000 MORE systems (a second fixed sample, disjoint from the
first) to get a tighter estimate of the mean time, which drives the projection.

It reports time distributions, kill rates at caps of 1, 10 and 60 s,
certificate sizes and checking times, peak memory per engine, the agreement
between the engines, and a projection for all 537,230 systems.
Extras: E2 on 40 positive controls (must never be killed) and a few timed
7-point samples (rough level-7 cost).  Singular / msolve are not used (no WSL).

Windows (Anaconda Prompt, env c7, in the P03 folder):
    python p03_bench6.py
Options: --workers N (default: CPU threads - 1), --ram-gb 7 (total for all
workers), --n-sample 200, --n-extra 1000, --cap 60, --skip-level7,
--skip-controls.
Resumable: results go to p03_bench6_results.jsonl; re-run the same command.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, argparse, random, itertools, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_core as C
import p03_cert_check as K

N_C6 = 537230
N_C7 = 14732          # SzO Table 9, #CGM at n = 7
SEED = 20261126
G1_HOURS = 48.0       # orchestrator's gate: level-6 rank stage <= 48 h wall


def pct(xs, q):
    """Nearest-rank quantile (statistics only, never a decision)."""
    if not xs:
        return float("nan")
    ys = sorted(xs)
    i = min(len(ys) - 1, max(0, int(round(q * (len(ys) - 1)))))
    return ys[i]


def boot_ci(xs, stat, B=2000, seed=1):
    """Bootstrap 95% interval of stat(sample); statistics only (no decisions)."""
    rng = random.Random(seed)
    n = len(xs)
    vals = sorted(stat([xs[rng.randrange(n)] for _ in range(n)]) for _ in range(B))
    return vals[int(0.025 * B)], vals[int(0.975 * B)]


STAGES = ("t_modp", "t_small", "t_q", "t_cert", "t_check")


def e2_time(r, cap):
    """Seconds E2 spent on one system (all stages), or the hard-limit time for
    a killed worker.  Hard timeouts / memory kills / errors count as >= cap."""
    if any(k in r for k in STAGES):
        return sum(r.get(k, 0.0) for k in STAGES)
    return max(cap, r.get("t", cap))


def e1_time(r, cap):
    if r.get("status") in ("kill", "gb_complete"):
        return r.get("t", cap)
    return max(cap, r.get("t", cap))


def run_phase(label, tasks, ckp, nworkers, certf=None):
    """Run one group of tasks in its own pool (so that the peak memory of a
    worker belongs to one engine only).  Returns the wall time of the phase."""
    todo = [t for t in tasks if t[0] not in ckp.done]
    print("  %-8s %4d tasks, %4d already done" % (label, len(tasks), len(tasks) - len(todo)))
    sys.stdout.flush()
    if not todo:
        return None
    t0 = time.time()
    cnt = {"n": 0}
    def on_result(tid, res):
        cert = res.pop("cert", None)
        if cert is not None and certf is not None and res.get("status") == "kill":
            certf.write(cert + "\n"); certf.flush()
        ckp.add(tid, res)
        cnt["n"] += 1
    def progress():
        print("    progress %s: %d / %d tasks, %.0f s elapsed" % (label, cnt["n"], len(todo), time.time() - t0))
        sys.stdout.flush()
    pool = C.Pool(min(nworkers, len(todo)), HERE)
    pool.run(todo, on_result, progress_every=120.0, progress_fn=progress)
    pool.close()
    wall = time.time() - t0
    print("  %-8s finished in %.1f s wall (killed workers: %d, recycled after memory-heavy tasks: %d,"
          " largest worker memory seen: %.0f MB)" % (label, wall, pool.restarts, pool.recycled, pool.mem_max))
    ckp.add("__wall__" + label, {"wall": wall, "n": len(todo), "workers": min(nworkers, len(todo))})
    return wall


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=C.default_workers())
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--n-sample", type=int, default=200)
    ap.add_argument("--n-extra", type=int, default=1000)
    ap.add_argument("--cap", type=float, default=60.0)
    ap.add_argument("--skip-level7", action="store_true")
    ap.add_argument("--skip-controls", action="store_true")
    args = ap.parse_args()
    C.start_log(__file__)
    C.print_versions("p03_bench6.py  (Erdos #132, worker prompt P03, task T3)")
    C.set_low_priority()
    mem = C.set_memory_budget(args.ram_gb * 1024, args.workers)
    print("workers = %d, RAM budget %.1f GB in total (per worker: kill above %.0f MB, task stops if it grows"
          " by %.0f MB)" % (args.workers, args.ram_gb, mem["per_worker_mb"], mem["task_growth_cap_mb"]))
    T0 = time.time()
    ck = C.Checks()
    cap = args.cap

    print("\n" + "=" * 72)
    print("PART A  input and samples")
    print("=" * 72)
    c6path = os.path.join(HERE, "C6.txt.gz")
    ok, hx = C.check_hash(c6path)
    ck.check(ok, "C6.txt.gz matches its .sha256 (%s)" % hx)
    C6 = C.read_list(c6path)
    ck.check(len(C6) == N_C6, "|C6| = 537,230")
    rng = random.Random(SEED)
    sample = sorted(rng.sample(C6, args.n_sample))
    sh = hashlib.sha256(("\n".join(sample) + "\n").encode("ascii")).hexdigest()
    print("  main sample: %d patterns, seed %d, SHA-256 of the sorted sample = %s" % (len(sample), SEED, sh))
    ss = set(sample)
    rest = [p for p in C6 if p not in ss]
    extra = sorted(random.Random(SEED + 2).sample(rest, args.n_extra)) if args.n_extra > 0 else []
    if extra:
        shx = hashlib.sha256(("\n".join(extra) + "\n").encode("ascii")).hexdigest()
        print("  extra E2 sample: %d patterns, seed %d, disjoint from the main sample, SHA-256 = %s"
              % (len(extra), SEED + 2, shx))
    with open(os.path.join(HERE, "bench6_sample.txt"), "w", encoding="ascii") as f:
        f.write("".join(p + "\n" for p in sample))
    ncol = {}
    for p in sample:
        ncol[int(max(p)) + 1] = ncol.get(int(max(p)) + 1, 0) + 1
    print("  colours used in the main sample:", dict(sorted(ncol.items())))

    pipe_kw = {"cap_modp": cap, "cap_small": 2.0, "cap_q": cap, "check": True}
    groups = []
    groups.append(("E1", [(json.dumps(["E1", p]), "flint_naive", {"pstr": p}, cap) for p in sample], False))
    groups.append(("E2", [(json.dumps(["E2", p]), "pipeline6", dict(pipe_kw, pstr=p), 3 * cap + 60)
                          for p in sample], True))
    if extra:
        groups.append(("E2x", [(json.dumps(["E2x", p]), "pipeline6", dict(pipe_kw, pstr=p, want_cert=False),
                                3 * cap + 60) for p in extra], False))
    controls = []
    if not args.skip_controls:
        with open(os.path.join(HERE, "controls6.txt"), "r", encoding="ascii") as f:
            allc = [line.split()[0] for line in f if line.strip()]
        controls = sorted(random.Random(SEED + 1).sample(allc, min(40, len(allc))))
        groups.append(("CTRL", [(json.dumps(["CTRL", p]), "pipeline6",
                                 {"pstr": p, "cap_modp": 10.0, "cap_small": 2.0, "cap_q": 10.0, "check": True}, 90.0)
                                for p in controls], False))
    level7 = []
    if not args.skip_level7:
        l7path = os.path.join(HERE, "bench7_samples.json")
        if os.path.exists(l7path):          # resumed run: reuse the samples chosen before
            with open(l7path, "r", encoding="ascii") as f:
                level7 = [tuple(x) for x in json.load(f)]
            print("  level-7 samples: %d, read from bench7_samples.json" % len(level7))
        else:
            level7 = make_level7_samples(C6)
            with open(l7path, "w", encoding="ascii") as f:
                json.dump(level7, f)
        t7 = []
        for name, p in level7:
            t7.append((json.dumps(["L7", p]), "pipeline6",
                       {"pstr": p, "cap_modp": 60.0, "cap_small": 2.0, "cap_q": 60.0, "check": True,
                        "budget": 60.0}, 150.0))
        groups.append(("L7", t7, False))
        groups.append(("L7F", [(json.dumps(["L7F", p]), "flint_naive", {"pstr": p}, 60.0) for name, p in level7], False))

    print("\n" + "=" * 72)
    print("PART B  running the engines (one pool per group; hard cap %.0f s per engine and system)" % cap)
    print("=" * 72)
    ckp = C.Checkpoint(os.path.join(HERE, "p03_bench6_results.jsonl"))
    certpath = os.path.join(HERE, "certs_bench6.jsonl")
    certf = open(certpath, "a", encoding="ascii")
    for label, tasks, keepcert in groups:
        run_phase(label, tasks, ckp, args.workers, certf if keepcert else None)
    certf.close()
    ckp.close()
    R = ckp.done

    print("\n" + "=" * 72)
    print("PART C  results on the %d-system main sample" % len(sample))
    print("=" * 72)
    E1 = {p: R[json.dumps(["E1", p])] for p in sample}
    E2 = {p: R[json.dumps(["E2", p])] for p in sample}
    EX = {p: R[json.dumps(["E2x", p])] for p in extra}
    def tally(D):
        st = {}
        for r in D.values():
            st[r.get("status")] = st.get(r.get("status"), 0) + 1
        return dict(sorted(st.items()))
    print("  E1 (flint) outcomes:", tally(E1))
    print("  E2 (pipe)  outcomes:", tally(E2))
    if EX:
        print("  E2 on the extra sample (%d): %s" % (len(EX), tally(EX)))
    t1 = [e1_time(r, cap) for r in E1.values()]
    t2 = [e2_time(r, cap) for r in E2.values()]
    tx = [e2_time(r, cap) for r in EX.values()]
    tall2 = t2 + tx
    print("  time per system (CPU seconds of one worker; capped systems count as the cap):")
    for lab, xs in (("E1 flint, main sample", t1), ("E2 pipe, main sample", t2),
                    ("E2 pipe, main + extra", tall2)):
        if xs:
            print("    %-24s n=%4d  median %.3f s, 90%% %.3f s, 99%% %.3f s, max %.3f s, mean %.3f s"
                  % (lab, len(xs), pct(xs, .5), pct(xs, .9), pct(xs, .99), max(xs), sum(xs) / len(xs)))
    all2 = list(E2.values()) + list(EX.values())
    tm = [r.get("t_modp", cap) for r in all2]
    print("    E2 stage (a), mod-p triage only (n=%d): median %.3f s, 90%% %.3f s, max %.3f s"
          % (len(tm), pct(tm, .5), pct(tm, .9), max(tm)))
    modp = {}
    for r in all2:
        modp[r.get("modp_status", "none")] = modp.get(r.get("modp_status", "none"), 0) + 1
    print("    mod-p triage verdicts (n=%d): %s" % (len(all2), dict(sorted(modp.items()))))

    print("\n  kill rates (E1: basis contains a constant; E2: certificate accepted by the checker):")
    for c in (1.0, 10.0, 60.0):
        if c > cap:
            continue
        k1 = sum(1 for r in E1.values() if r.get("status") == "kill" and r.get("t", 1e9) <= c)
        k2 = sum(1 for r in E2.values() if r.get("status") == "kill" and e2_time(r, cap) <= c)
        kx = sum(1 for r in all2 if r.get("status") == "kill" and e2_time(r, cap) <= c)
        print("    cap %4.0f s :  E1 %3d/%d (%.1f%%)   E2 %3d/%d (%.1f%%)   E2 main+extra %4d/%d (%.2f%%)"
              % (c, k1, len(sample), 100.0 * k1 / len(sample), k2, len(sample), 100.0 * k2 / len(sample),
                 kx, len(all2), 100.0 * kx / len(all2)))
    print("    (SzO Table 9: 537,230 -> 20,229, i.e. 96.23% of C6 is killable)")

    kills = [r for r in all2 if r.get("status") == "kill"]
    rejected = [r for r in all2 if r.get("status") == "kept_cert_rejected"]
    ck.check(len(rejected) == 0, "no E2 certificate was rejected by the checker (rejections: %d)" % len(rejected))
    if kills:
        print("\n  E2 kills (n=%d, main + extra sample): stage times and certificate sizes" % len(kills))
        for key, lab, fmt in (("t_modp", "mod-p triage", "%.3f s"), ("t_small", "factor search (mod p)", "%.3f s"),
                              ("t_q", "exact computation over Q", "%.3f s"), ("t_cert", "certificate writing", "%.3f s"),
                              ("t_check", "independent check (worker)", "%.3f s"), ("cert_steps", "chain steps", "%d"),
                              ("cert_terms", "stored terms", "%d"), ("cert_bits", "largest integer (bits)", "%d"),
                              ("cert_bytes", "certificate text (bytes)", "%d"), ("cert_gz_bytes", "gzip size (bytes)", "%d")):
            xs = [r.get(key, 0) for r in kills]
            print(("    %-28s: median " + fmt + ", 90%% " + fmt + ", 99%% " + fmt + ", max " + fmt + ", mean " + fmt)
                  % (lab, pct(xs, .5), pct(xs, .9), pct(xs, .99), max(xs), sum(xs) / len(xs)))
        gz = [r["cert_gz_bytes"] for r in kills]
        mgz = sum(gz) / len(gz)
        lo, hi = boot_ci(gz, lambda v: sum(v) / len(v))
        nk = N_C6 - 20229
        print("    projected certificate storage for all ~%d level-6 kills (gzip -6): %.1f GB (95%% CI %.1f..%.1f GB)"
              % (nk, nk * mgz / 1e9, nk * lo / 1e9, nk * hi / 1e9))
        chk = [r["t_check"] for r in kills]
        print("    projected independent re-check of all level-6 certificates: %.1f CPU-hours (in this run's units)"
              % (nk * sum(chk) / len(chk) / 3600.0))
        nf = {}
        for r in kills:
            nf[len(r["factors"])] = nf.get(len(r["factors"]), 0) + 1
        print("    number of Rabinowitsch factors in Q (found mod p):", dict(sorted(nf.items())))
        ck.check(all(r.get("cert_ok") for r in kills), "every E2 kill has a certificate accepted by the independent checker")

    def mem_of(D):
        return max([r.get("task_mem_mb", -1) for r in D.values()] + [-1])
    print("\n  peak memory of one task (max of 1-second samples and the end value; workers of one engine only):")
    print("    E1 %.0f MB    E2 %.0f MB    E2 extra %.0f MB    (budget per worker %.0f MB)"
          % (mem_of(E1), mem_of(E2), mem_of(EX) if EX else -1, mem["per_worker_mb"]))
    print("    lifetime peak of a worker process: E1 %.0f MB, E2 %.0f MB"
          % (max(r.get("peak_mb", -1) for r in E1.values()), max(r.get("peak_mb", -1) for r in E2.values())))

    # second, separate pass: re-read the saved certificates and check them again in this process
    print("\n  re-check of the saved main-sample certificates (main process, separate from the workers):")
    good, bad, tchk = [], [], []
    seen_lines = set()
    with open(certpath, "r", encoding="ascii") as f:
        for line in f:
            line = line.strip()
            if not line or line in seen_lines:
                continue
            seen_lines.add(line)
            t = time.perf_counter()
            okc, msg = K.verify_certificate_text(line)
            tchk.append(time.perf_counter() - t)
            (good if okc else bad).append(json.loads(line)["pattern"])
    k2set = sorted(p for p in sample if E2[p].get("status") == "kill")
    print("    %d certificates verified, %d failed, total %.1f s, max %.2f s"
          % (len(good), len(bad), sum(tchk), max(tchk) if tchk else 0.0))
    ck.check(not bad and sorted(set(good)) == k2set,
             "saved certificates re-verify and are exactly the E2 kills of the main sample")
    with gzip.open(os.path.join(HERE, "certs_bench6.jsonl.gz"), "wb") as g:
        with open(certpath, "rb") as f:
            g.write(f.read())

    print("\n  Agreement between the engines (main sample):")
    agree = disagree = 0
    flags = []
    for p in sample:
        A, Bv, bm = E1[p].get("status"), E2[p].get("status"), E2[p].get("modp_status")
        if A == "kill" and Bv == "kill":
            agree += 1
        elif A == "gb_complete" and Bv == "kept_gb_complete":
            agree += 1
        elif A == "gb_complete" and (Bv == "kill" or bm == "kill"):
            disagree += 1; flags.append((p, A, Bv, bm))       # proved survivor vs (certified or mod-p) kill
        elif A == "kill" and bm == "gb_complete":
            disagree += 1; flags.append((p, A, Bv, bm))       # kill over Q vs no constant mod p (unlucky prime?)
    print("    both decided and agree: %d ; contradictions: %d" % (agree, disagree))
    for f in flags:
        print("    RED FLAG:", f)
    ck.check(disagree == 0, "no contradiction between E1 and E2 on systems both decided")
    one_only = [p for p in sample if (E1[p].get("status") == "kill") != (E2[p].get("status") == "kill")]
    print("    killed by exactly one engine within the caps: %d" % len(one_only))
    for p in one_only[:12]:
        print("      %s  E1=%s (%.1f s)  E2=%s (modp %s, Q %s)" % (p, E1[p].get("status"), E1[p].get("t", -1),
              E2[p].get("status"), E2[p].get("modp_status"), E2[p].get("q_status")))

    print("\n" + "=" * 72)
    print("PART D  projection for the full level-6 rank stage (537,230 systems)")
    print("=" * 72)
    W = args.workers
    print("  Measured on: %s, %d workers running at the same time (per-task times include that load)." % (C.platform.platform(), W))
    print("  wall = 537,230 x (mean seconds per system with the cap) / %d workers" % W)
    proj = {}
    for lab, xs in (("E1 flint (no certificates)", t1), ("E2 certified pipeline", tall2)):
        for c in (10.0, 60.0):
            if c > cap or not xs:
                continue
            ys = [min(c, x) for x in xs]
            m = sum(ys) / len(ys)
            lo, hi = boot_ci(ys, lambda v: sum(v) / len(v))
            wall_h = N_C6 * m / W / 3600.0
            proj[(lab, c)] = (wall_h, N_C6 * lo / W / 3600.0, N_C6 * hi / W / 3600.0)
            print("    %-27s cap %2.0f s: mean %.3f s/system (95%% CI %.3f..%.3f) -> %.1f h wall (CI %.1f..%.1f h)"
                  % (lab, c, m, lo, hi, wall_h, proj[(lab, c)][1], proj[(lab, c)][2]))
            if lab.startswith("E2"):
                notk = sum(1 for r in all2 if not (r.get("status") == "kill" and e2_time(r, cap) <= c))
                und = sum(1 for r in all2 if not (r.get("status") == "kill" and e2_time(r, cap) <= c)
                          and r.get("status") != "kept_gb_complete")
                print("        not killed within the cap: %.2f%% -> |L6| about %d; of these undecided (no"
                      " complete mod-p basis): %.2f%% -> about %d   (SzO |L6| = 20,229)"
                      % (100.0 * notk / len(all2), N_C6 * notk // len(all2), 100.0 * und / len(all2),
                         N_C6 * und // len(all2)))
    wx = R.get("__wall__E2x")
    if wx and wx.get("n"):
        thr = wx["wall"] / wx["n"]
        print("  throughput check (wall time of the extra-sample phase / its size): %.3f s per system ->"
              " %.1f h for 537,230 (includes the slow tail at the end of the phase)" % (thr, N_C6 * thr / 3600.0))
    print("\n  GATE G1 on this machine (%d workers), E2 certified pipeline, threshold %.0f h:" % (W, G1_HOURS))
    for c, what in ((10.0, "pass 1 of a two-pass run (budget 10 s per system)"),
                    (60.0, "single pass (budget 60 s per system)")):
        if ("E2 certified pipeline", c) in proj:
            w, lo, hi = proj[("E2 certified pipeline", c)]
            verdict = ("within the threshold" if hi <= G1_HOURS else
                       ("threshold inside the error bar" if lo <= G1_HOURS else "above the threshold"))
            print("    %-52s %5.1f h (95%% CI %.1f..%.1f h)  ->  %s" % (what, w, lo, hi, verdict))

    if controls:
        print("\n" + "=" * 72)
        print("PART E  positive controls at n = 6 (exact planar sets; must NEVER be killed)")
        print("=" * 72)
        CT = {p: R[json.dumps(["CTRL", p])] for p in controls}
        print("  %d control patterns, outcomes: %s" % (len(controls), tally(CT)))
        ck.check(all(r.get("status") != "kill" for r in CT.values()), "no positive control was killed")
        ck.check(all(r.get("modp_status") != "kill" for r in CT.values()), "mod-p triage never says 'kill' for a control")
        tt = [r.get("t_modp", 0) for r in CT.values()]
        print("  mod-p triage time on controls: median %.2f s, max %.2f s" % (pct(tt, .5), max(tt)))

    if level7:
        print("\n" + "=" * 72)
        print("PART F  timed 7-point samples (rough level-7 cost; total budget 60 s per system)")
        print("=" * 72)
        for name, p in level7:
            r = R[json.dumps(["L7", p])]
            f = R[json.dumps(["L7F", p])]
            print("    %-22s %s  E2=%-16s %6.2f s (modp %-11s %5.2f s)  E1=%-12s %6.2f s  mem %4.0f MB"
                  % (name, p, r.get("status"), e2_time(r, 60.0), r.get("modp_status"), r.get("t_modp", 0),
                     f.get("status"), e1_time(f, 60.0), r.get("task_mem_mb", -1)))
        ck.check(all(R[json.dumps(["L7", p])].get("status") != "kill" for name, p in level7 if name.startswith("control")),
                 "no 7-point control was killed")
        like = [R[json.dumps(["L7", p])] for name, p in level7 if not name.startswith("control")]
        if like:
            ts = [min(60.0, e2_time(r, 60.0)) for r in like]
            nk = sum(1 for r in like if r.get("status") == "kill")
            m7 = sum(ts) / len(ts)
            print("  C7-like sample: %d systems, %d killed with a certificate, %d kept; mean %.2f s, max %.2f s"
                  % (len(like), nk, len(like) - nk, m7, max(ts)))
            print("  rough level-7 rank cost: 14,732 x %.2f s / %d workers = %.2f h wall  (SzO: 14,732 -> 4,667;"
                  " a small, biased sample: treat as order of magnitude only)" % (m7, W, N_C7 * m7 / W / 3600.0))

    print("\n" + "=" * 72)
    print("PART G  self-test of the independent checker on a level-6 chain certificate")
    print("=" * 72)
    with open(certpath, "r", encoding="ascii") as f:
        chains = [json.loads(l) for l in f if l.strip()]
    chains.sort(key=lambda o: -len(o["steps"]))
    proved = [p for p in sample if E1[p].get("status") == "gb_complete"]
    target = None
    for o in chains:              # a certificate that uses a Rabinowitsch product
        if any(g[0] in ("RAB", "RABQ") for g in o["gens"]) and len(o["steps"]) >= 20:
            target = o
            break
    if target is None and chains:
        target = chains[0]
    if target is not None:
        res = chain_selftest(target, proved)
        for name, okc, msg in res:
            print("    %-46s -> %s (%s)" % (name, "accepted" if okc else "rejected", msg[:58]))
        ck.check(res[0][1] and not any(r[1] for r in res[1:]),
                 "the checker accepts the genuine chain certificate and rejects all %d tampered versions" % (len(res) - 1))

    print("\n  certificates of the main-sample kills: certs_bench6.jsonl.gz"
          " (re-check with: python p03_cert_check.py certs_bench6.jsonl.gz)")
    print("\nTotal runtime: %.1f s" % (time.time() - T0))
    print(ck.result_line())


def chain_selftest(obj, proved_survivors):
    """Genuine chain certificate first, then tampered copies that must fail."""
    import copy
    V = K.verify_chain_obj
    out = [("genuine (" + obj["pattern"] + ", %d steps)" % len(obj["steps"]),) + tuple(V(obj))]
    mid = len(obj["steps"]) // 2
    o = copy.deepcopy(obj); t = o["steps"][mid][2][0][1][0]; t[1] = str(2 * int(t[1]) + 1)
    out.append(("one coefficient in a middle step changed",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"][mid][1] = str(int(o["steps"][mid][1]) + 1)
    out.append(("divisor of a middle step changed",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"][-1][1] = "0"
    out.append(("divisor 0 in the last step",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["gens"].append(["RAB"])
    out.append(("a second Rabinowitsch polynomial",) + tuple(V(o)))
    o = copy.deepcopy(obj)
    for g in o["gens"]:
        if g[0] in ("RAB", "RABQ"):
            g[:] = ["RABQ", [["xx", 2, 1]]]
    if not any(g[0] == "RABQ" for g in o["gens"]):
        o["gens"].append(["RABQ", [["xx", 2, 1]]])
    out.append(("Rabinowitsch factor 'x2 - x1' (not allowed)",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"][3][2][0][0] = ["e", 3]
    out.append(("step refers to itself",) + tuple(V(o)))
    o = copy.deepcopy(obj)
    mg = [g for g in o["gens"] if g[0] == "M"]
    if mg:
        n = C.n_from_len(len(obj["pattern"]))
        mg[0][2] = [0, 1, n - 1]
        out.append(("minor with an index outside the matrix",) + tuple(V(o)))
    for p in proved_survivors:
        if max(p) == max(obj["pattern"]):
            o = copy.deepcopy(obj); o["pattern"] = p
            out.append(("same certificate for proved survivor " + p,) + tuple(V(o)))
            break
    return out


def make_level7_samples(C6, n_target=8, max_bases=16, cols_per_base=5000, t_limit=300.0):
    """7-point patterns for a rough level-7 timing (the real C7 needs L6, which
    P04 will produce).  (1) 4 sub-patterns of exact control sets (true
    survivors).  (2) 'C7-like' candidates: take a random C6 member that a quick
    mod-p triage does NOT kill (so it is almost surely in L6), add a 7th point
    in all ways (random order), and keep a 7-point pattern if all its 6-point
    sub-patterns are in C6 and none is killed by the mod-p triage.  This
    approximates a random member of C7.  Fixed seed, but time-limited
    (t_limit seconds), so a slower PC finds fewer samples; the chosen samples
    are saved in bench7_samples.json and reused if the script is run again.
    The mod-p triage is used here only to CHOOSE samples, never to decide."""
    sets = C.control_sets()
    rng = random.Random(SEED + 7)
    pool7 = {}
    for name, pts, key, nd in sets:
        if len(pts) < 7:
            continue
        subs = list(itertools.combinations(pts, 7))
        rng.shuffle(subs)
        for sub in subs[:30]:
            vec, k = C.pattern_from_points(key, list(sub))
            pool7.setdefault(vec, name)
    cands = sorted(pool7.keys())
    rng.shuffle(cands)
    out = [("control:" + pool7[v][:15], C.to_str(v)) for v in cands[:4]]
    s6 = set(C6)
    lv = C.orderly_levels(5, 6)
    table5 = C.build_canon_table(lv[5], 5)
    verdict = {}
    def alive(x):            # quick mod-p triage verdict, cached (selection only)
        if x not in verdict:
            verdict[x] = C._modp_status(x, None, 1.0)[0] != "kill"
        return verdict[x]
    t_start = time.time()
    found, tried_bases, scanned = 0, 0, 0
    seen = set()
    order = list(range(len(C6)))
    rng.shuffle(order)
    for i in order:
        if found >= n_target or tried_bases >= max_bases or time.time() - t_start > t_limit:
            break
        b = C6[i]
        if not alive(b):
            continue
        tried_bases += 1
        base = C.from_str(b)
        cols = C.new_columns(6, max(base) + 1, 6)
        rng.shuffle(cols)
        got_here = 0
        for col in cols[:cols_per_base]:
            if time.time() - t_start > t_limit or got_here >= 2:
                break
            scanned += 1
            v = base + col
            subs = []
            for j in range(6):           # C6 membership first; stop at the first failure
                x = C.to_str(C.canon6_via_table5(C.sub_pattern(v, [i2 for i2 in range(7) if i2 != j]), table5))
                if x not in s6:
                    break
                subs.append(x)
            if len(subs) == 6 and all(alive(x) for x in subs):
                key = tuple(sorted(subs + [b]))
                if key in seen:
                    continue
                seen.add(key)
                out.append(("C7-like #%d" % found, C.to_str(v)))
                found += 1
                got_here += 1
    print("  level-7 samples: %d control patterns, %d C7-like candidates (%d likely-L6 bases, %d columns"
          " scanned, %.0f s)" % (4, found, tried_bases, scanned, time.time() - t_start))
    return out


if __name__ == "__main__":
    main()
