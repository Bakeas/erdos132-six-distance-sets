# -*- coding: utf-8 -*-
"""
p06_gen_check.py   (Erdos #132, worker prompt P06a, tasks T0(a) and T1)  --  runs the UNCHANGED
                   generator ..\\P05\\p05_gen.py and checks / analyses its output

AI-generated (Claude, Anthropic), 30 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
It is a thin wrapper.  It first checks that ..\\P05\\p05_gen.py (and the files it
imports) are the unchanged P05 files (content hashes), then starts it as a separate
program, then checks and summarises what it wrote.  Nothing in P03, P04 or P05 is
written to.

  --t0a      T0(a): C6 again from ..\\P03\\L5.txt, into gen6_check\\.  Expected: 537,230
             patterns and content SHA-256 8f8e8379...0aba (P03's C6).  This tests the numpy
             memory-mapped tables, the .npy renames and the spawned workers on Windows.
  --t1       T1: C7 from recert6b\\L6_v3.txt (the verified level-6 list of T0), into gen7\\,
             with the fatal control check (..\\P05\\controls7.txt, all 350 must be present).
             Then: |C7| next to SzO's 14,732, by colours, per-parent and pruning statistics,
             and the number of C7 patterns that contain 001023145143223 as a 6-point
             sub-pattern.
  --t1-ref   T1 independent check with ..\\P05\\p05_gen_ref.py (pure-Python brute force, no
             code shared with p05_gen.py), run as several separate programs at once:
             soundness of 500 seeded C7 outputs, completeness for 50 parents (the 10 with most
             children + 20 seeded parents with children + 20 seeded parents of any kind), and 2
             small parents with pruning switched off (the pure definition).

Commands (Anaconda Prompt, env c7, in the P06 folder):
    python p06_gen_check.py --t0a
    python p06_gen_check.py --t1
    python p06_gen_check.py --t1-ref
Options: --workers N (default 7), --ram-gb G (default 7).
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, collections, subprocess, random, gzip

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06_util as U
from p06_util import Fatal

P05 = os.path.abspath(os.path.join(HERE, "..", "P05"))
P03 = os.path.abspath(os.path.join(HERE, "..", "P03"))
# sandbox reference values (P06a_report.md, T1): C7 pattern lines (without the 3 header lines) and full files
C7_LINES_SANDBOX = "17b441740dddf7cd345eecb602b5a42f914f1c555fe67723c28d8f56f8c2a781"
C7_FILE_SANDBOX = {"171fd4dc16a364c727d476a9dd82e8a9190c76b61908ee11bce789b4daf39b67":
                   ("9c243f8f115d48c7b9868f1e428039f5aee75c7fe0b0f169f9d443e7b0cc496c", "L6_v3 = L6_v2 minus 001023145143223"),
                   "bc6a16db682d2d165c1a06a16c1d8cff6e34af3eaa2d1d0f1c3be8aa65580296":
                   ("0a7e286f740eba0815d153357a06a55d366fe73aa18277282b30f1f0fb820d16", "L6_v3 = L6_v2")}
REF_SEED = 20261201


def check_p05(chk):
    for name, want in U.P05_FILES.items():
        p = os.path.join(P05, name)
        h = U.content_hash(p) if os.path.exists(p) else None
        if not chk.check(h == want, "..\\P05\\%s is the unchanged P05 file (%s)" % (name, (h or "missing")[:16] + "...")):
            raise Fatal("..\\P05\\%s is missing or changed" % name)


def run_gen(args, chk):
    cmd = [sys.executable, os.path.join(P05, "p05_gen.py")] + args
    print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
    sys.stdout.flush()
    t0 = time.time()
    r = subprocess.run(cmd)
    print("  p05_gen.py finished in %s with exit code %d" % (U.fmt_h(time.time() - t0), r.returncode))
    chk.check(r.returncode == 0, "p05_gen.py ended with RESULT: PASS (exit code 0; its own log is p05_gen.log in the output folder)")
    return time.time() - t0


def t0a(a, chk):
    print("\nT0(a): C6 from ..\\P03\\L5.txt with the unchanged ..\\P05\\p05_gen.py")
    l5 = os.path.join(P03, "L5.txt")
    if not chk.check(U.content_hash(l5) == U.L5_SHA, "..\\P03\\L5.txt content hash 80d5abff...a794"):
        raise Fatal("L5.txt changed")
    out = os.path.join(HERE, "gen6_check")
    t = run_gen(["--input", l5, "--out", out, "--header-tag", "P03 T2", "--workers", str(a.workers), "--ram-gb", str(a.ram_gb)], chk)
    c6 = os.path.join(out, "C6.txt.gz")
    h = U.content_hash(c6)
    n = len(U.read_list(c6))
    print("  C6.txt.gz: %d patterns, %s" % (n, U.hash_line(c6)))
    chk.check(n == 537230, "|C6| = 537,230")
    chk.check(h == U.C6_SHA, "content SHA-256 = 8f8e8379...0aba (P03's C6)")
    for f in ("Lv.npy", "keys.npy", "idx.npy"):
        chk.check(os.path.exists(os.path.join(out, "table", f)), "table\\%s was written and renamed into place" % f)
    return {"n": n, "content_sha256": h, "wall_s": t}


def t1(a, chk):
    print("\nT1: C7 from recert6b\\L6_v3.txt with the unchanged ..\\P05\\p05_gen.py")
    l6 = os.path.join(HERE, "recert6b", "L6_v3.txt")
    vs = os.path.join(HERE, "recert6b", "verify_recert_summary.json")
    if not os.path.exists(l6) or not os.path.exists(vs):
        raise Fatal("recert6b\\L6_v3.txt (and its re-check) not found: run T0(b) first (p06_recertify.py --level 6 --go)")
    h6 = U.content_hash(l6)
    v = json.load(open(vs))
    if not chk.check(v.get("result") == "PASS" and v.get("newlist_content_sha256") == h6 and U.sidecar_hash(l6) == h6,
                     "L6_v3.txt (content SHA-256 %s) is the list recomputed by the engine-free re-check of T0(b)" % h6):
        raise Fatal("L6_v3.txt is not the verified T0(b) result")
    ctrl = os.path.join(P05, "controls7.txt")
    if not chk.check(U.content_hash(ctrl) == U.CONTROLS7_SHA, "..\\P05\\controls7.txt content hash a44127de...1934"):
        raise Fatal("controls7.txt changed")
    out = os.path.join(HERE, "gen7")
    t = run_gen(["--input", l6, "--out", out, "--controls", ctrl, "--workers", str(a.workers), "--ram-gb", str(a.ram_gb)], chk)
    c7p = os.path.join(out, "C7.txt.gz")
    C7 = U.read_list(c7p)
    hc = U.content_hash(c7p)
    hl = U.list_hash(C7)
    L6 = U.read_list(l6)
    print("\n  RESULT OF T1 (numbers only; how to read them: P06a_report.md, T1)")
    print("  |L6_v3| = %d;  |C7| = %d   (SzO Table 9, #CGM at n = 7: 14,732; difference %+d)" % (len(L6), len(C7), len(C7) - 14732))
    print("  C7.txt.gz %s" % U.hash_line(c7p))
    print("  pattern lines only (without the 3 header lines): content SHA-256 %s" % hl)
    ref = C7_FILE_SANDBOX.get(h6)
    print("  sandbox reference (P06a_report.md): pattern lines %s -> %s; whole file for this L6_v3: %s -> %s"
          % (C7_LINES_SANDBOX[:16] + "...", "SAME" if hl == C7_LINES_SANDBOX else "DIFFERENT",
             (ref[0][:16] + "...") if ref else "(no sandbox reference for this L6_v3)",
             ("SAME" if ref and ref[0] == hc else "DIFFERENT") if ref else "-"))
    bycol = collections.Counter(int(max(p)) + 1 for p in C7)
    print("  by number of colours: %s" % dict(sorted(bycol.items())))
    ctl = U.read_list(ctrl)
    s7 = set(C7)
    chk.check(all(c in s7 for c in ctl) and len(ctl) == 350, "all 350 controls7 are in C7")
    # per-parent and pruning statistics
    pp = [l.split("\t") for l in open(os.path.join(out, "perparent7.tsv"), encoding="ascii").read().split("\n")[1:] if l]
    per = {a_: int(b_) for a_, b_ in pp}
    dist = collections.Counter(per.values())
    top = sorted(per.items(), key=lambda x: (-x[1], x[0]))[:10]
    print("  parents: %d; with at least one child: %d; with none: %d; max children %d" % (len(per), sum(1 for x in per.values() if x),
                                                                                         dist.get(0, 0), max(per.values())))
    print("  distribution (children: parents): %s" % dict(sorted(dist.items())))
    print("  the 10 parents with most children: %s" % ", ".join("%s:%d" % x for x in top))
    stats = collections.Counter()
    cd = os.path.join(out, "chunks")
    for fn in sorted(os.listdir(cd)):
        if fn.endswith(".json"):
            stats.update(json.load(open(os.path.join(cd, fn))).get("stats", {}))
    print("  pruning statistics (rows kept after each entry of the new column; tie checks): %s" % dict(sorted(stats.items())))
    orb = U.orbit(U.HARD6)
    hits = [p for p in C7 if U.has_subpattern(p, orb, 6)]
    print("  C7 patterns with %s as a 6-point sub-pattern: %d %s" % (U.HARD6, len(hits), hits[:5]))
    res = {"n_L6_v3": len(L6), "L6_v3_content_sha256": h6, "n_C7": len(C7), "C7_content_sha256": hc, "C7_lines_sha256": hl,
           "by_colours": {str(k): v for k, v in bycol.items()}, "parents_with_children": sum(1 for x in per.values() if x),
           "max_children": max(per.values()), "top10": top, "pruning": dict(stats), "hard6_hits": len(hits), "wall_s": t,
           "controls7_present": all(c in s7 for c in ctl)}
    U.atomic_write_json(os.path.join(out, "t1_summary.json"), res)
    return res


def t1_ref(a, chk):
    print("\nT1 independent check with ..\\P05\\p05_gen_ref.py (brute force; several copies run at once)")
    l6 = os.path.join(HERE, "recert6b", "L6_v3.txt")
    c7p = os.path.join(HERE, "gen7", "C7.txt.gz")
    for f in (l6, c7p):
        if not os.path.exists(f):
            raise Fatal("%s not found: run --t1 first" % f)
    C7 = U.read_list(c7p)
    L6 = U.read_list(l6)
    per = {x.split("\t")[0]: int(x.split("\t")[1]) for x in open(os.path.join(HERE, "gen7", "perparent7.tsv")).read().split("\n")[1:] if x}
    rng = random.Random(REF_SEED)
    snd = sorted(rng.sample(C7, min(500, len(C7))))
    top = [p for p, _ in sorted(per.items(), key=lambda x: (-x[1], x[0]))[:10]]
    withc = sorted(p for p in L6 if per.get(p, 0) > 0 and p not in top)
    rest = sorted(p for p in L6 if p not in top)
    par = top + sorted(rng.sample(withc, min(20, len(withc))))
    par += sorted(rng.sample([p for p in rest if p not in par], 20))
    small = sorted(rng.sample([p for p in withc if per[p] <= 2 and p not in par], 2))
    rd = os.path.join(HERE, "gen7_ref")
    os.makedirs(rd, exist_ok=True)
    W = max(1, a.workers)
    jobs = []
    sz = -(-len(snd) // W)
    for i in range(0, len(snd), sz):
        f = os.path.join(rd, "sound_%02d.txt" % (i // sz))
        U.write_list(f, snd[i:i + sz])
        jobs.append(("soundness part %d (%d outputs)" % (i // sz, len(snd[i:i + sz])), ["--check-sound", f, "--input", l6], f + ".log"))
    order = sorted(par, key=lambda p: -per.get(p, 0))
    parts = [order[i::W] for i in range(W)]
    for i, lst in enumerate(parts):
        if lst:
            f = os.path.join(rd, "parents_%02d.txt" % i)
            U.write_list(f, lst)
            jobs.append(("completeness part %d (%d parents)" % (i, len(lst)), ["--check-children", f, "--input", l6, "--gen-output", c7p], f + ".log"))
    f = os.path.join(rd, "parents_nopru.txt")
    U.write_list(f, small)
    jobs.append(("completeness without pruning (%d parents)" % len(small), ["--check-children", f, "--input", l6, "--gen-output", c7p, "--nopru"], f + ".log"))
    print("  soundness: %d seeded outputs (seed %d); completeness: %d parents (10 with most children, %d seeded with children,"
          " %d seeded of any kind); without pruning: %d small parents" % (len(snd), REF_SEED, len(par), 20, 20, len(small)))
    print("  %d separate p05_gen_ref.py programs, at most %d at a time" % (len(jobs), W))
    t0 = time.time()
    running, results = [], {}
    queue = list(jobs)
    while queue or running:
        while queue and len(running) < W:
            name, args, logf = queue.pop(0)
            fo = open(logf, "w", encoding="utf-8")
            pr = subprocess.Popen([sys.executable, os.path.join(P05, "p05_gen_ref.py")] + args, stdout=fo, stderr=subprocess.STDOUT)
            running.append((name, pr, fo, logf))
        time.sleep(1.0)
        still = []
        for name, pr, fo, logf in running:
            if pr.poll() is None:
                still.append((name, pr, fo, logf))
            else:
                fo.close()
                txt = open(logf, encoding="utf-8").read()
                last = [l for l in txt.split("\n") if l.strip()][-1]
                summ = [l for l in txt.split("\n") if l.startswith(("soundness check", "completeness check"))]
                results[name] = last
                print("  [%s] %-42s %s | %s" % (U.fmt_h(time.time() - t0), name, last, summ[0] if summ else ""))
                sys.stdout.flush()
        running = still
    allok = all(v == "RESULT: PASS" for v in results.values())
    chk.check(allok, "every p05_gen_ref.py check passed (%d programs)" % len(results))
    U.atomic_write_json(os.path.join(rd, "t1_ref_summary.json"), {"results": results, "soundness_n": len(snd), "parents": par,
                                                                   "nopru": small, "seed": REF_SEED, "wall_s": time.time() - t0})
    return results


def main():
    ap = argparse.ArgumentParser(description="P06 T0(a)/T1: run the unchanged p05_gen.py and check its output")
    ap.add_argument("--t0a", action="store_true")
    ap.add_argument("--t1", action="store_true")
    ap.add_argument("--t1-ref", action="store_true")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    a = ap.parse_args()
    if not (a.t0a or a.t1 or a.t1_ref):
        print(__doc__)
        return 0
    name = "t0a" if a.t0a else ("t1" if a.t1 else "t1_ref")
    U.start_log(os.path.join(HERE, "p06_gen_check_%s.log" % name))
    U.env_record("p06_gen_check.py --%s  (Erdos #132, worker prompt P06a)" % name.replace("_", "-"),
                 extra_files=[os.path.join(P05, f) for f in ("p05_gen.py", "p05_gen_ref.py", "p05_util.py")])
    U.set_low_priority()
    chk = U.Checks()
    try:
        check_p05(chk)
        with U.KeepAwake():
            if a.t0a:
                t0a(a, chk)
            elif a.t1:
                t1(a, chk)
            else:
                t1_ref(a, chk)
    except Fatal as e:
        chk.check(False, str(e))
    except KeyboardInterrupt:
        print("RESULT: FAIL interrupted (run the same command again; p05_gen.py resumes)")
        return 130
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
