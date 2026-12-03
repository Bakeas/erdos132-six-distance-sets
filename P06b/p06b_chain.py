# -*- coding: utf-8 -*-
"""
p06b_chain.py   (Erdos #132, worker prompt P06b, task T4)  --  the chain n = 8 ... 14, level by level

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
For every level n it runs, one after the other, the separate programs of P06b:
    1. p06b_gen.py --level n          C_n from the verified list L_{n-1}   (n = 8: the unchanged
                                      ..\\P05\\p05_gen.py; n >= 9: the own generator); all patterns of
                                      controls<n>.txt must be in C_n (fatal)
    2. p06b_rankn.py --level n --pilot   (skipped when |C_n| <= 300: a tiny level needs no pilot)
       the pilot's projection is read: if the full run would take more than 2 hours, the chain
       STOPS and asks (cost rule)
    3. p06b_rankn.py --level n --go   the full run (pass 3 = the engine-free re-check)
    4. p06b_recertify.py --level n --go   survivor upgrade + certificates for UNDECIDED patterns,
                                      re-checked by p06b_verify_recert.py; writes L<n>_v2.txt
and stops as soon as some C_n is empty (that is the end of the chain) or anything fails.
Every step is resumable: running the same command again continues where it stopped.

It also writes, for the comparison with Szollosi-Ostergard's Table 9, the "SzO convention"
counts: from level 10 on, C_n generated from the UNFILTERED C_{n-1} (heredity only, no rank test),
which is how we read their counts for n >= 9 (P06b_report.md, T4).  These extra lists are only
generated, never ranked.

Commands (Anaconda Prompt, env c7, in the P06b folder):
    python p06b_chain.py --status                    the state of every level (read-only) and the table
    python p06b_chain.py --auto --from 9             levels 9, 10, ... one after the other (ONLY after GO)
    python p06b_chain.py --szo-convention            the unfiltered comparison lists (generation only)
Options: --to N (last level, default 14), --workers N, --ram-gb G.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
from p06b_util import Fatal

TINY = 300
MAX_AUTO_H = 2.0


def run(cmd, label):
    print("\n  >>> %s: %s" % (label, " ".join('"%s"' % c if " " in c else c for c in cmd)))
    sys.stdout.flush()
    t0 = time.time()
    r = subprocess.run(cmd)
    print("  <<< %s finished in %s with exit code %d" % (label, U.fmt_h(time.time() - t0), r.returncode))
    sys.stdout.flush()
    return r.returncode, time.time() - t0


def jload(p):
    return json.load(open(p, encoding="ascii")) if os.path.exists(p) else None


def level_state(n):
    g = jload(os.path.join(U.gen_dir(n), "gen%d_summary.json" % n))
    pj = jload(os.path.join(HERE, "pilot%d" % n, "pilot_projection%d.json" % n))
    s = jload(os.path.join(U.rank_dir(n), "summary%d.json" % n))
    rc = jload(os.path.join(U.recert_dir(n), "recert%d_summary.json" % n))
    vr = jload(os.path.join(U.recert_dir(n), "verify_recert_summary.json"))
    return g, pj, s, rc, vr


def status(a):
    print("\nSTATE OF THE CHAIN (numbers only; not interpreted)")
    print("  level | |C_n| (SzO #CGM) | kills | |L_n| | after recert |L_n_v2| (SzO up to (5)) | labels of L_n_v2")
    rows = []
    for n in range(8, a.to + 1):
        g, pj, s, rc, vr = level_state(n)
        if not g:
            print("  %5d | not generated yet" % n)
            break
        cn = g["n_C"]
        kills = s["labels"].get("KILL_CERT", 0) if s else "-"
        Ln = s["kept"] if s else "-"
        v2 = rc["n_new"] if rc and vr and vr.get("result") == "PASS" else "-"
        lab = rc["labels"] if rc else "-"
        print("  %5d | %6d (%s) | %s | %s | %s (%s) | %s" % (n, cn, U.SZO_C.get(n), kills, Ln, v2, U.SZO_L.get(n, "-"), lab))
        rows.append({"level": n, "n_C": cn, "C_content_sha256": g["C_content_sha256"], "kills": kills, "n_L": Ln, "n_Lv2": v2,
                     "labels": lab, "szo_C": U.SZO_C.get(n), "szo_L": U.SZO_L.get(n),
                     "Lv2_content_sha256": rc.get("newlist_content_sha256") if rc else None})
        if cn == 0:
            print("  C%d is EMPTY: the chain ends here" % n)
            break
    sz = jload(os.path.join(HERE, "szo_convention", "szo_convention_summary.json"))
    if sz:
        print("\n  SzO-convention lists (C_n from the unfiltered C_{n-1}, n >= 10; generation only): %s" % sz.get("counts"))
    U.atomic_write_json(os.path.join(HERE, "chain_summary.json"), {"levels": rows, "szo_convention": sz,
                                                                   "time": time.strftime("%Y-%m-%d %H:%M:%S")})
    return rows


def auto(a, chk):
    py = sys.executable
    for n in range(a.frm, a.to + 1):
        print("\n" + "=" * 72)
        print("LEVEL %d" % n)
        print("=" * 72)
        g, pj, s, rc, vr = level_state(n)
        if not g:
            rcd, t = run([py, os.path.join(HERE, "p06b_gen.py"), "--level", str(n), "--workers", str(a.workers), "--ram-gb", str(a.ram_gb)],
                         "generate C%d" % n)
            if rcd != 0:
                raise Fatal("p06b_gen.py --level %d failed" % n)
            g = jload(os.path.join(U.gen_dir(n), "gen%d_summary.json" % n))
        print("  |C%d| = %d   (SzO #CGM at n = %d: %s)" % (n, g["n_C"], n, U.SZO_C.get(n)))
        if g["n_C"] == 0:
            print("  C%d is EMPTY: the chain ends here." % n)
            return n
        if not s:
            if g["n_C"] > TINY:
                if not pj:
                    rcd, t = run([py, os.path.join(HERE, "p06b_rankn.py"), "--level", str(n), "--pilot", "--workers", str(a.workers),
                                  "--ram-gb", str(a.ram_gb)], "pilot of level %d" % n)
                    if rcd != 0:
                        raise Fatal("the level-%d pilot failed" % n)
                    pj = jload(os.path.join(HERE, "pilot%d" % n, "pilot_projection%d.json" % n))
                tot = pj.get("total_worst_s", 0) / 3600.0
                print("  pilot projection for the full level-%d run: %.2f h (worst case)" % (n, tot))
                if tot > MAX_AUTO_H and not a.allow_long:
                    print("  STOP: the projection is above %.0f h. Send pilot%d\\ to the orchestrator and wait for its approval." % (MAX_AUTO_H, n))
                    raise Fatal("cost rule: level %d projected above %.0f h -- ask first" % (n, MAX_AUTO_H))
            rcd, t = run([py, os.path.join(HERE, "p06b_rankn.py"), "--level", str(n), "--go", "--workers", str(a.workers),
                          "--ram-gb", str(a.ram_gb)], "full run of level %d" % n)
            if rcd != 0:
                raise Fatal("the full level-%d run failed (or has red flags): see rank%d\\p06b_rank%d.log" % (n, n, n))
        if not (rc and vr and vr.get("result") == "PASS"):
            rcd, t = run([py, os.path.join(HERE, "p06b_recertify.py"), "--level", str(n), "--go", "--workers", str(a.workers),
                          "--ram-gb", str(a.ram_gb)], "recertification of level %d" % n)
            if rcd != 0:
                raise Fatal("the level-%d recertification failed: see recert%d\\p06b_recertify%d.log" % (n, n, n))
        g, pj, s, rc, vr = level_state(n)
        print("  level %d done: |C%d| = %d, kills %d, |L%d| = %d, |L%d_v2| = %d, labels %s"
              % (n, n, g["n_C"], s["labels"].get("KILL_CERT", 0), n, s["kept"], n, rc["n_new"], rc["labels"]))
        if s.get("controls_killed"):
            raise Fatal("a positive control was killed at level %d" % n)
    return None


def szo_convention(a, chk):
    """C_n from the UNFILTERED C_{n-1}, n >= 10 (starting from our C9), generation only."""
    py = sys.executable
    od = os.path.join(HERE, "szo_convention")
    os.makedirs(od, exist_ok=True)
    counts = {}
    prev = U.cand_path(9)
    if not os.path.exists(prev):
        raise Fatal("C9 is needed first")
    counts[9] = len(U.read_list(prev))
    for n in range(10, a.to + 1):
        out = os.path.join(od, "gen%d" % n)
        # the input must be a plain list (the generator's header names the input file)
        lst = os.path.join(od, "C%d_unfiltered.txt" % (n - 1))
        if not os.path.exists(lst):
            U.write_list(lst, U.read_list(prev))
        if not os.path.exists(os.path.join(out, "gen%d_summary.json" % n)):
            ctrl = U.controls_path(n) if n in U.CONTROLS_SHA else "none"
            rcd, t = run([py, os.path.join(HERE, "p06b_gen.py"), "--level", str(n), "--input", lst, "--out", out, "--engine", "own",
                          "--workers", str(a.workers), "--controls", ctrl, "--tag", "P06b T4, SzO convention"], "unfiltered C%d" % n)
            if rcd != 0:
                raise Fatal("unfiltered generation of level %d failed" % n)
        prev = os.path.join(out, "C%d.txt.gz" % n)
        counts[n] = len(U.read_list(prev))
        print("  unfiltered C%d: %d   (SzO #CGM at n = %d: %s)" % (n, counts[n], n, U.SZO_C.get(n)))
        if counts[n] == 0:
            break
    U.atomic_write_json(os.path.join(od, "szo_convention_summary.json"), {"counts": counts, "szo": {k: U.SZO_C.get(k) for k in counts}})
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--szo-convention", action="store_true")
    ap.add_argument("--from", dest="frm", type=int, default=9)
    ap.add_argument("--to", type=int, default=14)
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--allow-long", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    U.start_log(os.path.join(HERE, "p06b_chain.log"))
    U.env_record("p06b_chain.py  (Erdos #132, worker prompt P06b, task T4)", with_packages=False)
    chk = U.Checks()
    try:
        if not (a.status or a.auto or a.szo_convention):
            print(__doc__)
            print("Nothing started.")
            return 0
        if U.check_copies():
            raise Fatal("not the unchanged copies: %s" % U.check_copies())
        with U.KeepAwake():
            if a.auto:
                end = auto(a, chk)
                print("\n  chain finished%s" % ("; C%d is empty" % end if end else ""))
            if a.szo_convention:
                szo_convention(a, chk)
            status(a)
    except Fatal as e:
        chk.check(False, str(e))
    except KeyboardInterrupt:
        print("RESULT: FAIL interrupted -- run the same command again to continue")
        return 130
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
