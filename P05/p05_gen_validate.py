# -*- coding: utf-8 -*-
"""
p05_gen_validate.py   (Erdos #132, worker prompt P05, task T1)  --  validation runs for p05_gen.py

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
It runs the validation tests (a)-(d) and (g) of P05 T1 on p05_gen.py and writes
everything to p05_gen_validate.log.  Bakeas does NOT need to run it (all of it
was run in the worker's sandbox; the logs are in reference_logs\\).  It may be
run after the level-6 run as an extra check (a few minutes, plus (g)).

  (a) C5 from L4 (L4 = the 25 canonical 4-point forms minus the monochromatic K4):
      must have 1,193 members.
  (b) C6 from L5: 537,230 members and the content hash 8f8e8379...0aba of P03's
      C6.txt.gz (with P03's header lines).
  (c) unfiltered: n = 5 from all 25 canonical 4-point forms (1,205, and equal to
      P03's brute-force orderly list), n = 6 from all 1,205 canonical 5-point
      forms (968,093 = the Burnside count of P02/P03).
  (d) the level-7 controls: generator on L6 := controls6.txt (341 patterns); every
      pattern of controls7.txt (brute force, p05_gen_ref.py --controls7) must be in
      the output.
  (g) timing on a synthetic L6 of about 20,000 patterns.
The canonical 4- and 5-point lists come from p03_core.orderly_levels (P03's
brute-force code), not from p05_gen.py.

Commands:  python p05_gen_validate.py --all --workers 2        (a)-(d)
           python p05_gen_validate.py --timing --workers 2     (g)
"""

import sys, os, time, argparse, random, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p05_util as U
import p05_gen as G


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--timing", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--work", default=os.path.join(HERE, "validate_gen"))
    ap.add_argument("--l5", default=os.path.join(HERE, "..", "P03", "L5.txt"))
    ap.add_argument("--c6", default=os.path.join(HERE, "..", "P03", "C6.txt.gz"))
    ap.add_argument("--controls6", default=os.path.join(HERE, "..", "P03", "controls6.txt"))
    ap.add_argument("--controls7", default=os.path.join(HERE, "controls7.txt"))
    ap.add_argument("--pilot-l6", default=None, help="pilot L6.txt (for the synthetic timing list)")
    ap.add_argument("--synthetic-size", type=int, default=20000)
    a = ap.parse_args()
    W = a.work
    os.makedirs(W, exist_ok=True)
    U.start_log(os.path.join(W, "p05_gen_validate.log"))
    U.env_record("p05_gen_validate.py  (Erdos #132, P05 T1 validation)")
    chk = U.Checks()
    import p03_core as C
    if a.all:
        print("\n(a)-(c): small levels")
        lv = C.orderly_levels(5, 6)                          # P03 brute-force orderly lists
        c4 = [C.to_str(v) for v in lv[4]]
        c5 = [C.to_str(v) for v in lv[5]]
        chk.check(len(c4) == 25 and len(c5) == 1205, "P03 brute force: 25 canonical 4-point and 1,205 5-point forms")
        L4 = [x for x in c4 if x != "000000"]
        for nm, lst in (("all4.txt", c4), ("L4.txt", L4), ("all5.txt", c5)):
            U.atomic_write_bytes(os.path.join(W, nm), U.list_text(lst).encode("ascii"))
        runs = (("(a) C5 from L4", "L4.txt", 1193, None), ("(c) n=5 unfiltered", "all4.txt", 1205, c5),
                ("(c) n=6 unfiltered", "all5.txt", 968093, None))
        for name, f, want, eq in runs:
            rd = os.path.join(W, "run_" + f.replace(".txt", ""))
            shutil.rmtree(rd, ignore_errors=True)
            t0 = time.time()
            out, h, cnt, per, st = G.generate(os.path.join(W, f), rd, workers=a.workers, quiet=True)
            chk.check(cnt == want, "%s: %d patterns (expected %d), %.1f s; pattern-list hash %s"
                      % (name, cnt, want, time.time() - t0, U.list_hash(U.read_list(out))))
            if eq is not None:
                chk.check(U.read_list(out) == eq, "%s: identical to P03's brute-force orderly list" % name)
        print("\n(b): C6 from L5")
        rd = os.path.join(W, "run_C6_from_L5")
        shutil.rmtree(rd, ignore_errors=True)
        t0 = time.time()
        shutil.copy(a.l5, os.path.join(W, "L5.txt"))
        out, h, cnt, per, st = G.generate(os.path.join(W, "L5.txt"), rd, workers=a.workers, quiet=True, header_tag="P03 T2")
        chk.check(cnt == 537230, "(b) |C6| = %d (expected 537,230), %.1f s" % (cnt, time.time() - t0))
        chk.check(h == U.C6_CONTENT_SHA256, "(b) content hash %s = P03's C6 (8f8e8379...0aba)" % h)
        if os.path.exists(a.c6):
            chk.check(U.read_list(out) == U.read_list(a.c6), "(b) identical pattern list to %s" % a.c6)
        print("\n(d): level-7 controls")
        if os.path.exists(a.controls7):
            rd = os.path.join(W, "run_C7_from_controls6")
            shutil.rmtree(rd, ignore_errors=True)
            t0 = time.time()
            try:
                out, h, cnt, per, st = G.generate(a.controls6, rd, workers=a.workers, quiet=True, controls=a.controls7)
                chk.check(True, "(d) generator on controls6 (341): %d patterns, %.1f s; all %d controls7 patterns present"
                          % (cnt, time.time() - t0, len(U.read_list(a.controls7))))
            except G.Fatal as e:
                chk.check(False, "(d) %s" % e)
        else:
            chk.check(False, "(d) controls7.txt not found (build it with p05_gen_ref.py --controls7 controls7.txt)")
    if a.timing:
        print("\n(g): timing on a synthetic L6")
        C6 = U.read_list(a.c6)
        ctrl = U.read_list(a.controls6)
        pil = U.read_list(a.pilot_l6) if a.pilot_l6 else []
        base = set(ctrl) | set(pil)
        rest = sorted(set(C6) - base)
        rng = random.Random(20261131)
        extra = rng.sample(rest, max(0, a.synthetic_size - len(base)))
        syn = sorted(base | set(extra))
        sp = os.path.join(W, "L6_synthetic.txt")
        U.atomic_write_bytes(sp, U.list_text(syn).encode("ascii"))
        print("  synthetic L6: %d patterns (%d controls, %d pilot-L6, %d random C6, seed 20261131); content SHA-256 %s"
              % (len(syn), len(ctrl), len(pil), len(extra), U.list_hash(syn)))
        rd = os.path.join(W, "run_C7_synthetic")
        shutil.rmtree(rd, ignore_errors=True)
        t0 = time.time()
        out, h, cnt, per, st = G.generate(sp, rd, workers=a.workers, quiet=False)
        el = time.time() - t0
        print("  synthetic run: %d children in %.1f s wall with %d workers" % (cnt, el, a.workers))
        chk.check(True, "(g) timing run finished")
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
