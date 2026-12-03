# -*- coding: utf-8 -*-
"""
p03_gen6.py   (Erdos #132, worker prompt P03, task T2)

AI-generated (Claude, Anthropic), 26 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
Input: L5.txt from p03_n5_certified.py (its SHA-256 is checked first).
1. For every 5-point pattern in L5 ("parent") it lists all ways to add a 6th
   point (a new column of 5 edge colours, at most 6 colours in total).  It
   keeps a 6-point child only if
     (a) the child is in canonical form (orderly generation, SzO Sec. 3.1), and
     (b) all six of its 5-point sub-patterns are in L5 (SzO Lemma 7 + Sec. 3.3).
   Expected number of children: 537,230 = SzO Table 9, #CGM at n = 6.
   Output: C6.txt.gz (+ C6.txt.gz.sha256).
2. Check A: the SAME generator with test (b) switched off, run on all 1205
   canonical 5-point patterns, must give 968,093 = the Burnside count of all
   6-point patterns with <= 6 colours (computed independently in P02, Part B).
   This tests the canonicity test on every 6-point pattern there is.
3. Check B: brute force (all 720 relabellings) on a fixed random sample of
   C6, and the full child lists of a few fixed parents compared with a
   brute-force generator.
4. Check C: every 6-point sub-pattern of the exact control point sets
   (regular polygons, hexagram + centre, lattice sets, ...) must be in C6.
The run is resumable: each chunk of parents is saved in gen6_chunks\\.

Windows (Anaconda Prompt, env c7, in the P03 folder):
    python p03_gen6.py
Options: --workers N, --max-minutes M (default 40; if the projected time is
larger, only every 10th parent is processed and the count is extrapolated),
--skip-checkA, --ram-gb G (total RAM for all workers, default 7).
"""

import sys, os, time, json, gzip, argparse, random

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_core as C

EXPECTED_C6 = 537230          # SzO Table 9, n = 6, #CGM
EXPECTED_ALL6 = 968093        # Burnside count, s = 6, n = 6 (P02 Part B)


def run_generation(parents, l5, hereditary, chunk_dir, nworkers, max_minutes, label, chunk_size=40):
    """Process parents in chunks; the chunks of every 10th parent first.
    Returns (all children strings, info dict)."""
    os.makedirs(chunk_dir, exist_ok=True)
    chunks = [parents[i:i + chunk_size] for i in range(0, len(parents), chunk_size)]
    # sample-first order: chunk ids are fixed; we build the 'every 10th parent' sample separately
    sample_parents = parents[::10]
    sample_chunks = [sample_parents[i:i + chunk_size] for i in range(0, len(sample_parents), chunk_size)]
    jobs = [("S%04d" % i, ch) for i, ch in enumerate(sample_chunks)]
    rest = [p for i, p in enumerate(parents) if i % 10 != 0]
    rest_chunks = [rest[i:i + chunk_size] for i in range(0, len(rest), chunk_size)]
    jobs += [("R%04d" % i, ch) for i, ch in enumerate(rest_chunks)]
    info = {"sample_count": 0, "sample_t": 0.0, "complete": False}
    results = {}
    def path_of(jid):
        return os.path.join(chunk_dir, jid + ".txt.gz")
    # resume: read finished chunks
    todo = []
    for jid, ch in jobs:
        pth = path_of(jid)
        meta = pth + ".json"
        if os.path.exists(pth) and os.path.exists(meta):
            with open(meta, "r", encoding="ascii") as f:
                results[jid] = json.load(f)
        else:
            todo.append((jid, ch))
    print("  %s: %d parents, %d chunks (%d already done), workers %d"
          % (label, len(parents), len(jobs), len(jobs) - len(todo), nworkers))
    t0 = time.time()
    def on_result(jid, res):
        if res.get("status") != "ok":
            raise RuntimeError("chunk %s failed: %r" % (jid, res))
        with open(path_of(jid) + ".json", "w", encoding="ascii") as f:
            json.dump({"count": res["count"], "t": res["t"], "n_par": len(res["per_parent"])}, f)
        results[jid] = {"count": res["count"], "t": res["t"], "n_par": len(res["per_parent"])}
    def progress():
        print("    progress %s: %d / %d chunks, %.0f s" % (label, len(results), len(jobs), time.time() - t0))
        sys.stdout.flush()
    stodo = [j for j in todo if j[0].startswith("S")]
    rtodo = [j for j in todo if j[0].startswith("R")]
    if stodo or rtodo:
        pool = C.Pool(max(1, min(nworkers, len(todo))), HERE)
        if stodo:
            pool.run([(jid, "gen6_chunk", {"parents": ch, "l5_strings": l5, "hereditary": hereditary,
                                            "out_path": path_of(jid)}, 3600.0) for jid, ch in stodo],
                     on_result, progress_every=60.0, progress_fn=progress)
        el = time.time() - t0
        sc = sum(results[j]["count"] for j, _ in jobs if j.startswith("S"))
        cpu = sum(results[j]["t"] for j, _ in jobs if j.startswith("S"))
        proj_min = (cpu * 10.0 / max(1, nworkers)) / 60.0
        print("  %s: sample (every 10th parent, %d parents) has %d children; CPU %.1f s;"
              " projected total wall time %.1f min" % (label, len(sample_parents), sc, cpu, proj_min))
        if rtodo and proj_min > max_minutes:
            print("  %s: projected time exceeds %.0f min -> stopping after the sample (extrapolated count %d)"
                  % (label, max_minutes, sc * 10))
            pool.close()
            info.update(sample_count=sc, complete=False)
            return None, info
        if rtodo:
            pool.run([(jid, "gen6_chunk", {"parents": ch, "l5_strings": l5, "hereditary": hereditary,
                                            "out_path": path_of(jid)}, 3600.0) for jid, ch in rtodo],
                     on_result, progress_every=60.0, progress_fn=progress)
        pool.close()
        print("  %s: generation finished in %.1f s wall (worker restarts: %d)" % (label, time.time() - t0, pool.restarts))
    allc = []
    for jid, _ in jobs:
        with gzip.open(path_of(jid), "rt", encoding="ascii") as f:
            allc.extend(x for x in f.read().split("\n") if x)
    info["sample_count"] = sum(results[j]["count"] for j, _ in jobs if j.startswith("S"))
    info["cpu"] = sum(results[j]["t"] for j, _ in jobs)
    info["complete"] = True
    return allc, info


def brute_children(p, allowed):
    """Brute-force reference generator (720 relabellings per candidate)."""
    pv = C.from_str(p)
    k = max(pv) + 1
    out = set()
    for col in C.new_columns(5, k, 6):
        v = pv + col
        if not C.is_canonical_brute(v, 6):
            continue
        if all(C.canon_brute(C.sub_pattern(v, [i for i in range(6) if i != j]), 5) in allowed for j in range(6)):
            out.add(C.to_str(v))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=C.default_workers())
    ap.add_argument("--max-minutes", type=float, default=40.0)
    ap.add_argument("--skip-checkA", action="store_true")
    ap.add_argument("--ram-gb", type=float, default=7.0)
    args = ap.parse_args()
    C.start_log(__file__)
    C.print_versions("p03_gen6.py  (Erdos #132, worker prompt P03, task T2)")
    C.set_low_priority()
    mem = C.set_memory_budget(args.ram_gb * 1024, args.workers)
    print("workers = %d, RAM budget %.1f GB (per worker %.0f MB)" % (args.workers, args.ram_gb, mem["per_worker_mb"]))
    T0 = time.time()
    ck = C.Checks()

    print("\n" + "=" * 72)
    print("PART A  input")
    print("=" * 72)
    l5path = os.path.join(HERE, "L5.txt")
    ok, hx = C.check_hash(l5path)
    ck.check(ok, "L5.txt matches its .sha256 file (%s)" % hx)
    L5 = C.read_list(l5path)
    ck.check(len(L5) == 922, "|L5| = 922")
    lv = C.orderly_levels(5, 6)
    ck.check(len(lv[5]) == 1205, "1205 canonical 5-point patterns regenerated")

    print("\n" + "=" * 72)
    print("PART B  level-6 generation from L5 (hereditary test on)")
    print("=" * 72)
    C6, info = run_generation(L5, L5, True, os.path.join(HERE, "gen6_chunks"), args.workers,
                              args.max_minutes, "C6")
    if C6 is None:
        print("  only a sample was generated; extrapolated |C6| ~ %d" % (info["sample_count"] * 10))
        ck.check(False, "full C6 not generated (time limit)")
        print(ck.result_line())
        return
    C6.sort()
    ck.check(len(set(C6)) == len(C6), "no pattern generated twice")
    print("  |C6| = %d ; children of every 10th parent: %d (x10 = %d, a rough extrapolation)"
          % (len(C6), info["sample_count"], info["sample_count"] * 10))
    ck.check(len(C6) == EXPECTED_C6, "|C6| = 537,230 = SzO Table 9 (#CGM, n = 6)")
    c6path = os.path.join(HERE, "C6.txt.gz")
    h6 = C.write_list_with_hash(c6path, C6, header_lines=(
        "C6: 6-point CGMs (<= 6 colours) all of whose 5-point sub-patterns are in L5 (P03 T2)",
        "L5.txt SHA-256: " + hx, "count: %d" % len(C6)))
    print("  saved C6.txt.gz  SHA-256 =", h6)
    ncol = {}
    for p in C6:
        kk = int(max(p)) + 1
        ncol[kk] = ncol.get(kk, 0) + 1
    print("  |C6| by number of colours used:", dict(sorted(ncol.items())))

    print("\n" + "=" * 72)
    print("PART C  check A: same generator, hereditary test OFF, all 1205 parents")
    print("=" * 72)
    if not args.skip_checkA:
        all5 = [C.to_str(v) for v in lv[5]]
        ALL6, info2 = run_generation(all5, all5, False, os.path.join(HERE, "gen6_chunks_all"),
                                     args.workers, args.max_minutes, "ALL6")
        if ALL6 is None:
            ck.check(False, "check A not completed (time limit)")
        else:
            ck.check(len(ALL6) == EXPECTED_ALL6 and len(set(ALL6)) == len(ALL6),
                     "all 6-point patterns: %d = Burnside count 968,093 (P02 Part B)" % len(ALL6))
            s6 = set(C6)
            ck.check(s6 <= set(ALL6), "C6 is a subset of the unfiltered list")
            # hereditary test applied afterwards, by brute-force-free table lookups in a fresh pass
            table5, _ = C._gen6_setup(all5, False)
            L5v = set(C.from_str(p) for p in L5)
            refilt = [p for p in ALL6 if all(table5[C.sub_pattern(C.from_str(p), [i for i in range(6) if i != j])][0] in L5v
                                             for j in range(6))]
            ck.check(sorted(refilt) == C6, "filtering the unfiltered list afterwards gives exactly C6")
    else:
        print("  skipped (--skip-checkA)")

    print("\n" + "=" * 72)
    print("PART D  check B: brute force on a fixed random sample")
    print("=" * 72)
    rng = random.Random(20261126)
    samp = rng.sample(C6, 300)
    L5v = set(C.from_str(p) for p in L5)
    t = time.time()
    okc = all(C.is_canonical_brute(C.from_str(p), 6) for p in samp)
    okh = all(all(C.canon_brute(C.sub_pattern(C.from_str(p), [i for i in range(6) if i != j]), 5) in L5v
                  for j in range(6)) for p in samp)
    ck.check(okc, "300 sampled C6 members are canonical (brute force over 720 relabellings)")
    ck.check(okh, "300 sampled C6 members have all 5-point sub-patterns in L5 (brute force)")
    pars = rng.sample(L5, 4)
    s6 = set(C6)
    for p in pars:
        bf = brute_children(p, L5v)
        mine = set(x for x in s6 if x[:10] == p)
        ck.check(bf == mine, "parent %s: %d children, brute force agrees" % (p, len(mine)))
    print("  (brute-force checks took %.1f s)" % (time.time() - t))

    print("\n" + "=" * 72)
    print("PART E  check C: positive controls")
    print("=" * 72)
    sets = C.control_sets()
    table5, _ = C._gen6_setup([C.to_str(v) for v in lv[5]], False)
    cp6 = C.control_patterns(sets, 6, lambda v: C.canon6_via_table5(v, table5))
    miss = [C.to_str(c) for c in cp6 if C.to_str(c) not in s6]
    print("  distinct 6-point control patterns: %d" % len(cp6))
    ck.check(len(miss) == 0, "all 6-point control patterns are in C6")
    with open(os.path.join(HERE, "controls6.txt"), "w", encoding="ascii") as f:
        for c in sorted(cp6):
            f.write(C.to_str(c) + "  " + cp6[c].replace(" ", "_") + "\n")
    print("  saved controls6.txt (used by p03_bench6.py)")

    print("\nTotal runtime: %.1f s" % (time.time() - T0))
    print(ck.result_line())


if __name__ == "__main__":
    main()
