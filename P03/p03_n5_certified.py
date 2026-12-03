# -*- coding: utf-8 -*-
"""
p03_n5_certified.py   (Erdos #132, worker prompt P03, task T1)

AI-generated (Claude, Anthropic), 26 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
1. Lists all 4- and 5-point colour patterns (CGMs) with at most 6 colours,
   up to relabelling points and colours (orderly generation).
2. Level 4: tests each of the 25 four-point patterns with the complex rank
   test of Szollosi-Ostergard (SzO) Prop. 12.  Expected: 24 survive.
3. Level 5: keeps the 5-point patterns whose 4-point sub-patterns all
   survived (expected 1193 = SzO Table 9) and runs the rank test on them.
   A pattern is KILLED ONLY IF we have a Nullstellensatz certificate
   (polynomials c_k with sum c_k f_k = D != 0) that the separate checker
   p03_cert_check.py accepts.  Everything else is kept.
   Expected: 271 kills, |L5| = 922 = SzO Table 9.
4. Saves L5.txt (+ .sha256) and all certificates certs_n5.jsonl.gz (+ .sha256),
   then re-checks every certificate from the saved file in a second pass.
5. Positive controls: all 5-point sub-patterns of exact planar point sets
   with <= 6 distances (regular polygons, polygons + centre, hexagram + centre,
   a 12-point 5-distance lattice set, random lattice sets) must survive.

Windows: run from the Anaconda Prompt, inside the conda env c7:
    cd /d "C:\\Users\\bakea\\Desktop\\big money problems\\Erdős 132\\P03"
    conda activate c7
    python p03_n5_certified.py
Options: --workers N (default: CPU threads - 1), --time-cap SECONDS (default 5.0),
         --ram-gb G (total RAM for all workers, default 7), --fresh (ignore an
         old checkpoint file).
The run is resumable: results are appended to p03_n5_results.jsonl; if the
run is interrupted, start it again with the same command.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, argparse, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_core as C
import p03_cert_check as K


def pct(xs, q):
    """q-quantile of a list (nearest-rank, exact on the data, no interpolation)."""
    if not xs:
        return float("nan")
    ys = sorted(xs)
    i = min(len(ys) - 1, max(0, int(round(q * (len(ys) - 1)))))
    return ys[i]


def run_rank_stage(patterns, nworkers, time_cap, hard_timeout, ckpt_path, label):
    """Certified rank stage on a list of pattern strings.  Returns dict
    pattern -> result (status, cert_ok, ...).  Resumable via ckpt_path."""
    ck = C.Checkpoint(ckpt_path)
    todo = [p for p in patterns if p not in ck.done]
    print("  %s: %d systems, %d already in checkpoint, %d to run, %d workers, time cap %.2f s"
          % (label, len(patterns), len(patterns) - len(todo), len(todo), nworkers, time_cap))
    sys.stdout.flush()
    t0 = time.time()
    stats = {"done": 0}
    def on_result(tid, res):
        ck.add(tid, res)
        stats["done"] += 1
    def progress():
        el = time.time() - t0
        print("    progress %s: %d / %d done, %.0f s elapsed" % (label, stats["done"], len(todo), el))
        sys.stdout.flush()
    if todo:
        pool = C.Pool(min(nworkers, len(todo)), HERE)
        tasks = [(p, "buch_cert", {"pstr": p, "time_cap": time_cap}, hard_timeout) for p in todo]
        pool.run(tasks, on_result, progress_every=60.0, progress_fn=progress)
        pool.close()
        print("  %s: finished in %.1f s (worker restarts after hard timeouts: %d)"
              % (label, time.time() - t0, pool.restarts))
    ck.close()
    return {p: ck.done[p] for p in patterns}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=C.default_workers())
    ap.add_argument("--time-cap", type=float, default=5.0)
    ap.add_argument("--hard-timeout", type=float, default=60.0)
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--fresh", action="store_true")
    args = ap.parse_args()

    C.start_log(__file__)
    C.print_versions("p03_n5_certified.py  (Erdos #132, worker prompt P03, task T1)")
    C.set_low_priority()
    mem = C.set_memory_budget(args.ram_gb * 1024, args.workers)
    print("workers = %d, time cap per system = %.2f s, hard timeout = %.0f s, RAM budget %.1f GB"
          " (per worker %.0f MB)" % (args.workers, args.time_cap, args.hard_timeout, args.ram_gb,
                                    mem["per_worker_mb"]))
    T0 = time.time()
    ck = C.Checks()
    ckpt4 = os.path.join(HERE, "p03_n4_results.jsonl")
    ckpt5 = os.path.join(HERE, "p03_n5_results.jsonl")
    if args.fresh:
        for p in (ckpt4, ckpt5):
            if os.path.exists(p):
                os.remove(p)

    print("\n" + "=" * 72)
    print("PART A  orderly generation of patterns with <= 6 colours, n = 2..5")
    print("=" * 72)
    t = time.time()
    lv = C.orderly_levels(5, 6)
    counts = [len(lv[n]) for n in range(2, 6)]
    print("  counts n = 2..5:", counts, "  (%.1f s)" % (time.time() - t))
    ck.check(counts == [1, 3, 25, 1205], "orderly counts = SzO Table 3 row s=6: [1, 3, 25, 1205]")

    print("\n" + "=" * 72)
    print("PART B  level 4: certified rank test on the 25 four-point patterns")
    print("=" * 72)
    P4 = [C.to_str(v) for v in lv[4]]
    R4 = run_rank_stage(P4, args.workers, args.time_cap, args.hard_timeout, ckpt4, "n=4")
    kill4 = [p for p in P4 if R4[p].get("status") == "kill" and R4[p].get("cert_ok")]
    bad4 = [p for p in P4 if R4[p].get("status") == "kill" and not R4[p].get("cert_ok")]
    L4 = [p for p in P4 if p not in set(kill4)]
    print("  certified kills at n = 4:", kill4)
    ck.check(len(bad4) == 0, "no engine kill at n=4 was rejected by the checker")
    ck.check(len(L4) == 24, "|L4| = 24 = SzO Table 9 (#CGM up to (5), n = 4)")
    ck.check(kill4 == ["000000"], "the only kill at n=4 is the monochromatic K4 (4 equidistant points)")

    print("\n" + "=" * 72)
    print("PART C  level 5: hereditary test, then certified rank test")
    print("=" * 72)
    L4set = set(C.from_str(p) for p in L4)
    table4 = C.build_canon_table([C.from_str(p) for p in P4], 4)
    C5 = []
    for v in lv[5]:
        ok = True
        for j in range(5):
            sub = C.sub_pattern(v, [i for i in range(5) if i != j])
            if table4[sub][0] not in L4set:
                ok = False
                break
        if ok:
            C5.append(C.to_str(v))
    print("  5-point patterns whose 4-point sub-patterns are all in L4:", len(C5))
    ck.check(len(C5) == 1193, "|C5| = 1193 = SzO Table 9 (#CGM, n = 5)")
    mono = sum(1 for v in lv[5] if C.has_mono_k4(v, 5))
    ck.check(len(C5) == 1205 - mono and mono == 12,
             "second count: 1205 - (patterns with a monochromatic K4 = %d) = 1193" % mono)

    R5 = run_rank_stage(C5, args.workers, args.time_cap, args.hard_timeout, ckpt5, "n=5")
    kills, rejected, undecided, complete, errors = [], [], [], [], []
    for p in C5:
        r = R5[p]
        st = r.get("status")
        if st == "kill":
            (kills if r.get("cert_ok") else rejected).append(p)
        elif st == "gb_complete":
            complete.append(p)
        elif st in ("cap_time", "cap_steps", "hard_timeout"):
            undecided.append(p)
        else:
            errors.append(p)
    L5 = sorted(p for p in C5 if p not in set(kills))
    print("  certified kills: %d   kept: %d   (of the kept: %d with a complete Groebner"
          " basis without constants = decided survivors, %d undecided at the cap, %d errors)"
          % (len(kills), len(L5), len(complete), len(undecided), len(errors)))
    ck.check(len(rejected) == 0, "no engine kill was rejected by the independent checker")
    ck.check(len(errors) == 0, "no worker errors")
    ck.check(len(kills) == 271, "number of certified kills = 271")
    ck.check(len(L5) == 922, "|L5| = 922 = SzO Table 9 (#CGM up to (5), n = 5)")

    # save outputs
    l5path = os.path.join(HERE, "L5.txt")
    h5 = C.write_list_with_hash(l5path, L5, header_lines=(
        "L5: 5-point CGMs (<= 6 colours) kept after the certified rank test (P03 T1)",
        "format: one canonical pattern per line, edge order (0,1),(0,2),(1,2),(0,3),...",
        "count: %d" % len(L5)))
    print("  saved L5.txt  SHA-256 =", h5)
    cert_lines = [R5[p]["cert"] for p in sorted(kills)] + [R4[p]["cert"] for p in sorted(kill4)]
    cpath = os.path.join(HERE, "certs_n5.jsonl.gz")
    hc = C.write_list_with_hash(cpath, cert_lines)
    print("  saved certs_n5.jsonl.gz (%d certificates incl. the n=4 one)  SHA-256 = %s" % (len(cert_lines), hc))

    # second, separate pass: re-read the certificate file from disk and check every certificate again
    t = time.time()
    good, badc = [], []
    with gzip.open(cpath, "rt", encoding="ascii") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            ok, msg = K.verify_certificate_text(line)
            (good if ok else badc).append(json.loads(line)["pattern"])
    print("  re-check of the saved file with p03_cert_check: %d ok, %d failed (%.1f s)"
          % (len(good), len(badc), time.time() - t))
    ck.check(len(badc) == 0 and sorted(good) == sorted(kills + kill4),
             "every saved certificate re-verifies, and they are exactly the killed patterns")
    ck.check(sorted(set(C5) - set(good)) == L5, "L5 = C5 minus the patterns with a verified certificate")

    # statistics
    kt = [R5[p]["t"] for p in kills]
    ks = [R5[p]["steps"] for p in kills]
    ct = [R5[p]["t_cert"] for p in kills]
    cterms = [R5[p]["cert_terms"] for p in kills]
    cbits = [R5[p]["cert_bits"] for p in kills]
    cbytes = [R5[p]["cert_bytes"] for p in kills]
    chk = [R5[p]["t_check"] for p in kills]
    print("\n  Kill statistics at n = 5 (%d kills):" % len(kills))
    print("    engine time to kill     : median %.4f s, 90%% %.4f s, max %.4f s" % (pct(kt, .5), pct(kt, .9), max(kt)))
    print("    Buchberger steps to kill: median %d, 90%% %d, max %d" % (pct(ks, .5), pct(ks, .9), max(ks)))
    print("    certificate extraction  : median %.4f s, max %.4f s" % (pct(ct, .5), max(ct)))
    print("    certificate size, terms : median %d, 90%% %d, max %d" % (pct(cterms, .5), pct(cterms, .9), max(cterms)))
    print("    largest coefficient     : median %d bits, max %d bits" % (pct(cbits, .5), max(cbits)))
    print("    certificate text        : median %d bytes, max %d bytes, total %.2f MB"
          % (pct(cbytes, .5), max(cbytes), sum(cbytes) / 1e6))
    print("    independent check time  : median %.4f s, max %.4f s, total %.1f s" % (pct(chk, .5), max(chk), sum(chk)))
    kt_ratio = args.time_cap / max(kt)
    print("    time cap / slowest kill = %.0f  (info: a large ratio means the kill set does not depend"
          " on machine speed; if a kill were missed, the 922 check above would fail)" % kt_ratio)
    st = [R5[p]["t"] for p in complete]
    if st:
        print("    decided survivors (complete basis): %d, time median %.3f s, max %.3f s" % (len(st), pct(st, .5), max(st)))
    pk = [R5[p].get("peak_mb", -1) for p in C5] + [R4[p].get("peak_mb", -1) for p in P4]
    print("    peak RAM of a worker process: %.0f MB" % max(pk))

    print("\n" + "=" * 72)
    print("PART D  positive controls (exact planar point sets with <= 6 distances)")
    print("=" * 72)
    sets = C.control_sets()
    table5 = C.build_canon_table(lv[5], 5)
    L5set = set(C.from_str(p) for p in L5)
    C5set = set(C.from_str(p) for p in C5)
    for name, pts, key, nd in sets:
        print("    %-45s %2d points, %d distances" % (name, len(pts), nd))
    cp = C.control_patterns(sets, 5, lambda v: table5[v][0])
    killed_ctrl = [c for c in cp if c not in L5set]
    not_in_c5 = [c for c in cp if c not in C5set]
    print("  distinct 5-point control patterns:", len(cp))
    ck.check(len(not_in_c5) == 0, "all control patterns are in C5 (no monochromatic K4, as it must be)")
    ck.check(len(killed_ctrl) == 0, "no control pattern was killed (all %d are in L5)" % len(cp))
    cp4 = C.control_patterns(sets, 4, lambda v: table4[v][0])
    ck.check(all(C.to_str(c) in set(L4) for c in cp4),
             "all %d distinct 4-point control patterns are in L4" % len(cp4))
    ncol = {}
    for c in cp:
        ncol[max(c) + 1] = ncol.get(max(c) + 1, 0) + 1
    print("  control patterns by number of colours:", dict(sorted(ncol.items())))

    print("\n" + "=" * 72)
    print("PART E  self-test of the independent checker (tampered certificates must FAIL)")
    print("=" * 72)
    with gzip.open(cpath, "rt", encoding="ascii") as f:
        first = json.loads(f.readline())
    surv = [p for p in L5 if R5[p].get("status") == "gb_complete"]
    results = checker_selftest(first, surv)
    for name, okc, msg in results:
        print("    %-44s -> %s (%s)" % (name, "accepted" if okc else "rejected", msg[:60]))
    ck.check(results[0][1] and not any(r[1] for r in results[1:]),
             "the checker accepts the genuine certificate and rejects all %d tampered versions" % (len(results) - 1))

    print("\nTotal runtime: %.1f s" % (time.time() - T0))
    print(ck.result_line())


def checker_selftest(obj, survivors):
    """Genuine certificate first, then tampered copies.  'survivors' are
    patterns with a complete Groebner basis without constants (1 is NOT in
    their ideal), so no certificate can be valid for them."""
    import copy
    out = [("genuine certificate (" + obj["pattern"] + ")",) + tuple(K.verify_certificate_obj(obj))]
    o = copy.deepcopy(obj); o["D"] = str(int(o["D"]) + 1)
    out.append(("D changed by +1",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj); o["D"] = "0"
    out.append(("D = 0",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj); t = o["cof"][0][1][0]; t[1] = str(2 * int(t[1]))
    out.append(("one cofactor coefficient doubled",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj); o["cof"] = o["cof"][1:]
    out.append(("first generator and its cofactor removed",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj); o["cof"].append([["RABQ", [["x", 1]]], [[[0] * len(o["cof"][0][1][0][0]), "1"]]])
    o["cof"].append([["RAB"], [[[0] * len(o["cof"][0][1][0][0]), "1"]]])
    out.append(("two Rabinowitsch polynomials",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj)
    rab = [e for e in o["cof"] if e[0][0] in ("RAB", "RABQ")]
    if rab:
        rab[0][0] = ["RABQ", [["xx", 2, 1]]]          # replace the genuine one
    else:
        o["cof"].append([["RABQ", [["xx", 2, 1]]], [[[0] * len(o["cof"][0][1][0][0]), "1"]]])
    out.append(("Rabinowitsch factor 'x2 - x1' (not allowed form)",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj)
    if rab:
        o["cof"] = [e for e in o["cof"] if e[0][0] not in ("RAB", "RABQ")] + \
                   [[["RABQ", [["x", 1]]], [e for e in obj["cof"] if e[0][0] in ("RAB", "RABQ")][0][1]]]
        out.append(("Rabinowitsch product replaced by x1 alone",) + tuple(K.verify_certificate_obj(o)))
    o = copy.deepcopy(obj); o["cof"][0][0] = ["M", [0, 1, 2], [0, 1, 4]]
    out.append(("minor with an index outside the matrix",) + tuple(K.verify_certificate_obj(o)))
    nv = len(obj["cof"][0][1][0][0]) if obj["cof"] and obj["cof"][0][1] else None
    for p in survivors:
        if max(p) == max(obj["pattern"]):
            o = copy.deepcopy(obj); o["pattern"] = p
            out.append(("same certificate for a proved survivor " + p,) + tuple(K.verify_certificate_obj(o)))
            break
    return out


if __name__ == "__main__":
    main()
