# -*- coding: utf-8 -*-
"""
p06b_recertify.py   (Erdos #132, worker prompt P06b, task T1)
                    --  survivor upgrade and recertification of the kept patterns of a level n >= 8

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.
Generalised from p06_recertify.py (P06, unchanged; its levels 6 and 7 stay there).

What this script does, in plain words
-------------------------------------
It takes the list of KEPT patterns of a finished, verified FULL level-n run (rank<n>\\L<n>.txt,
checked against rank<n>\\summary<n>.json) and their labels, and works in two stages.

Stage 1 -- SURVIVOR UPGRADE.  For every kept pattern whose survival is only heuristic
(SURV_3PRIMES, or UNDECIDED without an E1 constant) it runs python-flint's own Buchberger
over Q (E1) with a longer time limit (180 s, lowered automatically so that the stage fits
1.5 h).  A complete basis without a constant -> SURV_PROVED_Q; a constant -> NOT a kill,
the pattern becomes a stage-2 target; a time or memory stop -> the label stays.
Stage 2 -- CERTIFICATES.  For every UNDECIDED pattern it searches a certificate with several
methods, EACH AS ITS OWN WORKER TASK with its own time limit (RABQ replay first, other primes,
sugar, the full product, direct Buchberger over Q).
A pattern is killed ONLY if its certificate is accepted by the pure checker p03_cert_check.py,
first in the worker and then again by p06b_verify_recert.py, a SEPARATE program that uses only
the checker and the standard library.  Keeping a pattern is always sound.
If nothing needs to be done (every kept pattern is SURV_PROVED_Q), the script still writes
L<n>_v2.txt (= L<n>.txt) and runs the re-check, so that the next level always reads a
recertified, re-checked list.

Commands (Anaconda Prompt, env c7, in the P06b folder):
    python p06b_recertify.py --level 8 --go        output in recert8\\ (after the full level-8 run)
    python p06b_recertify.py --level 8 --status    progress (read-only)
The same --go command resumes after any interruption.
Options: --workers N (stage 1, default 7), --cert-workers N (stage 2, default 7),
         --ram-gb G (default 7, all workers together), --budget S (stage 2, seconds per pattern;
         default 300), --e1-cap S (default 180), --e1-hours H (default 1.5).
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, collections, subprocess, gzip, hashlib, random

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
from p06b_util import Fatal

E1_CAP_DEFAULT = 180.0
E1_HOURS_DEFAULT = 1.5
TOTAL_HOURS_DEFAULT = 8.0       # stage 2: every target using its full budget must fit
MIN_BUDGET = 60.0
PROGRESS_EVERY = 120.0
SAMPLE_SEED_L7 = 20261201


# ---------------------------------------------------------------------------
# inputs
# ---------------------------------------------------------------------------

def tsv_columns(path, cols):
    """{pattern: {col: value}} for the given columns (streamed; status6.tsv has 537,230 rows)."""
    out = {}
    hdr = None
    with open(path, "rb") as f:
        for raw in f:
            l = raw.decode("ascii").rstrip("\r\n")
            if not l:
                continue
            fl = l.split("\t")
            if hdr is None:
                hdr = fl
                ix = [hdr.index(c) for c in cols]
                ip = hdr.index("pattern")
                continue
            out[fl[ip]] = {c: sys.intern(fl[i]) for c, i in zip(cols, ix)}
    return out


def load_level(n, chk, rank_dir, allow_pilot=False):
    """Level n: base L<n>.txt and labels from the level-n run (content hashes checked against summary<n>.json)."""
    sm = os.path.join(rank_dir, "summary%d.json" % n)
    if not os.path.exists(sm):
        raise Fatal("%s not found -- has the level-%d run finished?" % (sm, n))
    S = json.load(open(sm, encoding="ascii"))
    if S.get("mode") != "full" and not allow_pilot:
        chk.check(False, "summary%d.json is from a %s run, not the full run" % (n, S.get("mode")))
        raise Fatal("the recertification needs the FULL level-%d run" % n)
    if not chk.check((S.get("verify%d" % n) or {}).get("result") == "PASS" and S.get("level", n) == n,
                     "summary%d.json: level %d, pass 3 (engine-free re-check) PASS" % (n, n)):
        raise Fatal("the level-%d run did not pass its re-check" % n)
    Ln, stn, kn = "L%d.txt" % n, "status%d.tsv" % n, "kills%d.txt.gz" % n
    files = {Ln: (os.path.join(rank_dir, Ln), S["L%d_content_sha256" % n]),
             stn: (os.path.join(rank_dir, stn), S["status%d_content_sha256" % n]),
             kn: (os.path.join(rank_dir, kn), S["kills_content_sha256"])}
    for name, (path, want) in files.items():
        h = U.content_hash(path)
        if not chk.check(h == want, "%s content SHA-256 %s %s summary%d.json" % (name, h, "=" if h == want else "!=", n)):
            raise Fatal("%s does not match summary%d.json" % (name, n))
    base = U.read_list(files[Ln][0])
    st = tsv_columns(files[stn][0], ("label", "E1_over_Q"))
    labels, src, e1const = {}, {}, set()
    for p in base:
        lab, e1 = st[p]["label"], st[p]["E1_over_Q"]
        labels[p] = lab
        if lab == "SURV_PROVED_Q":
            src[p] = "level-%d run, pass 4b: E1 complete basis without a constant" % n
        elif lab == "SURV_3PRIMES":
            src[p] = "level-%d run, pass 4: proper ideal mod 3 primes; E1 timeout" % n
        elif lab == "UNDECIDED":
            if e1 == "kill":
                e1const.add(p)
                src[p] = "level-%d run: E1 found a constant, no certificate" % n
            else:
                src[p] = "level-%d run: undecided (E1 %s)" % (n, e1)
        else:
            raise Fatal("unexpected label %s for kept pattern %s" % (lab, p))
    ctrl = U.controls_path(n)
    info = {"level": n, "base_name": Ln, "base_path": files[Ln][0], "base_content_sha256": S["L%d_content_sha256" % n],
            "base_hash_source": "summary%d.json" % n, "summary_path": sm, "inputs": {k: v[1] for k, v in files.items()},
            "controls_path": ctrl, "controls_sha256": U.CONTROLS_SHA[n][0], "n_C": S.get("n_C"),
            "all_kills7": U.read_list(files[kn][0])}
    return base, labels, src, e1const, set(), info


# ---------------------------------------------------------------------------
# journals
# ---------------------------------------------------------------------------

def read_jsonl(path):
    """Append-only JSONL; a half-written last line (crash) is cut off."""
    out = {}
    if not os.path.exists(path):
        return out
    data = open(path, "rb").read()
    cut = data.rfind(b"\n") + 1
    if cut < len(data):
        with open(path, "r+b") as f:
            f.truncate(cut)
        data = data[:cut]
    for line in data.split(b"\n"):
        if line:
            try:
                o = json.loads(line)
            except Exception:
                continue
            out[o["p"]] = o["r"]
    return out


def append_jsonl(fh, p, r):
    fh.write((json.dumps({"p": p, "r": r}, separators=(",", ":"), sort_keys=True) + "\n").encode("ascii"))
    fh.flush()
    try:
        os.fsync(fh.fileno())
    except Exception:
        pass


def read_cert_journal(jp, certdir):
    """Finished stage-2 targets.  A target whose certificate file is missing or damaged is done again."""
    done = {}
    for p, r in read_jsonl(jp).items():
        if r.get("cert_file"):
            try:
                raw = gzip.decompress(open(os.path.join(certdir, r["cert_file"]), "rb").read())
                good = raw.endswith(b"\n") and hashlib.sha256(raw[:-1]).hexdigest() == r.get("cert_sha256")
            except Exception:
                good = False
            if not good:
                continue
        done[p] = r
    return done


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------

def out_names(n):
    return {"dir": "recert%d" % n if n >= 8 else "recert%d_test" % n, "kills": "kills%d_add.txt" % n, "newlist": "L%d_v2.txt" % n,
            "labels": "L%d_v2_labels.tsv" % n, "tsv": "recert%d.tsv" % n, "upg": "upgrade%d.tsv" % n,
            "summary": "recert%d_summary.json" % n, "log": "p06b_recertify%d.log" % n}


def main():
    ap = argparse.ArgumentParser(description="P06b: survivor upgrade + recertification (level n >= 8; 7 only as a test)")
    ap.add_argument("--level", type=int, choices=tuple(range(7, 15)))
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--cert-workers", type=int, default=None)
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--budget", type=float, default=None)
    ap.add_argument("--e1-cap", type=float, default=E1_CAP_DEFAULT)
    ap.add_argument("--e1-hours", type=float, default=E1_HOURS_DEFAULT)
    ap.add_argument("--total-hours", type=float, default=TOTAL_HOURS_DEFAULT)
    ap.add_argument("--out", default=None, help=argparse.SUPPRESS)               # test: output folder
    ap.add_argument("--rank-dir", default=None, help=argparse.SUPPRESS)          # test: folder of the level-7 run
    ap.add_argument("--upgrade-limit", type=int, default=0, help=argparse.SUPPRESS)   # test: only the first N upgrade targets
    ap.add_argument("--allow-pilot-base", action="store_true", help=argparse.SUPPRESS)  # test: level 7 on a pilot
    a = ap.parse_args()
    if a.level is None:
        print(__doc__)
        print("Nothing started.  Use --level n with --go or --status.")
        return 0
    nm = out_names(a.level)
    out = os.path.abspath(a.out or os.path.join(HERE, nm["dir"]))
    if a.status:
        return status(out, nm)
    if not a.go:
        print(__doc__)
        print("Nothing started.  Add --go.")
        return 0
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, nm["log"]))
    U.env_record("p06b_recertify.py --level %d  (Erdos #132, worker prompt P06b, T1/T4)" % a.level)
    U.set_low_priority()
    chk = U.Checks()
    code = 1
    try:
        bad = U.check_copies()
        if bad:
            raise Fatal("these files in P06 are not the unchanged copies: %s" % bad)
        chk.check(True, "p03_core.py, p03_cert_check.py, p05_engine.py and p06_engine.py are the unchanged P03/P05/P06 files (content hashes)")
        with U.KeepAwake():
            run(a, out, nm, chk)
    except Fatal as e:
        chk.check(False, str(e))
    except KeyboardInterrupt:
        print("\n  interrupted -- run the same command again to continue")
        print("RESULT: FAIL interrupted")
        return 130
    print(chk.result_line())
    return 0 if not chk.fails else 1


def run(a, out, nm, chk):
    import p06_engine as E
    C = E.C
    level = a.level
    print("\n" + "=" * 72)
    print("INPUT")
    print("=" * 72)
    rank_dir = os.path.abspath(a.rank_dir or U.rank_dir(level))
    if a.allow_pilot_base:
        print("  TEST: level %d on a PILOT run folder (sandbox only)" % level)
    base, labels, src, e1const, tried, info = load_level(level, chk, rank_dir, a.allow_pilot_base)
    ctrl = info["controls_path"]
    controls = set(U.read_list(ctrl))
    if not chk.check(U.content_hash(ctrl) == info["controls_sha256"], "%s content hash (%d controls)" % (os.path.basename(ctrl), len(controls))):
        raise Fatal("controls file changed")
    cnt = collections.Counter(labels.values())
    print("  base list %s: %d patterns; labels %s" % (info["base_name"], len(base), dict(sorted(cnt.items()))))
    upg = [p for p in base if labels[p] == "SURV_3PRIMES" or (labels[p] == "UNDECIDED" and p not in e1const)]
    if a.upgrade_limit:
        upg = upg[:a.upgrade_limit]
        print("  TEST: stage 1 limited to the first %d targets" % len(upg))
    print("  stage 1 (E1 upgrade) targets: %d (SURV_3PRIMES %d, UNDECIDED without an E1 constant %d)"
          % (len(upg), sum(1 for p in upg if labels[p] == "SURV_3PRIMES"), sum(1 for p in upg if labels[p] == "UNDECIDED")))
    print("  UNDECIDED with an E1 constant (stage 2 targets in any case): %d %s" % (len(e1const), sorted(e1const)[:5]))
    cfgp = os.path.join(out, "config.json")
    src_info = {k: v for k, v in info.items() if k != "all_kills7"}
    if os.path.exists(cfgp):
        cfg = json.load(open(cfgp, encoding="ascii"))
        if cfg["source"]["base_content_sha256"] != info["base_content_sha256"] or cfg["level"] != level:
            raise Fatal("this folder holds a run on OTHER inputs (%s); use another folder" % cfgp)
        print("  resuming: config.json found")
    else:
        cfg = {"level": level, "source": src_info, "upgrade_targets": upg, "controls_path": ctrl,
               "e1_cap": None, "cert_budget": None, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
        U.atomic_write_json(cfgp, cfg)
    bp = os.path.join(out, "base_list.txt")
    if not os.path.exists(bp):
        U.write_list(bp, base)
    if not chk.check(U.content_hash(bp) == info["base_content_sha256"], "base_list.txt in the output folder = %s (content hash)" % info["base_name"]):
        raise Fatal("base list changed")
    W = max(1, a.workers)
    Wc = max(1, a.cert_workers or W)
    redflags = []

    # ---------------- stage 1: E1 upgrade ----------------
    print("\n" + "=" * 72)
    print("STAGE 1  survivor upgrade: E1 (python-flint Buchberger over Q) with a longer time limit")
    print("=" * 72)
    if cfg.get("e1_cap") is None:
        n1 = max(1, len(upg))
        cap = min(a.e1_cap, a.e1_hours * 3600.0 * W / n1 - 5.0)
        cap = max(30.0, cap)
        cfg["e1_cap"] = cap
        U.atomic_write_json(cfgp, cfg)
    cap = cfg["e1_cap"]
    print("  %d targets, cap %.0f s per pattern (hard stop by the pool), %d workers -> at most %s (rule: <= %.1f h)"
          % (len(upg), cap, W, U.fmt_h(len(upg) * (cap + 2.0) / W), a.e1_hours))
    e1p = os.path.join(out, "e1_upgrade.jsonl")
    e1 = read_jsonl(e1p)
    labels0 = dict(labels)

    def e1_round(todo, workers, retried, cap):
        if not todo:
            return
        C.set_memory_budget(a.ram_gb * 1024.0, workers)
        print("  round with %d workers (%.1f GB each): %d patterns, cap %.0f s" % (workers, a.ram_gb / workers, len(todo), cap))
        fh = open(e1p, "ab")
        st = collections.Counter()
        t0 = time.time()

        def on_result(tid, res):
            r = {k: res.get(k) for k in ("status", "t", "wall", "gb_len", "error", "task_mem_mb")}
            r["retried"] = retried
            r["cap"] = cap_
            append_jsonl(fh, tid, r)
            e1[tid] = r
            st[r["status"]] += 1

        cap_ = cap
        pool = E.Pool6(min(workers, len(todo)), HERE)
        try:
            pool.run([(p, "flint_naive", {"pstr": p}, cap) for p in todo], on_result, progress_every=PROGRESS_EVERY,
                     progress_fn=lambda: print("  [%s stage 1] %d / %d %s" % (time.strftime("%H:%M"), sum(st.values()), len(todo), dict(st))))
        finally:
            pool.terminate_all()
            fh.close()
        print("  round finished in %s: %s (killed workers %d, largest worker memory %.0f MB)"
              % (U.fmt_h(time.time() - t0), dict(st), pool.restarts, pool.mem_max))

    e1_round([p for p in upg if p not in e1], W, False, cap)
    again = [p for p in upg if e1[p].get("status") in ("hard_mem", "error") and not e1[p].get("retried")]
    if again:
        W2 = max(1, W // 3)
        cap2 = max(30.0, min(cap, a.e1_hours * 3600.0 * W2 / len(again) - 5.0))
        print("  RETRY ROUND: %d patterns hit the memory limit or a worker error; %d workers, cap %.0f s (so that this"
              " round also fits %.1f h)" % (len(again), W2, cap2, a.e1_hours))
        e1_round(again, W2, True, cap2)
    newconst = []
    for p in upg:
        s = e1[p].get("status")
        if s == "gb_complete":
            labels[p] = "SURV_PROVED_Q"
            src[p] = "P06b recertification stage 1: E1 complete basis without a constant (cap %.0f s); before: %s" % (cap, src[p])
        elif s == "kill":
            newconst.append(p)
            e1const.add(p)
            src[p] = "P06b stage 1: E1 found a constant (no certificate yet); before: %s" % src[p]
            if labels[p] == "SURV_3PRIMES":
                redflags.append("E1 found a constant for %s, but 3 primes gave complete bases without one" % p)
    c1 = collections.Counter(e1[p].get("status") for p in upg)
    print("  stage 1 results: %s -> upgraded to SURV_PROVED_Q: %d; new E1 constants (stage-2 targets): %d"
          % (dict(c1), c1.get("gb_complete", 0), len(newconst)))
    # ---------------- stage 2: certificates ----------------
    print("\n" + "=" * 72)
    print("STAGE 2  certificates for the UNDECIDED patterns (every method is its own task with its own time limit)")
    print("=" * 72)
    targets = [p for p in base if labels[p] == "UNDECIDED" and (p in e1const or p not in tried)]
    targets = sorted(targets, key=lambda p: (p not in e1const, p))
    budget0 = a.budget or 300.0
    if cfg.get("cert_budget") is None:
        n2 = max(1, len(targets))
        B = min(budget0, a.total_hours * 3600.0 * Wc / n2 - 15.0)
        cfg["cert_budget"] = max(MIN_BUDGET, B)
        cfg["targets"] = targets
        U.atomic_write_json(cfgp, cfg)
    elif cfg.get("targets") != targets:
        raise Fatal("the stage-2 target list differs from the one recorded when this run started")
    B = cfg["cert_budget"]
    order = [m for m, w in E.RECERT_ORDER]
    weights = [w for m, w in E.RECERT_ORDER]
    print("  %d targets: %s" % (len(targets), targets[:10]))
    print("  budget %.0f s per pattern, %d workers, %.1f GB in total; methods in this order (share of the remaining time):"
          % (B, Wc, a.ram_gb))
    print("    " + ", ".join("%s (%.0f%%)" % (m, 100 * w) for m, w in E.RECERT_ORDER))
    print("  projection (every target using its full budget): %s  (rule: <= %.0f h)" % (U.fmt_h(len(targets) * (B + 15.0) / Wc), a.total_hours))
    jp = os.path.join(out, "journal.jsonl")
    certdir = os.path.join(out, "certs")
    os.makedirs(certdir, exist_ok=True)
    done = read_cert_journal(jp, certdir)
    print("  already done: %d of %d" % (sum(1 for p in targets if p in done), len(targets)))

    def cert_round(todo, workers, retried, B):
        if not todo:
            return
        C.set_memory_budget(a.ram_gb * 1024.0, workers)
        print("  round with %d workers (%.1f GB each): %d patterns" % (workers, a.ram_gb / workers, len(todo)))
        fh = open(jp, "ab")
        st = collections.Counter()
        t0 = time.time()

        def on_final(job):
            r = dict(job.rec)
            r["retried"] = retried
            if job.cert_gz is not None:
                U.atomic_write_bytes(os.path.join(certdir, job.p + ".json.gz"), job.cert_gz)
                r["cert_file"] = job.p + ".json.gz"
                if job.p in controls:
                    raise Fatal("POSITIVE CONTROL %s got a verified certificate -- checker or formulation bug; stop and report" % job.p)
            redflags.extend(job.redflags)
            append_jsonl(fh, job.p, r)
            done[job.p] = r
            st[r["status"]] += 1
            print("  %s  %-14s %-24s %7.1f s%s" % (job.p, r["status"], r.get("method", "-"), r.get("t_total", 0.0),
                  ("  cert %d bytes, %s steps" % (r.get("cert_bytes", 0), r.get("cert_steps"))) if r.get("cert_bytes") else ""))
            for s in r["steps"]:
                print("      %-24s %-18s %7.1f s (cap %5.0f s)%s" % (s.get("method"), s.get("status"), float(s.get("t") or s.get("wall") or 0),
                      float(s.get("cap") or 0), ("  why: " + s["why"]) if s.get("why") else ""))
            sys.stdout.flush()

        jobs = (E.ChainJob(p, p, B, order, weights, triage=False, factors=None, stop_if_proper=True) for p in todo)
        pool = E.Pool6(min(workers, len(todo)), HERE)
        try:
            E.run_jobs(pool, jobs, on_final, progress_every=PROGRESS_EVERY,
                       progress_fn=lambda: print("  [%s stage 2] %d / %d done %s" % (time.strftime("%H:%M"), sum(st.values()), len(todo), dict(st))))
        finally:
            pool.terminate_all()
            fh.close()
        print("  round finished in %s: %s (killed workers %d, largest worker memory %.0f MB)"
              % (U.fmt_h(time.time() - t0), dict(st), pool.restarts, pool.mem_max))

    cert_round([p for p in targets if p not in done], Wc, False, B)

    def mem_stopped(r):
        return (r.get("status") != "kill" and not r.get("retried")
                and any(s.get("status") in ("hard_mem", "cap_mem") for s in r.get("steps", [])))
    again = [p for p in targets if mem_stopped(done[p])]
    if again:
        W2 = max(1, Wc // 3)
        B2 = max(MIN_BUDGET, min(B, a.total_hours * 3600.0 * W2 / len(again) - 15.0))
        print("\n  RETRY ROUND: %d targets hit a memory limit; again with %d workers, budget %.0f s per pattern" % (len(again), W2, B2))
        cert_round(again, W2, True, B2)

    # ---------------- own lists ----------------
    print("\n" + "=" * 72)
    print("LISTS (this script's own result; the independent re-check must reproduce them)")
    print("=" * 72)
    kills = sorted(p for p in targets if done[p].get("status") == "kill")
    kset = set(kills)
    newlist = [p for p in base if p not in kset]
    hk = U.write_list(os.path.join(out, nm["kills"]), kills)
    hl = U.write_list(os.path.join(out, nm["newlist"]), newlist)
    print("  %s: %d patterns   content SHA-256 %s" % (nm["kills"], len(kills), hk))
    print("  %s: %d patterns   content SHA-256 %s   (= %d - %d)" % (nm["newlist"], len(newlist), hl, len(base), len(kills)))
    chk.check(not (kset & controls), "no control among the new kills")

    # ---------------- independent re-check ----------------
    print("\n" + "=" * 72)
    print("INDEPENDENT RE-CHECK: p06b_verify_recert.py (separate program; its own log in %s)" % out)
    print("=" * 72)
    cmd = [sys.executable, os.path.join(HERE, "p06b_verify_recert.py"), "--dir", out, "--workers", str(max(W, Wc))]
    print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
    sys.stdout.flush()
    r = subprocess.run(cmd)
    vp = os.path.join(out, "verify_recert_summary.json")
    if not os.path.exists(vp):
        raise Fatal("p06b_verify_recert.py did not finish (exit code %s)" % r.returncode)
    v = json.load(open(vp, encoding="ascii"))
    print("  p06b_verify_recert.py: %s ; verified kills %s ; certificates failing %s" % (v.get("result"), v.get("n_verified"), v.get("n_failed")))
    chk.check(v.get("result") == "PASS", "the independent re-check passed")
    chk.check(v.get("kills_content_sha256") == hk, "%s: re-check content hash %s = this script's" % (nm["kills"], v.get("kills_content_sha256")))
    chk.check(v.get("newlist_content_sha256") == hl, "%s: re-check content hash %s = this script's" % (nm["newlist"], v.get("newlist_content_sha256")))
    verified = set(v.get("verified", []))
    if verified != kset:
        raise Fatal("the re-check verified a different set of kills")

    # ---------------- labels and tables ----------------
    for p in kills:
        labels.pop(p, None)
    lt = "pattern\tcolours\tlabel\tsource\n" + "".join("%s\t%d\t%s\t%s\n" % (p, int(max(p)) + 1, labels[p], src[p]) for p in newlist)
    hlab = U.write_text_with_hash(os.path.join(out, nm["labels"]), lt)
    print("  %s: %d lines + header   content SHA-256 %s" % (nm["labels"], len(newlist), hlab))
    up_lines = ["pattern\tcolours\tlabel_before\tE1_status\tE1_time_s\tlabel_after\tsource_after"]
    for p in upg:
        rr = e1[p]
        up_lines.append("\t".join(str(x) for x in (p, int(max(p)) + 1, labels0[p], rr.get("status"),
                                                    "%.2f" % float(rr.get("t") or rr.get("wall") or 0), labels.get(p, "KILLED"), src[p])))
    hup = U.write_text_with_hash(os.path.join(out, nm["upg"]), "\n".join(up_lines) + "\n")
    print("  %s: %d lines + header   content SHA-256 %s" % (nm["upg"], len(upg), hup))
    hdr = ["pattern", "colours", "target_kind", "result", "method", "time_s", "cert_bytes", "cert_gz_bytes", "cert_steps",
           "worker_check", "verified", "factors", "methods_tried"]
    lines = ["\t".join(hdr)]
    for p in targets:
        d = done[p]
        tr = ";".join("%s:%s:%.1f/%.0f%s" % (s.get("method"), s.get("status"), float(s.get("t") or s.get("wall") or 0), float(s.get("cap") or 0),
                                             (":" + s["why"].replace("\t", " ")) if s.get("why") else "") for s in d.get("steps", []))
        lines.append("\t".join(str(x) for x in (
            p, int(max(p)) + 1, "E1_CONSTANT" if p in e1const else "UNDECIDED", d.get("status"), d.get("method", "-"),
            "%.3f" % float(d.get("t_total", 0.0)), d.get("cert_bytes", "-"), d.get("cert_gz_bytes", "-"), d.get("cert_steps", "-"),
            "yes" if d.get("cert_ok") else ("no" if "cert_ok" in d else "-"), "yes" if p in verified else "no",
            json.dumps(d.get("factors")) if d.get("factors") is not None else "-", tr or "-")))
    htsv = U.write_text_with_hash(os.path.join(out, nm["tsv"]), "\n".join(lines) + "\n")
    print("  %s: %d lines + header   content SHA-256 %s" % (nm["tsv"], len(targets), htsv))
    lc = collections.Counter(labels[p] for p in newlist)
    byc = collections.defaultdict(collections.Counter)
    for p in newlist:
        byc[int(max(p)) + 1][labels[p]] += 1
    print("\n  SUMMARY (level %d)" % level)
    print("    stage 1: %d targets -> %s" % (len(upg), dict(c1)))
    print("    stage 2: %d targets -> %d newly verified kills; outcomes %s" % (len(targets), len(kills),
                                                                              dict(collections.Counter(done[p]["status"] for p in targets))))
    if level in U.SZO_L:
        print("    |%s| = %d   (SzO Table 9, '#CGM up to (5)' at n = %d: %d; difference %+d)" % (nm["newlist"], len(newlist), level, U.SZO_L[level],
                                                                                              len(newlist) - U.SZO_L[level]))
    else:
        print("    |%s| = %d   (SzO Table 9 has no '#CGM up to (5)' count at n = %d; their #CGM at n = %d is %s)"
              % (nm["newlist"], len(newlist), level, level, U.SZO_C.get(level)))
    print("    labels: %s" % dict(sorted(lc.items())))
    print("    by number of colours: %s" % {k: dict(v) for k, v in sorted(byc.items())})
    summ = {"level": level, "n_base": len(base), "n_new": len(newlist), "new_kills": kills, "labels": dict(lc),
            "by_colours": {str(k): dict(v) for k, v in byc.items()}, "stage1": {"targets": len(upg), "cap_s": cap, "results": dict(c1),
            "new_constants": newconst}, "stage2": {"targets": targets, "budget_s": B, "workers": Wc,
            "outcomes": {p: done[p]["status"] for p in targets}},
            "kills_content_sha256": hk, "newlist_content_sha256": hl, "labels_content_sha256": hlab,
            "tsv_content_sha256": htsv, "upgrade_tsv_content_sha256": hup, "red_flags": redflags,
            "verify": {k: v.get(k) for k in ("result", "n_verified", "n_failed")}, "source": src_info,
            "code_sha256": U.code_hashes(), "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
    summ["comparison"] = comparison_n(level, out, newlist, labels, info, kills, chk)
    U.atomic_write_json(os.path.join(out, nm["summary"]), summ)
    for f in redflags[:20]:
        print("  [RED FLAG] " + f)
    chk.check(not redflags, "no red flags (%d)" % len(redflags))
    return summ


def comparison_n(level, out, Lv2, labels, info, kills_add, chk):
    """Numbers only (not interpreted): |L_n_v2| next to SzO's count, the labels, and a seeded sample of
    200 level-n kills for the second certificate path (P07/P08)."""
    print("\n" + "=" * 72)
    print("COMPARISON WITH SZO TABLE 9 (level %d) -- numbers only, not interpreted" % level)
    print("=" * 72)
    lc = collections.Counter(labels[p] for p in Lv2)
    decided = lc.get("SURV_PROVED_Q", 0)
    nC = info.get("n_C")
    lines = []
    lines.append("- |C%d| = %s (SzO Table 9, #CGM at n = %d: %s)" % (level, nC, level, U.SZO_C.get(level)))
    if level in U.SZO_L:
        lines.append("- |L%d_v2| = %d (SzO Table 9, '#CGM up to (5)' at n = %d: %d; difference %+d)"
                     % (level, len(Lv2), level, U.SZO_L[level], len(Lv2) - U.SZO_L[level]))
    else:
        lines.append("- |L%d_v2| = %d (SzO Table 9 gives no '#CGM up to (5)' count at n = %d; see P06b_report.md, T4, for what"
                     " their #CGM at n = %d is compared with)" % (level, len(Lv2), level, level + 1))
    lines.append("- labels: %s" % dict(sorted(lc.items())))
    lines.append("- fully decided in our sense (every kept pattern SURV_PROVED_Q): %s; SURV_PROVED_Q rests on python-flint: [GAP]"
                 % ("YES" if decided == len(Lv2) else "NO (%d patterns with a heuristic or undecided label)" % (len(Lv2) - decided)))
    allk = sorted(set(info.get("all_kills7", [])) | set(kills_add))
    sample = sorted(random.Random(SAMPLE_SEED_L7).sample(allk, min(200, len(allk)))) if allk else []
    hs = U.write_list(os.path.join(out, "second_path_sample200_L%d.txt" % level), sample)
    lines.append("- seeded sample of %d level-%d kills (seed %d) for the second certificate path: second_path_sample200_L%d.txt "
                 "(content SHA-256 %s)" % (len(sample), level, SAMPLE_SEED_L7, level, hs))
    for l in lines:
        print("  " + l)
    open(os.path.join(out, "comparison%d.md" % level), "w", encoding="ascii", newline="\n").write(
        "# Level %d after recertification (numbers only; not interpreted)\n\n" % level + "\n".join(lines) + "\n")
    return {"n_Lv2": len(Lv2), "n_C": nC, "szo_C": U.SZO_C.get(level), "szo_L": U.SZO_L.get(level), "labels": dict(lc),
            "sample_content_sha256": hs, "n_sample": len(sample)}


def status(out, nm):
    cfgp = os.path.join(out, "config.json")
    if not os.path.exists(cfgp):
        print("no run in %s" % out)
        return 0
    cfg = json.load(open(cfgp, encoding="ascii"))
    e1 = read_jsonl(os.path.join(out, "e1_upgrade.jsonl"))
    done = read_cert_journal(os.path.join(out, "journal.jsonl"), os.path.join(out, "certs"))
    print("run in %s (level %d): stage 1 %d of %d done %s; stage 2 %d of %s done %s"
          % (out, cfg["level"], len(e1), len(cfg["upgrade_targets"]), dict(collections.Counter(r.get("status") for r in e1.values())),
             len(done), len(cfg.get("targets") or []) if cfg.get("targets") is not None else "?",
             dict(collections.Counter(r.get("status") for r in done.values()))))
    sp = os.path.join(out, nm["summary"])
    if os.path.exists(sp):
        print("finished: %s" % json.load(open(sp))["finished"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
