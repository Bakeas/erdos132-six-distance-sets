# -*- coding: utf-8 -*-
"""
p06_recertify.py   (Erdos #132, worker prompt P06a, tasks T0(b), T0(c) and T3)
                   --  survivor upgrade and recertification of the kept patterns of level 6 or 7

AI-generated (Claude, Anthropic), 30 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
It takes a list of KEPT patterns (level 6: ..\\P05\\recert6\\L6_v2.txt; level 7:
L7.txt of the level-7 run) and their labels, and works in two stages.

Stage 1 -- SURVIVOR UPGRADE.  For every kept pattern whose survival is only
heuristic (SURV_3PRIMES, or UNDECIDED without an E1 constant -- at level 6 these
are the 208 SURV_3PRIMES and the 8 "modp_proper" patterns), it runs python-flint's
own Buchberger over Q (E1, as in P04 pass 4b) with a longer time limit (180 s,
lowered automatically so that the stage fits 1.5 h).
  * a complete basis WITHOUT a constant  -> the label becomes SURV_PROVED_Q;
  * a constant (1 in the ideal)          -> NOT a kill: the pattern becomes a
                                            target of stage 2 (it needs a certificate);
  * a time or memory stop                -> the label stays as it was.
Stage 2 -- CERTIFICATES.  For every UNDECIDED pattern where E1 found a constant
(and, at level 7, every other UNDECIDED pattern), it searches a certificate with
several methods, EACH AS ITS OWN WORKER TASK with its own time limit (so one slow
method cannot block the others): trace-guided replay over Q with the small
Rabinowitsch sub-product first (RABQ), other primes, the sugar strategy, the full
product, and direct Buchberger over Q.
A pattern is killed ONLY if its certificate is accepted by the pure checker
p03_cert_check.py, first in the worker and then again by p06_verify_recert.py, a
SEPARATE program that uses only the checker and the standard library.  Keeping a
pattern is always sound.

Commands (Anaconda Prompt, env c7, in the P06 folder):
    python p06_recertify.py --selftest          about 2 minutes, 1 process: certifies 001023145143223 with
                                                the first method and checks it (writes nothing else)
    python p06_recertify.py --level 6 --go      T0(c) + T0(b): level 6, output in recert6b\\
    python p06_recertify.py --level 7 --go      T3: level 7 (only after the orchestrator accepted the level-7 run),
                                                output in recert7\\
    python p06_recertify.py --level 6 --status  progress (read-only); the same with --level 7
The same --go command resumes after any interruption.
Options: --workers N (stage 1, default 7), --cert-workers N (stage 2; default 2 at level 6, 7 at level 7),
         --ram-gb G (default 7, all workers together), --budget S (stage 2, seconds per pattern;
         default 3600 at level 6, 300 at level 7), --e1-cap S (default 180), --e1-hours H (default 1.5).
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, collections, subprocess, gzip, hashlib, random

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06_util as U
from p06_util import Fatal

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


def load_level6(chk):
    """Level 6: base L6_v2 and the current labels, from ..\\P04 and ..\\P05\\recert6 (content hashes checked)."""
    p04 = os.path.abspath(os.path.join(HERE, "..", "P04"))
    r6 = os.path.abspath(os.path.join(HERE, "..", "P05", "recert6"))
    files = {"L6_v2.txt": (os.path.join(r6, "L6_v2.txt"), U.L6_V2_SHA),
             "kills6_add.txt": (os.path.join(r6, "kills6_add.txt"), U.KILLS6_ADD_SHA),
             "recert6.tsv": (os.path.join(r6, "recert6.tsv"), U.RECERT6_TSV_SHA),
             "status6.tsv": (os.path.join(p04, "status6.tsv"), U.STATUS6_SHA),
             "L6.txt": (os.path.join(p04, "L6.txt"), U.L6_SHA)}
    for name, (path, want) in files.items():
        if not os.path.exists(path):
            raise Fatal("%s not found at %s" % (name, path))
        h = U.content_hash(path)
        if not chk.check(h == want, "%s content SHA-256 %s %s the accepted value" % (name, h, "=" if h == want else "!=")):
            raise Fatal("%s is not the accepted file" % name)
    base = U.read_list(files["L6_v2.txt"][0])
    L6 = U.read_list(files["L6.txt"][0])
    k6a = set(U.read_list(files["kills6_add.txt"][0]))
    if not chk.check(base == [p for p in L6 if p not in k6a], "L6_v2 = L6 minus kills6_add (%d = %d - %d)" % (len(base), len(L6), len(k6a))):
        raise Fatal("L6_v2 is not L6 minus kills6_add")
    st = tsv_columns(files["status6.tsv"][0], ("label", "E1_over_Q"))
    hdr, rows = U.read_tsv(files["recert6.tsv"][0])
    rc = {r[0]: dict(zip(hdr, r)) for r in rows}
    labels, src, e1const, tried = {}, {}, set(), set()
    for p in base:
        lab = st[p]["label"]
        e1 = st[p]["E1_over_Q"]
        if lab == "SURV_PROVED_Q":
            labels[p], src[p] = lab, "P04 pass 4b: E1 complete basis without a constant (30 s cap)"
        elif lab == "SURV_3PRIMES":
            labels[p], src[p] = lab, "P04 pass 4: proper ideal mod 3 primes; E1 timeout (30 s)"
        elif lab == "UNDECIDED":
            r = rc.get(p, {})
            res = r.get("result", "-")
            labels[p] = "UNDECIDED"
            if e1 == "kill":
                e1const.add(p)
                src[p] = "P04: E1 found a constant; P05 T2: no certificate (%s)" % res
            elif res == "modp_proper":
                src[p] = "P05 T2: modp_proper (complete basis mod 2^61-1 without a constant; heuristic)"
            else:
                src[p] = "P04: undecided; P05 T2: %s" % res
            if p in rc:
                tried.add(p)
        else:
            raise Fatal("unexpected label %s for kept pattern %s" % (lab, p))
    ctrl = os.path.abspath(os.path.join(HERE, "..", "P03", "controls6.txt"))
    info = {"level": 6, "base_name": "L6_v2.txt", "base_path": files["L6_v2.txt"][0], "base_content_sha256": U.L6_V2_SHA,
            "base_hash_source": "accepted value (orchestrator, 30 Nov 2026); also ..\\P05\\recert6\\L6_v2.txt.content.sha256",
            "inputs": {k: v[1] for k, v in files.items()}, "controls_path": ctrl, "controls_sha256": U.CONTROLS6_SHA}
    return base, labels, src, e1const, tried, info


def load_level7(chk, rank_dir, allow_pilot=False):
    """Level 7: base L7.txt and labels from the level-7 run (content hashes checked against summary7.json)."""
    sm = os.path.join(rank_dir, "summary7.json")
    if not os.path.exists(sm):
        raise Fatal("%s not found -- has the level-7 run finished?" % sm)
    S = json.load(open(sm, encoding="ascii"))
    if S.get("mode") != "full" and not allow_pilot:
        chk.check(False, "summary7.json is from a %s run, not the full run" % S.get("mode"))
        raise Fatal("T3 needs the FULL level-7 run")
    files = {"L7.txt": (os.path.join(rank_dir, "L7.txt"), S["L7_content_sha256"]),
             "status7.tsv": (os.path.join(rank_dir, "status7.tsv"), S["status7_content_sha256"]),
             "kills7.txt.gz": (os.path.join(rank_dir, "kills7.txt.gz"), S["kills_content_sha256"])}
    for name, (path, want) in files.items():
        h = U.content_hash(path)
        if not chk.check(h == want, "%s content SHA-256 %s %s summary7.json" % (name, h, "=" if h == want else "!=")):
            raise Fatal("%s does not match summary7.json" % name)
    base = U.read_list(files["L7.txt"][0])
    st = tsv_columns(files["status7.tsv"][0], ("label", "E1_over_Q"))
    labels, src, e1const = {}, {}, set()
    for p in base:
        lab, e1 = st[p]["label"], st[p]["E1_over_Q"]
        labels[p] = lab
        if lab == "SURV_PROVED_Q":
            src[p] = "P06 level-7 run, pass 4b: E1 complete basis without a constant"
        elif lab == "SURV_3PRIMES":
            src[p] = "P06 level-7 run, pass 4: proper ideal mod 3 primes; E1 timeout"
        elif lab == "UNDECIDED":
            if e1 == "kill":
                e1const.add(p)
                src[p] = "P06 level-7 run: E1 found a constant, no certificate"
            else:
                src[p] = "P06 level-7 run: undecided (E1 %s)" % e1
        else:
            raise Fatal("unexpected label %s for kept pattern %s" % (lab, p))
    ctrl = os.path.abspath(os.path.join(HERE, "..", "P05", "controls7.txt"))
    info = {"level": 7, "base_name": "L7.txt", "base_path": files["L7.txt"][0], "base_content_sha256": S["L7_content_sha256"],
            "base_hash_source": "summary7.json", "summary_path": sm, "inputs": {k: v[1] for k, v in files.items()},
            "controls_path": ctrl, "controls_sha256": U.CONTROLS7_SHA,
            "all_kills7": U.read_list(files["kills7.txt.gz"][0])}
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

def out_names(level):
    if level == 6:
        return {"dir": "recert6b", "kills": "kills6_add_b.txt", "newlist": "L6_v3.txt", "labels": "L6_v3_labels.tsv",
                "tsv": "recert6b.tsv", "upg": "upgrade6b.tsv", "summary": "recert6b_summary.json", "log": "p06_recertify6.log"}
    return {"dir": "recert7", "kills": "kills7_add.txt", "newlist": "L7_v2.txt", "labels": "L7_v2_labels.tsv",
            "tsv": "recert7.tsv", "upg": "upgrade7.tsv", "summary": "recert7_summary.json", "log": "p06_recertify7.log"}


def main():
    ap = argparse.ArgumentParser(description="P06: survivor upgrade + recertification (level 6 or 7)")
    ap.add_argument("--level", type=int, choices=(6, 7))
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--selftest", action="store_true")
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
    if a.selftest:
        return selftest()
    if a.level is None:
        print(__doc__)
        print("Nothing started.  Use --selftest, or --level 6|7 with --go or --status.")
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
    U.env_record("p06_recertify.py --level %d  (Erdos #132, worker prompt P06a, %s)"
                 % (a.level, "T0(c) + T0(b)" if a.level == 6 else "T3"))
    U.set_low_priority()
    chk = U.Checks()
    code = 1
    try:
        bad = U.check_copies()
        if bad:
            raise Fatal("these files in P06 are not the unchanged copies: %s" % bad)
        chk.check(True, "p03_core.py, p03_cert_check.py and p05_engine.py are the unchanged P03/P05 files (content hashes)")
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
    if level == 6:
        base, labels, src, e1const, tried, info = load_level6(chk)
    else:
        rank_dir = os.path.abspath(a.rank_dir or HERE)
        if a.allow_pilot_base:
            print("  TEST: level 7 on a PILOT run folder (sandbox only)")
        base, labels, src, e1const, tried, info = load_level7(chk, rank_dir, a.allow_pilot_base)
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
    Wc = max(1, a.cert_workers or (2 if level == 6 else W))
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
            src[p] = "P06 %s stage 1: E1 complete basis without a constant (cap %.0f s); before: %s" % (
                "T0(c)" if level == 6 else "T3", cap, src[p])
        elif s == "kill":
            newconst.append(p)
            e1const.add(p)
            src[p] = "P06 stage 1: E1 found a constant (no certificate yet); before: %s" % src[p]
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
    budget0 = a.budget or (3600.0 if level == 6 else 300.0)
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
    print("INDEPENDENT RE-CHECK: p06_verify_recert.py (separate program; its own log in %s)" % out)
    print("=" * 72)
    cmd = [sys.executable, os.path.join(HERE, "p06_verify_recert.py"), "--dir", out, "--workers", str(max(W, Wc))]
    print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
    sys.stdout.flush()
    r = subprocess.run(cmd)
    vp = os.path.join(out, "verify_recert_summary.json")
    if not os.path.exists(vp):
        raise Fatal("p06_verify_recert.py did not finish (exit code %s)" % r.returncode)
    v = json.load(open(vp, encoding="ascii"))
    print("  p06_verify_recert.py: %s ; verified kills %s ; certificates failing %s" % (v.get("result"), v.get("n_verified"), v.get("n_failed")))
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
    print("    |%s| = %d   (SzO Table 9, level %d: %d; difference %+d)" % (nm["newlist"], len(newlist), level, U.SZO_L[level],
                                                                          len(newlist) - U.SZO_L[level]))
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
    if level == 7:
        summ["comparison"] = comparison7(out, newlist, labels, info, kills, chk)
    U.atomic_write_json(os.path.join(out, nm["summary"]), summ)
    for f in redflags[:20]:
        print("  [RED FLAG] " + f)
    chk.check(not redflags, "no red flags (%d)" % len(redflags))
    return summ


def comparison7(out, L7v2, labels, info, kills_add, chk):
    """T3: the comparison with SzO's 4,667, the HARD6-restricted count, and the seeded sample of kills."""
    print("\n" + "=" * 72)
    print("T3  COMPARISON WITH SZO TABLE 9 (level 7: '#CGM up to (5)' = 4,667) -- numbers only, not interpreted")
    print("=" * 72)
    lc = collections.Counter(labels[p] for p in L7v2)
    orb = U.orbit(U.HARD6)
    l6v3 = os.path.abspath(os.path.join(HERE, "recert6b", "L6_v3.txt"))
    hard_in_l6 = os.path.exists(l6v3) and U.HARD6 in set(U.read_list(l6v3))
    restr = [p for p in L7v2 if not U.has_subpattern(p, orb, 6)]
    decided = lc.get("SURV_PROVED_Q", 0)
    print("  |L7_v2| = %d   (4,667; difference %+d)" % (len(L7v2), len(L7v2) - 4667))
    print("  labels: %s" % dict(sorted(lc.items())))
    print("  fully decided in our sense (every kept pattern SURV_PROVED_Q): %s" % ("YES" if decided == len(L7v2) else
          "NO (%d patterns with a heuristic or undecided label remain)" % (len(L7v2) - decided)))
    print("  SURV_PROVED_Q rests on python-flint's Buchberger (no checkable survivor certificate): [GAP]")
    print("  %s is %s L6_v3; L7_v2 patterns without it as a 6-point sub-pattern: %d" % (U.HARD6, "IN" if hard_in_l6 else "NOT in", len(restr)))
    allk = sorted(set(info.get("all_kills7", [])) | set(kills_add))
    sample = sorted(random.Random(SAMPLE_SEED_L7).sample(allk, min(200, len(allk)))) if allk else []
    hs = U.write_list(os.path.join(out, "second_path_sample200_L7.txt"), sample)
    print("  seeded sample of %d level-7 kills (seed %d) for P07's second path: second_path_sample200_L7.txt (content SHA-256 %s)"
          % (len(sample), SAMPLE_SEED_L7, hs))
    txt = comparison_text(len(L7v2), lc)
    print(txt)
    md = ["# T3: level 7 after recertification (numbers only; not interpreted)", "",
          "- |L7_v2| = %d (SzO Table 9, '#CGM up to (5)', n = 7: 4,667; difference %+d)" % (len(L7v2), len(L7v2) - 4667),
          "- labels: %s" % dict(sorted(lc.items())),
          "- fully decided (every kept pattern SURV_PROVED_Q): %s; SURV_PROVED_Q rests on python-flint: [GAP]" % ("yes" if decided == len(L7v2) else "no"),
          "- %s in L6_v3: %s; L7_v2 patterns without it as a 6-point sub-pattern: %d" % (U.HARD6, hard_in_l6, len(restr)),
          "- seeded sample of %d level-7 kills (seed %d): second_path_sample200_L7.txt, content SHA-256 %s" % (len(sample), SAMPLE_SEED_L7, hs),
          txt]
    open(os.path.join(out, "comparison7.md"), "w", encoding="ascii", newline="\n").write("\n".join(md) + "\n")
    return {"n_L7_v2": len(L7v2), "szo": 4667, "labels": dict(lc), "n_without_hard6_sub": len(restr), "hard6_in_L6_v3": hard_in_l6,
            "sample_content_sha256": hs, "n_sample": len(sample)}


def comparison_text(n, lc):
    """The reading of P05_report.md section 6(b) ('What other outcomes would tell us'), as text."""
    full = lc.get("SURV_PROVED_Q", 0) == n
    lines = ["", "  How to read this (P05_report.md, T4(b), 'What other outcomes would tell us'); no claim is made:"]
    if not full:
        lines.append("  * Our L7_v2 is NOT fully decided (assumption A4 of T4(b) fails), so the T4(b) prediction does not apply yet;")
        lines.append("    first the remaining SURV_3PRIMES / UNDECIDED patterns must be decided.")
    if n == 4667:
        lines += ["  * |L7_v2| = 4,667: consistent with hypothesis (a') of T4(b) (SzO kept some unsolvable level-6 systems).",
                  "    Evidence, not proof: unsound kills of 6-point patterns with no solvable 7-point extension would stay hidden.",
                  "    Tests: |C8| from L7_v2 against 1,565 (P07); the second certificate path on the 200-kill sample (P07)."]
    elif n < 4667:
        lines += ["  * |L7_v2| < 4,667: either SzO also kept unsolvable systems at level 7, or we lost a solvable pattern",
                  "    (an unsound kill at level 6 or 7, or a generator gap).  Tests: the second certificate path (P07) on the",
                  "    seeded kill sample; the controls7 (none killed); exact solution points for SzO-type survivors."]
    else:
        lines += ["  * |L7_v2| > 4,667: we keep patterns SzO do not keep.  Possible reasons: SzO killed a solvable pattern; our",
                  "    SURV_PROVED_Q (python-flint) is wrong; the level-6 lists differ.  Test: exact solution points for the",
                  "    extra patterns (decisive), and checkable survivor certificates."]
    return "\n".join(lines)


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


def selftest():
    """1 process, low priority, about 2 minutes: 001023145143223 with the first method of the
    recertifier, the checker on the certificate, and the same certificate attached to a control."""
    U.set_low_priority()
    U.start_log(os.path.join(HERE, "p06_recertify_selftest.log"))
    U.env_record("p06_recertify.py --selftest  (Erdos #132, P06a)", with_packages=False)
    chk = U.Checks()
    bad = U.check_copies()
    chk.check(not bad, "p03_core.py, p03_cert_check.py, p05_engine.py are the unchanged copies")
    import p06_engine as E
    import p03_cert_check as K
    E.C.set_memory_budget(4096.0, 1)
    p = U.HARD6
    t0 = time.perf_counter()
    r = E.task_p06_method(p, "replay-normal-RABQ", 900.0)
    print("  %s: %s by %s in %.1f s (factors %s; certificate %s bytes, %s steps; mod p %.2f s, replay %.1f s, certificate %.1f s, check %.1f s)"
          % (p, r["status"], r.get("method"), time.perf_counter() - t0, r.get("factors"), r.get("cert_bytes"), r.get("cert_steps"),
             float(r.get("t_modp") or 0), float(r.get("t_replay") or 0), float(r.get("t_cert") or 0), float(r.get("t_check") or 0)))
    chk.check(r["status"] == "cert_ok", "the pattern gets a certificate that the checker accepts (selftest only: NOT a kill)")
    if r.get("cert_gz"):
        obj = json.loads(gzip.decompress(r["cert_gz"]).decode("ascii"))
        obj["pattern"] = "000001010203435"
        ok, msg = K.verify_chain_obj(obj)
        chk.check(not ok, "the same certificate attached to the control 000001010203435 is rejected (%s)" % msg[:60])
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
