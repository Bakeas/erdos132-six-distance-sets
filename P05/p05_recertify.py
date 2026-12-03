# -*- coding: utf-8 -*-
"""
p05_recertify.py   (Erdos #132, worker prompt P05, task T2)  --  a stronger certifier for UNDECIDED level-6 patterns

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
The level-6 run (P04) keeps every pattern it could not decide ("UNDECIDED").
For some of them python-flint's own Buchberger (E1) even says "1 is in the
ideal", i.e. the system has no solution, but we had no certificate, so the
pattern was (correctly) kept.  This script tries harder to find certificates
for exactly those patterns, with new methods (p05_engine.py):
  * trace-guided replay: compute modulo a prime, remember which steps led to
    the constant, redo only those steps exactly over Q;
  * Buchberger over Q with other settings (sugar / normal selection, reduced
    inputs or not, full or small Rabinowitsch product).
A pattern is killed ONLY if its certificate is accepted by the pure checker
p03_cert_check.py -- first inside the worker that found it, and then again by
p05_verify_recert.py, a SEPARATE program that uses only the checker and the
standard library and recomputes everything.  Keeping a pattern is always sound.

It only READS ..\\P04 (status6.tsv, summary6.json, L6.txt; their content
hashes are checked against summary6.json).  It writes into P05\\recert6\\:
  recert6.tsv      one line per target: pattern, method, time, certificate size, verified yes/no
  kills6_add.txt   the newly verified kills (+ .content.sha256)
  L6_v2.txt        L6 minus the newly verified kills (+ .content.sha256)
  certs\\          the certificates (one gzip file per kill)
  recert6_summary.json, p05_recertify.log, and p05_verify_recert.log (the independent re-check)

Commands (Anaconda Prompt, env c7, in the P05 folder):
    python p05_recertify.py --selftest        tiny test (1 process, about 1 minute; allowed during the level-6 run)
    python p05_recertify.py --status          progress (read-only)
    python p05_recertify.py --go              the real run on ..\\P04 -- ONLY after the orchestrator says GO.
                                              The same command resumes after any interruption.
    python p05_recertify.py --go --pilot      the same for ..\\P04\\pilot
Options: --workers N (default 7), --ram-gb G (default 7, all workers together),
         --budget S (seconds per pattern, default 300), --total-hours H (default 8;
         the budget is lowered automatically so that the projection fits).
Test options (sandbox): --targets FILE --base FILE --out DIR [--controls-smoke]
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, collections, subprocess, gzip, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p05_util as U

BUDGET_DEFAULT = 300.0          # seconds per target (all methods together)
HARD_EXTRA = 120.0              # the pool kills a worker at budget + this
TOTAL_HOURS_DEFAULT = 8.0       # projected total (worst case: every target uses its full budget) must fit
MIN_BUDGET = 30.0
PROGRESS_EVERY = 120.0


class Fatal(Exception):
    pass


# ---------------------------------------------------------------------------
# inputs
# ---------------------------------------------------------------------------

def read_status6(path):
    """Only the columns used here, one small dict per row would be ~1 GB for 537,230 rows."""
    out = []
    hdr = None
    with open(path, "rb") as f:
        for raw in f:
            l = raw.decode("ascii").rstrip("\r\n")
            if not l:
                continue
            fl = l.split("\t")
            if hdr is None:
                hdr = fl
                ip, il, ie = hdr.index("pattern"), hdr.index("label"), hdr.index("E1_over_Q")
                continue
            out.append({"pattern": fl[ip], "label": sys.intern(fl[il]), "E1_over_Q": sys.intern(fl[ie])})
    return out


def load_p04(p04, chk):
    """Targets (UNDECIDED; those where E1 found a constant first) and the base list L6,
    after checking content hashes against summary6.json."""
    sm = os.path.join(p04, "summary6.json")
    st = os.path.join(p04, "status6.tsv")
    l6 = os.path.join(p04, "L6.txt")
    for f in (sm, st, l6):
        if not os.path.exists(f):
            raise Fatal("%s not found -- has the level-6 run finished?" % f)
    S = json.load(open(sm, encoding="ascii"))
    for name, path, key in (("status6.tsv", st, "status6_content_sha256"), ("L6.txt", l6, "L6_content_sha256")):
        h = U.content_hash(path)
        if not chk.check(h == S.get(key), "%s content SHA-256 %s %s summary6.json" % (name, h, "=" if h == S.get(key) else "!=")):
            raise Fatal("%s does not match summary6.json" % name)
    rows = read_status6(st)
    L6 = U.read_list(l6)
    kept = sorted(r["pattern"] for r in rows if r["label"] != "KILL_CERT")
    if not chk.check(kept == L6, "L6.txt = the patterns of status6.tsv not labelled KILL_CERT (%d)" % len(L6)):
        raise Fatal("status6.tsv and L6.txt disagree")
    e1 = sorted(r["pattern"] for r in rows if r["label"] == "UNDECIDED" and r["E1_over_Q"] == "kill")
    oth = sorted(r["pattern"] for r in rows if r["label"] == "UNDECIDED" and r["E1_over_Q"] != "kill")
    print("  UNDECIDED in status6.tsv: %d (E1 over Q found a constant: %d; others: %d)" % (len(e1) + len(oth), len(e1), len(oth)))
    return e1 + oth, {p: ("UNDECIDED_E1_CONST" if p in set(e1) else "UNDECIDED") for p in e1 + oth}, L6, {
        "summary6": sm, "summary6_content_sha256": U.content_hash(sm), "L6_path": l6,
        "L6_content_sha256": U.content_hash(l6), "status6_content_sha256": U.content_hash(st), "mode": S.get("mode")}


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="P05 T2: recertify UNDECIDED level-6 patterns")
    ap.add_argument("--go", action="store_true", help="run (or resume) on ..\\P04 -- only after GO")
    ap.add_argument("--pilot", action="store_true", help="use ..\\P04\\pilot")
    ap.add_argument("--p04dir", default=None)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--selftest", action="store_true", help="tiny in-process test (1 process, ~1 min)")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--budget", type=float, default=BUDGET_DEFAULT)
    ap.add_argument("--total-hours", type=float, default=TOTAL_HOURS_DEFAULT)
    ap.add_argument("--targets", default=None, help="test: file with target patterns")
    ap.add_argument("--base", default=None, help="test: the kept list the targets come from")
    ap.add_argument("--controls", default=None, help="controls6.txt (default ..\\P03\\controls6.txt)")
    ap.add_argument("--controls-smoke", action="store_true", help="test: every certificate is a FATAL error")
    ap.add_argument("--out", default=None)
    ap.add_argument("--methods", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--method-cap", type=float, default=None, help=argparse.SUPPRESS)      # test: seconds per method
    ap.add_argument("--no-stop-proper", action="store_true", help=argparse.SUPPRESS)      # test: try every method
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    out = os.path.abspath(a.out or os.path.join(HERE, "recert6_pilot" if a.pilot else "recert6"))
    if a.status:
        return status(out)
    if not (a.go or a.targets):
        print(__doc__)
        print("Nothing started.  Use --selftest, --status, or --go (only after the orchestrator says GO).")
        return 0
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, "p05_recertify.log"))
    U.env_record("p05_recertify.py  (Erdos #132, worker prompt P05, task T2)")
    U.set_low_priority()
    chk = U.Checks()
    try:
        bad = U.check_p03_copies()
        if bad:
            raise Fatal("these P03 files in P05 are not the unchanged P03 copies: %s" % bad)
        chk.check(True, "p03_core.py and p03_cert_check.py are the unchanged P03 files (content hashes)")
        res = run(a, out, chk)
    except Fatal as e:
        chk.check(False, str(e))
    except KeyboardInterrupt:
        print("\n  interrupted -- run the same command again to continue")
        print("RESULT: FAIL interrupted")
        return 130
    print(chk.result_line())
    return 0 if not chk.fails else 1


def run(a, out, chk):
    import p05_engine as E
    C = E.C
    print("\n" + "=" * 72)
    print("INPUT")
    print("=" * 72)
    ctrl_path = a.controls or os.path.join(HERE, "..", "P03", "controls6.txt")
    controls = set(U.read_list(ctrl_path)) if os.path.exists(ctrl_path) else set()
    print("  controls6.txt: %d patterns%s" % (len(controls), "" if controls else " (NOT FOUND: the control check is skipped)"))
    if controls:
        chk.check(U.content_hash(ctrl_path) == U.CONTROLS6_CONTENT_SHA256, "controls6.txt content hash")
    if a.targets:
        targets = U.read_list(a.targets)
        base = U.read_list(a.base) if a.base else sorted(set(targets))
        why = {p: "TEST" for p in targets}
        src = {"targets_file": os.path.abspath(a.targets), "L6_path": os.path.abspath(a.base) if a.base else None,
               "L6_content_sha256": U.list_hash(base), "mode": "test"}
        print("  TEST MODE: %d targets from %s" % (len(targets), a.targets))
    else:
        p04 = os.path.abspath(a.p04dir or os.path.join(HERE, "..", "P04", "pilot" if a.pilot else ""))
        print("  P04 folder (read only): %s" % p04)
        targets, why, base, src = load_p04(p04, chk)
    bset = set(base)
    if not chk.check(all(p in bset for p in targets), "every target is in the base list (a kept pattern)"):
        raise Fatal("targets outside the base list")
    cfgp = os.path.join(out, "config.json")
    cfg = {"targets": targets, "why": why, "source": src, "controls_path": os.path.abspath(ctrl_path),
           "method_cap": a.method_cap, "stop_if_proper": not a.no_stop_proper,
           "controls_smoke": bool(a.controls_smoke), "base_count": len(base),
           "targets_content_sha256": U.list_hash(targets)}
    if os.path.exists(cfgp):
        old = json.load(open(cfgp, encoding="ascii"))
        if old.get("targets_content_sha256") != cfg["targets_content_sha256"] or \
           old["source"].get("L6_content_sha256") != src.get("L6_content_sha256"):
            raise Fatal("this folder holds a run on OTHER inputs (%s); use another --out folder" % cfgp)
        cfg["budget"] = old["budget"]
        print("  resuming: config.json found (budget %.0f s per pattern)" % cfg["budget"])
    else:
        W = max(1, a.workers)
        n = max(1, len(targets))
        B = min(a.budget, a.total_hours * 3600.0 * W / n - 15.0)
        B = max(MIN_BUDGET, B)
        cfg["budget"] = B
        cfg["workers"] = W
        cfg["base_list"] = None
        U.atomic_write_json(cfgp, cfg)
        if not a.targets:
            U.write_list(os.path.join(out, "base_L6.txt"), base)
    # the base list is stored so that the independent verifier can rebuild L6_v2 from it
    if not os.path.exists(os.path.join(out, "base_L6.txt")):
        U.write_list(os.path.join(out, "base_L6.txt"), base)
    if not chk.check(U.content_hash(os.path.join(out, "base_L6.txt")) == src.get("L6_content_sha256"),
                     "base_L6.txt in the output folder = the input L6 (content hash)"):
        raise Fatal("base list changed")
    B = cfg["budget"]
    W = max(1, a.workers)
    n = len(targets)
    print("  targets: %d   budget %.0f s per pattern (hard limit %.0f s), %d workers" % (n, B, B + HARD_EXTRA, W))
    print("  projection (every target using its full budget): %s wall  (rule: <= %.0f h)"
          % (U.fmt_h(n * (B + 15.0) / W), a.total_hours))
    print("  methods, in this order: %s" % ", ".join(E.METHOD_NAMES))

    # ---------------- engine stage (resumable) ----------------
    print("\n" + "=" * 72)
    print("ENGINE STAGE (certificates are searched in worker processes)")
    print("=" * 72)
    jp = os.path.join(out, "journal.jsonl")
    certdir = os.path.join(out, "certs")
    os.makedirs(certdir, exist_ok=True)
    done = read_journal(jp, certdir)
    todo = [p for p in targets if p not in done]
    print("  already done: %d of %d" % (n - len(todo), n))
    methods = a.methods.split(",") if a.methods else None
    kwx = {"methods": methods, "method_cap": a.method_cap, "stop_if_proper": not a.no_stop_proper}

    def engine_round(todo, W, retried):
        C.set_memory_budget(a.ram_gb * 1024.0, W)
        jf = open(jp, "ab")
        t0 = time.time()
        stats = collections.Counter()

        def on_result(tid, res):
            gz = res.pop("cert_gz", None)
            st = res.get("status")
            res["retried"] = retried
            if st in ("cert_ok", "cert_rejected", "cert_unchecked") and gz is not None:
                U.atomic_write_bytes(os.path.join(certdir, tid + ".json.gz"), gz)
                res["cert_file"] = tid + ".json.gz"
            if st == "cert_rejected":
                print("  [RED FLAG] the checker REJECTED the certificate found for %s: %s" % (tid, res.get("check_msg")))
            if st == "cert_ok" and tid in controls:
                raise Fatal("POSITIVE CONTROL %s got a verified certificate -- checker or formulation bug; stop and report" % tid)
            if st == "cert_ok" and a.controls_smoke:
                raise Fatal("controls smoke test: %s got a verified certificate -- this must never happen" % tid)
            keep = {k: v for k, v in res.items() if k not in ("peak_mb", "rss_start_mb", "rss_end_mb", "pid", "recycle")}
            jf.write((json.dumps({"p": tid, "r": keep}, separators=(",", ":"), sort_keys=True) + "\n").encode("ascii"))
            jf.flush()
            try:
                os.fsync(jf.fileno())
            except Exception:
                pass
            done[tid] = keep
            stats[st] += 1
            print("  %s  %-14s %-22s %7.1f s%s" % (tid, st, res.get("method", "-"), float(res.get("t", res.get("wall", 0)) or 0),
                                                  ("  cert %d bytes, %s steps" % (res.get("cert_bytes", 0), res.get("cert_steps")))
                                                  if res.get("cert_bytes") else ""))
            sys.stdout.flush()

        def progress():
            el = time.time() - t0
            print("  [%s] %d / %d done this session %s; elapsed %s" % (time.strftime("%H:%M"), sum(stats.values()), len(todo),
                                                                       dict(stats), U.fmt_h(el)))
            sys.stdout.flush()

        tasks = [(p, "p05_recert", dict(kwx, pstr=p, budget=B), B + HARD_EXTRA) for p in todo]
        pool = E.Pool5(min(W, len(tasks)), HERE)
        try:
            pool.run(tasks, on_result, progress_every=PROGRESS_EVERY, progress_fn=progress)
        finally:
            pool.terminate_all()
            jf.close()
        print("  round finished in %s: %s (killed workers %d, largest worker memory %.0f MB)"
              % (U.fmt_h(time.time() - t0), dict(stats), pool.restarts, pool.mem_max))

    if todo:
        engine_round(todo, W, False)
    # one retry round, with fewer workers (so each has more memory), for targets that hit a memory cap or were
    # stopped by the pool (hard memory limit, hard timeout, worker error)
    def needs_retry(d):
        if d.get("retried"):
            return False
        if d.get("status") in ("hard_mem", "hard_timeout", "error"):
            return True
        return d.get("status") == "undecided" and any(t.get("status") == "cap_mem" for t in d.get("tried", []))
    again = [p for p in targets if needs_retry(done[p])]
    if again:
        W2 = max(1, W // 3)
        print("\n  RETRY ROUND: %d targets hit a memory cap or were stopped by the pool; again with %d workers"
              " (%.1f GB each)" % (len(again), W2, a.ram_gb / W2))
        engine_round(again, W2, True)

    # ---------------- own lists ----------------
    print("\n" + "=" * 72)
    print("LISTS (this script's own result; the independent re-check must reproduce them)")
    print("=" * 72)
    ok_kills = sorted(p for p in targets if done[p].get("status") == "cert_ok")
    rejected = sorted(p for p in targets if done[p].get("status") == "cert_rejected")
    kset = set(ok_kills)
    L6v2 = [p for p in base if p not in kset]
    hk = U.write_list(os.path.join(out, "kills6_add.txt"), ok_kills)
    hl = U.write_list(os.path.join(out, "L6_v2.txt"), L6v2)
    print("  kills6_add.txt: %d patterns   content SHA-256 %s" % (len(ok_kills), hk))
    print("  L6_v2.txt     : %d patterns   content SHA-256 %s   (= %d - %d)" % (len(L6v2), hl, len(base), len(ok_kills)))
    chk.check(not rejected, "no certificate was rejected by the checker (%d rejected)" % len(rejected))
    chk.check(not (kset & controls), "no control among the new kills")

    # ---------------- independent re-check (separate program) ----------------
    print("\n" + "=" * 72)
    print("INDEPENDENT RE-CHECK: p05_verify_recert.py (separate program; its own log in %s)" % out)
    print("=" * 72)
    cmd = [sys.executable, os.path.join(HERE, "p05_verify_recert.py"), "--dir", out, "--workers", str(W)]
    print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
    sys.stdout.flush()
    r = subprocess.run(cmd)
    vp = os.path.join(out, "verify_recert_summary.json")
    if not os.path.exists(vp):
        raise Fatal("p05_verify_recert.py did not finish (exit code %s)" % r.returncode)
    v = json.load(open(vp, encoding="ascii"))
    print("  p05_verify_recert.py: %s ; verified kills %d ; certificates failing %d" % (v.get("result"), v.get("n_verified", -1), v.get("n_failed", -1)))
    chk.check(v.get("result") == "PASS", "the independent re-check passed")
    chk.check(v.get("kills_add_content_sha256") == hk, "kills6_add.txt: re-check content hash %s = this script's" % v.get("kills_add_content_sha256"))
    chk.check(v.get("L6_v2_content_sha256") == hl, "L6_v2.txt     : re-check content hash %s = this script's" % v.get("L6_v2_content_sha256"))
    verified = set(v.get("verified", []))

    # ---------------- recert6.tsv ----------------
    hdr = ["pattern", "colours", "target_kind", "result", "method", "time_s", "cert_bytes", "cert_gz_bytes", "cert_steps",
           "worker_check", "verified", "methods_tried"]
    lines = ["\t".join(hdr)]
    for p in targets:
        d = done[p]
        tried = ";".join("%s:%s:%.1f" % (t.get("method"), t.get("status"), float(t.get("t", 0))) for t in d.get("tried", []))
        lines.append("\t".join(str(x) for x in (
            p, int(max(p)) + 1, why.get(p, "-"), d.get("status"), d.get("method", "-"), "%.3f" % float(d.get("t", d.get("wall", 0)) or 0),
            d.get("cert_bytes", "-"), d.get("cert_gz_bytes", "-"), d.get("cert_steps", "-") if d.get("cert_steps") is not None else "-",
            "yes" if d.get("cert_ok") else ("no" if "cert_ok" in d else "-"), "yes" if p in verified else "no", tried or "-")))
    U.atomic_write_bytes(os.path.join(out, "recert6.tsv"), ("\n".join(lines) + "\n").encode("ascii"))
    print("  recert6.tsv written: %d lines + header, %s" % (len(targets), U.hash_line(os.path.join(out, "recert6.tsv"))))

    cnt = collections.Counter(done[p].get("status") for p in targets)
    meth = collections.Counter(done[p].get("method") for p in targets if done[p].get("status") == "cert_ok")
    ts = sorted(float(done[p].get("t", 0) or 0) for p in ok_kills)
    print("\n  SUMMARY: %d targets -> %d newly verified kills, %d still undecided" % (n, len(ok_kills), n - len(ok_kills)))
    print("    outcomes: %s" % dict(cnt))
    print("    by method: %s" % dict(meth))
    if ts:
        print("    time per new kill: median %.1f s, max %.1f s" % (ts[len(ts) // 2], ts[-1]))
    print("    L6_v2: %d (was %d)" % (len(L6v2), len(base)))
    summ = {"targets": n, "new_kills": len(ok_kills), "outcomes": dict(cnt), "by_method": dict(meth),
            "kills_add_content_sha256": hk, "L6_v2_content_sha256": hl, "n_L6_v2": len(L6v2), "n_base": len(base),
            "budget_s": B, "verify": {k: v.get(k) for k in ("result", "n_verified", "n_failed")},
            "source": src, "code_sha256": U.code_hashes(), "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
    U.atomic_write_json(os.path.join(out, "recert6_summary.json"), summ)
    return summ


def read_journal(jp, certdir):
    """Finished targets.  A target whose certificate file is missing or damaged is done again."""
    done = {}
    if not os.path.exists(jp):
        return done
    with open(jp, "rb") as f:
        data = f.read()
    cut = data.rfind(b"\n") + 1
    if cut < len(data):
        with open(jp, "r+b") as f:
            f.truncate(cut)
        data = data[:cut]
    for line in data.split(b"\n"):
        if not line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        r = o["r"]
        if r.get("cert_file"):
            fp = os.path.join(certdir, r["cert_file"])
            try:
                raw = gzip.decompress(open(fp, "rb").read())
                good = raw.endswith(b"\n") and hashlib.sha256(raw[:-1]).hexdigest() == r.get("cert_sha256")
            except Exception:
                good = False
            if not good:
                continue
        done[o["p"]] = r
    return done


def status(out):
    cfgp = os.path.join(out, "config.json")
    if not os.path.exists(cfgp):
        print("no run in %s" % out)
        return 0
    cfg = json.load(open(cfgp, encoding="ascii"))
    done = read_journal(os.path.join(out, "journal.jsonl"), os.path.join(out, "certs"))
    c = collections.Counter(r.get("status") for r in done.values())
    print("recertification run in %s: %d of %d targets done %s; budget %.0f s per target"
          % (out, len(done), len(cfg["targets"]), dict(c), cfg["budget"]))
    if os.path.exists(os.path.join(out, "recert6_summary.json")):
        print("finished: %s" % json.load(open(os.path.join(out, "recert6_summary.json")))["finished"])
    return 0


def selftest():
    """Tiny in-process test (1 process, low priority, about a minute): the known
    UNDECIDED pattern 001023114523115 with the first method, and the checker."""
    U.set_low_priority()
    logp = os.path.join(HERE, "p05_recertify_selftest.log")
    U.start_log(logp)
    U.env_record("p05_recertify.py --selftest  (Erdos #132, P05 T2)", with_packages=False)
    chk = U.Checks()
    bad = U.check_p03_copies()
    chk.check(not bad, "p03_core.py and p03_cert_check.py are the unchanged P03 files")
    import p05_engine as E
    import p03_cert_check as K
    p = "001023114523115"
    t0 = time.perf_counter()
    r = E.task_p05_recert(p, budget=180.0, methods=["replay-normal-RAB"])
    t = time.perf_counter() - t0
    print("  %s: %s by %s in %.1f s (certificate %s bytes, %s steps)" % (p, r["status"], r.get("method"), t,
                                                                         r.get("cert_bytes"), r.get("cert_steps")))
    chk.check(r["status"] == "cert_ok", "the known UNDECIDED pattern gets a certificate that the checker accepts")
    if r.get("cert_gz"):
        txt = gzip.decompress(r["cert_gz"]).decode("ascii").rstrip("\n")
        obj = json.loads(txt)
        obj["pattern"] = "000001010203435"         # an exact planar control with 6 colours
        ok, msg = K.verify_certificate_obj(obj) if obj.get("format") != "chain" else K.verify_chain_obj(obj)
        chk.check(not ok, "the same certificate attached to the control 000001010203435 is rejected (%s)" % msg)
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
