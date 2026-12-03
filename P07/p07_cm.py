# -*- coding: utf-8 -*-
"""
p07_cm.py   (Erdos #132, worker prompt P07, task T3)  --  run the Cayley-Menger second path on the seeded samples

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
Targets (all of them were killed by our first path; inputs read at run time, hashes checked):
  L6S  the seeded level-6 sample of 200 kills   ..\\P05\\analysis6\\second_path_sample200.txt   (a7e30fe8...)
  L7S  the seeded level-7 sample of 200 kills   ..\\P06\\recert7\\second_path_sample200_L7.txt   (a9f1d9d7...)
  REC  the 76 recertified level-6 kills         ..\\P05\\recert6\\kills6_add.txt (75, cac7ac28...be10)
                                                 + 001023145143223 (..\\P06\\recert6b\\kills6_add_b.txt)
  CTL  a soundness smoke test: 40 seeded positive controls of level 6 and 40 of level 7
       (exact planar sets: they must NEVER get a certificate).
For each target, p07_cm_engine.certify() looks for a certificate in the Cayley-Menger
formulation (own system, own Buchberger, own replay; time cap per target).  All certificates
are then checked by p07_cm_check.py in a SEPARATE process (standard library only).
A target counts as "re-certified" only if that checker accepts its certificate.
For a target without a certificate the mod-p verdict is reported (1 in the ideal mod p or not).
RED FLAG (stop, RESULT: FAIL): a target with a complete basis WITHOUT a constant modulo two
primes in the CM formulation (the full Rabinowitsch product), or a control with a certificate.

Commands (Anaconda Prompt, env c7, in the P07 folder):
    python p07_cm.py --pilot         a seeded 10 % of every set + 10 controls, projection (about 5-10 min)
    python p07_cm.py --go            all targets (after the orchestrator's GO if the projection says > 2 h)
    python p07_cm.py --status        progress (read-only)
Options: --workers N (default 7), --cap S (seconds per target, default 90).
Outputs in P07\\cm\\ (pilot: cm_pilot\\).  Last line: RESULT: PASS / RESULT: FAIL <reason>.
"""

import sys, os, json, time, argparse, random, subprocess, hashlib, gzip

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)
import p07_util as U

CODE = ("p07_cm.py", "p07_cm_engine.py", "p07_cm_check.py", "p07_util.py")


def find_inputs(chk, test_dir=None):
    """The target lists, with their hashes checked."""
    T = {}
    if test_dir:                                       # sandbox testing only
        for name in ("L6S", "L7S", "REC"):
            f = os.path.join(test_dir, name + ".txt")
            if os.path.exists(f):
                T[name] = U.read_list(f)
                print("  TEST INPUT %s: %s (%d), content %s" % (name, f, len(T[name]), U.content_hash(f)))
        return T
    import glob
    cand = [U.p("..", "P05", "analysis6", "second_path_sample200.txt")] + sorted(glob.glob(U.p("..", "P05", "*", "second_path_sample200.txt")))
    f6 = next((f for f in cand if os.path.exists(f) and U.content_hash(f) == U.SAMPLE_L6_SHA), None)
    chk.check(f6 is not None, "level-6 sample: %s, content SHA-256 = a7e30fe8...b71d (prompt)" % (os.path.relpath(f6, HERE) if f6 else "NOT FOUND"))
    if f6:
        T["L6S"] = U.read_list(f6)
    f7 = U.p("..", "P06", "recert7", "second_path_sample200_L7.txt")
    ok7 = os.path.exists(f7) and U.content_hash(f7) == U.SAMPLE_L7_SHA
    chk.check(ok7, "level-7 sample: ..\\P06\\recert7\\second_path_sample200_L7.txt, content SHA-256 = a9f1d9d7...a312 (prompt)")
    if ok7:
        T["L7S"] = U.read_list(f7)
    fa = U.p("..", "P05", "recert6", "kills6_add.txt")
    ha = U.content_hash(fa) if os.path.exists(fa) else None
    okA = ha is not None and U.short_ok("kills6_add", ha)
    chk.check(okA, "recertified level-6 kills: ..\\P05\\recert6\\kills6_add.txt, content %s = cac7ac28...be10 (prompt)" % ha)
    fb = U.p("..", "P06", "recert6b", "kills6_add_b.txt")
    okB = os.path.exists(fb) and U.read_list(fb) == [U.HARD6_PATTERN]
    chk.check(okB, "..\\P06\\recert6b\\kills6_add_b.txt = [001023145143223] (prompt)")
    if okA:
        T["REC"] = U.read_list(fa) + ([U.HARD6_PATTERN] if okB else [])
    return T


def controls(seed, n_each):
    out = []
    rng = random.Random(seed)
    for f in (U.p("..", "P03", "controls6.txt"), U.p("..", "P05", "controls7.txt")):
        if os.path.exists(f):
            L = U.read_list(f)
            out += rng.sample(L, min(n_each, len(L)))
    return out


def _task(args):
    setname, p, cap = args
    import p07_cm_engine as M
    try:
        r = M.certify(p, cap=cap)
    except Exception as e:
        r = {"pattern": p, "status": "error", "why": repr(e)[:200], "t": 0.0}
    r["set"] = setname
    return r


def _low():
    U.set_low_priority()


def cm_tampers(o, control):
    """Tampered versions of a genuine cm-chain certificate; every one must be rejected."""
    import copy
    T = []
    n = 2
    while n * (n - 1) // 2 < len(o["pattern"]):
        n += 1
    st = o["steps"]
    mid = len(st) // 2

    def cl():
        return copy.deepcopy(o)
    a = cl()
    for t in range(mid, len(a["steps"])):
        if a["steps"][t][2] and a["steps"][t][2][0][1]:
            a["steps"][t][2][0][1][0][1] = str(int(a["steps"][t][2][0][1][0][1]) + 1)
            break
    T.append(("one coefficient in a middle step changed", a))
    a = cl(); a["steps"][mid][1] = str(int(a["steps"][mid][1]) * 3 + 1); T.append(("divisor of a middle step changed", a))
    a = cl(); a["steps"][-1][1] = "0"; T.append(("divisor 0 in the last step", a))
    a = cl(); a["gens"] += [["RAB"], ["RABQ", [["x", 1]]]]; T.append(("a second Rabinowitsch polynomial", a))
    a = cl(); a["gens"] = [g for g in a["gens"] if g[0] == "CM"] + [["RABQ", [["xx", 2, 1]]]]; T.append(("Rabinowitsch factor x2 - x1 (not allowed)", a))
    a = cl()
    for t in range(1, len(a["steps"])):
        refs = [term for term in a["steps"][t][2] if term[0][0] == "e"]
        if refs:
            refs[0][0][1] = t
            break
    T.append(("a step refers to itself", a))
    a = cl(); a["gens"][0][1] = a["gens"][0][1][:-1] + [n - 1]; T.append(("CM set containing the base point n-1", a))
    a = cl(); a["gens"][0][1] = a["gens"][0][1][:2]; T.append(("CM set of size 2 (not a 4-point determinant)", a))
    a = cl(); a["gens"][0][1] = list(reversed(a["gens"][0][1])); T.append(("CM set not increasing", a))
    a = cl(); a["pattern"] = o["pattern"][:-1] + "6"; T.append(("a colour that does not exist (character 6)", a))
    a = cl(); a["pattern"] = o["pattern"][:(n - 1) * (n - 2) // 2]; T.append(("the certificate for its own first n-1 points", a))
    if len(st) > 3:
        a = cl(); a["steps"] = a["steps"][:-3]; T.append(("the last 3 steps removed", a))
    a = cl(); a["gens"] = list(reversed(a["gens"])); T.append(("the generators reordered", a))
    a = cl(); a["steps"] = []; T.append(("no steps", a))
    a = cl(); a["format"] = "chain"; T.append(("format changed to the minor chain", a))
    if control:
        a = cl(); a["pattern"] = control; T.append(("the same certificate for a planar control %s" % control, a))
    return T


def run_selftest(C):
    """(1) the generator identity CM(S + b) = (-1)^(|S|+1) det C_S on seeded patterns (engine vs
    checker, two independent computations); (2) genuine CM certificates accepted and tampered
    ones rejected by p07_cm_check.py in a SEPARATE process."""
    import p07_cm_engine as M
    import p07_cm_check as K
    rng = random.Random(20261201)
    pats = []
    for f in (U.p("..", "P03", "controls6.txt"), U.p("..", "P05", "controls7.txt")):
        if os.path.exists(f):
            pats += rng.sample(U.read_list(f), 10)
    bad = tot = 0
    for p in pats:
        ctx, cms = M.cm_generators(p)
        P = K.Pattern(p)
        for S, q in cms:
            tot += 1
            mine = {e: int(c) for e, c in q.to_dict().items()}
            if mine != P.cm(list(S)):
                bad += 1
    C.check(bad == 0 and tot > 0, "generator identity: engine (-1)^(|S|+1) det C_S (Bareiss, flint) = checker's bordered "
                                  "Cayley-Menger determinant (Laplace, plain integers) for all %d sets S of %d seeded patterns" % (tot, len(pats)))
    ctl = {}
    for n, f in ((6, U.p("..", "P03", "controls6.txt")), (7, U.p("..", "P05", "controls7.txt"))):
        if os.path.exists(f):
            ctl[n] = U.read_list(f)
    targets = ["000001023435440", "001023114542313", "000001010231415341512"]   # level-6 sample, a recertified kill, level 7
    genuine, tampered = [], []
    for p in targets:
        r = M.certify(p, cap=120.0)
        if r.get("status") != "cert":
            C.check(False, "self-test target %s: no CM certificate (%s)" % (p, r.get("status")))
            continue
        o = json.loads(r["cert"])
        genuine.append((p, r["cert"]))
        n = 2
        while n * (n - 1) // 2 < len(p):
            n += 1
        k = max(int(c) for c in p) + 1
        control = next((c for c in ctl.get(n, []) if max(int(x) for x in c) + 1 == k), None)
        for what, a in cm_tampers(o, control):
            tampered.append((p, what, json.dumps(a, separators=(",", ":"))))
    d = U.p("cm_selftest")
    os.makedirs(d, exist_ok=True)
    verdicts = {}
    for name, items in (("genuine", [t for _, t in genuine]), ("tampered", [t for _, _, t in tampered])):
        b = os.path.join(d, name + ".jsonl.gz")
        with open(b, "wb") as fo:
            for t in items:
                fo.write(U.gz_bytes((t + "\n").encode("ascii")))
        res = subprocess.run([sys.executable, U.p("p07_cm_check.py"), b], capture_output=True, text=True)
        open(os.path.join(d, "p07_cm_check_%s.log" % name), "w", encoding="utf-8").write(res.stdout + res.stderr)
        verdicts[name] = [l.split()[1] == "OK" for l in res.stdout.splitlines() if len(l.split()) > 1 and l.split()[1] in ("OK", "REJECTED")]
    C.check(len(verdicts["genuine"]) == len(genuine) and all(verdicts["genuine"]),
            "%d genuine CM certificates (levels 6 and 7, with and without a Rabinowitsch polynomial) accepted by p07_cm_check.py (separate process)" % len(genuine))
    vt = verdicts["tampered"]
    C.check(len(vt) == len(tampered) and not any(vt), "%d tampered CM certificates all rejected" % len(tampered))
    for (p, what, _), ok in zip(tampered, vt):
        print("    %-15s %-62s %s" % (p, what[:62], "ACCEPTED (bad!)" if ok else "rejected"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--cap", type=float, default=90.0, help="seconds per target (L6S, L7S, controls)")
    ap.add_argument("--cap-rec", type=float, default=240.0, help="seconds per target for the 76 recertified (hardest) kills")
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--test-inputs", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--n-controls", type=int, default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = U.p(a.out) if a.out else U.p("cm_pilot" if a.pilot else "cm")
    if a.status:
        for d in ("cm_pilot", "cm"):
            jp = U.p(d, "journal.jsonl")
            if os.path.exists(jp):
                L = [json.loads(l) for l in open(jp, encoding="ascii") if l.strip().endswith("}")]
                import collections
                print("%s: %d targets done %s" % (d, len(L), dict(collections.Counter(r["status"] for r in L))))
        return 0
    if a.selftest:
        os.makedirs(U.p("cm_selftest"), exist_ok=True)
        U.start_log(os.path.join(U.p("cm_selftest"), "p07_cm_selftest.log"))
        U.env_record("p07_cm.py --selftest  (Erdos #132, P07 T3)", CODE)
        C = U.Checks()
        t = time.time()
        run_selftest(C)
        print("Total runtime %s" % U.fmt_h(time.time() - t))
        return U.finish(C)
    if not (a.pilot or a.go):
        ap.print_help()
        print("\nNothing started: give --pilot or --go.")
        return 0
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, "p07_cm.log"))
    U.env_record("p07_cm.py  (Erdos #132, P07 T3: the Cayley-Menger second path) mode %s" % ("pilot" if a.pilot else "go"), CODE)
    U.set_low_priority()
    C = U.Checks()
    T0 = time.time()
    tl = find_inputs(C, a.test_inputs)
    rng = random.Random(a.seed)
    jobs = []
    for name in ("REC", "L6S", "L7S"):
        L = tl.get(name, [])
        if a.pilot:
            L = rng.sample(L, max(1, len(L) // 10)) if L else []
        jobs += [(name, p) for p in L]
    ctl = controls(a.seed, a.n_controls if a.n_controls is not None else (5 if a.pilot else 40))
    jobs += [("CTL", p) for p in ctl]
    print("targets: %s; controls: %d; cap %.0f s per target (REC: %.0f s); %d workers"
          % (", ".join("%s %d" % (k, sum(1 for j in jobs if j[0] == k)) for k in ("REC", "L6S", "L7S")), len(ctl), a.cap, a.cap_rec, a.workers))
    jp = os.path.join(out, "journal.jsonl")
    done = {}
    if os.path.exists(jp):
        for line in open(jp, encoding="ascii"):
            try:
                r = json.loads(line)
                done[(r["set"], r["pattern"])] = r
            except ValueError:
                pass
    certdir = os.path.join(out, "certs")
    os.makedirs(certdir, exist_ok=True)
    todo = [j for j in jobs if j not in done]
    print("already done: %d; to do: %d" % (len(jobs) - len(todo), len(todo)))
    import multiprocessing as mp
    red = []
    with U.KeepAwake():
        with mp.get_context("spawn").Pool(a.workers, initializer=_low, maxtasksperchild=20) as pool:
            jf = open(jp, "a", encoding="ascii")
            last = time.time()
            t1 = time.time()
            todo.sort(key=lambda j: 0 if j[0] == "REC" else 1)          # the long ones first (load balance)
            for i, r in enumerate(pool.imap_unordered(_task, [(s_, p, a.cap_rec if s_ == "REC" else a.cap) for s_, p in todo], chunksize=1)):
                setname = r["set"]
                cert = r.pop("cert", None)
                if cert is not None:
                    raw = cert.encode("ascii")
                    r["cert_sha256"] = hashlib.sha256(raw).hexdigest()
                    r["cert_bytes"] = len(raw)
                    U.atomic_write_text(os.path.join(certdir, r["pattern"] + ".json"), cert + "\n")
                r["set"] = setname
                jf.write(json.dumps(r, default=str) + "\n")
                jf.flush()
                done[(setname, r["pattern"])] = r
                if time.time() - last > 120:
                    last = time.time()
                    el = time.time() - t1
                    print("  [%s] %d / %d, elapsed %s, ETA %s" % (time.strftime("%H:%M"), i + 1, len(todo), U.fmt_h(el), U.fmt_h(el / (i + 1) * (len(todo) - i - 1))))
            jf.close()
    # ---------------- the independent check, in SEPARATE processes (several in parallel)
    print("\nCHECK: p07_cm_check.py on every certificate (separate processes, standard library only)")
    files = sorted(f for f in os.listdir(certdir) if f.endswith(".json"))
    nb = max(1, min(a.workers, len(files)))
    groups = [[] for _ in range(nb)]
    sizes = [0] * nb
    for f in sorted(files, key=lambda f: -os.path.getsize(os.path.join(certdir, f))):
        g = sizes.index(min(sizes))                 # balance the bundles by size
        groups[g].append(f)
        sizes[g] += os.path.getsize(os.path.join(certdir, f))
    accepted, check_cpu = {}, 0.0
    procs = []
    for gi, grp in enumerate(groups):
        if not grp:
            continue
        b = os.path.join(out, "cm_certs_%d.jsonl.gz" % gi)
        with open(b + ".tmp", "wb") as fo:
            for f in sorted(grp):
                fo.write(U.gz_bytes(open(os.path.join(certdir, f), "rb").read()))
        U.replace_retry(b + ".tmp", b)
        lg = open(os.path.join(out, "p07_cm_check_%d.log" % gi), "w", encoding="utf-8")
        procs.append((b, lg, subprocess.Popen([sys.executable, U.p("p07_cm_check.py"), b], stdout=lg, stderr=subprocess.STDOUT)))
    for b, lg, pr in procs:
        pr.wait()
        lg.close()
    lines = []
    for b, lg, pr in procs:
        txt = open(lg.name, encoding="utf-8").read()
        lines.append(txt)
        for line in txt.splitlines():
            f = line.split()
            if len(f) >= 3 and f[1] in ("OK", "REJECTED"):
                accepted[f[0]] = f[1] == "OK"
                try:
                    check_cpu += float(f[2])
                except ValueError:
                    pass
        print("  %s: %s" % (os.path.basename(b), txt.strip().splitlines()[-1] if txt.strip() else "no output"))
    open(os.path.join(out, "p07_cm_check.log"), "w", encoding="utf-8").write("\n".join(lines))
    bundle = None
    # ---------------- report
    rows = []
    import collections
    per = collections.OrderedDict()
    for setname, p in jobs:
        r = done.get((setname, p))
        if r is None:
            continue
        acc = accepted.get(p, False) if r["status"] == "cert" else False
        st = "CERT_VERIFIED" if acc else ("CERT_REJECTED" if r["status"] == "cert" else r["status"].upper())
        modp = "p1 (2^61-1): %s; p2 (2^62-57): %s" % (r.get("modp_p1", "not decided within the cap"), r.get("modp_p2", "-"))
        rows.append((setname, p, st, r.get("factors"), r.get("t", 0.0), r.get("cert_steps", "-"), r.get("cert_bytes", "-"), modp, r.get("why", "")))
        d = per.setdefault(setname, collections.Counter())
        d[st] += 1
        if setname != "CTL" and r["status"] == "modp_complete":
            red.append("target %s (%s) has a complete basis without 1 modulo two primes in the CM formulation" % (p, setname))
        if r["status"] == "prime_split":
            print("  NOTE: %s (%s): the two primes disagree about the full product (unlucky prime?)" % (p, setname))
        if setname == "CTL" and "1 in the ideal" in str(r.get("modp_p1", "")) + str(r.get("modp_p2", "")):
            red.append("control %s has 1 in the ideal modulo p in the CM formulation" % p)
        if setname == "CTL" and acc:
            red.append("control %s got an accepted CM certificate" % p)
        if setname == "CTL" and r["status"] == "cert" and not acc:
            red.append("control %s got a (rejected) CM certificate" % p)
    with open(os.path.join(out, "cm_results.tsv"), "w", encoding="ascii", newline="\n") as f:
        f.write("set\tpattern\tresult\trabinowitsch\tseconds\tsteps\tbytes\tmod_p\tnote\n")
        for r in rows:
            f.write("%s\t%s\t%s\t%s\t%.2f\t%s\t%s\t%s\t%s\n" % (r[0], r[1], r[2], json.dumps(r[3]), r[4], r[5], r[6], r[7], str(r[8])[:80]))
    print("\nRESULTS PER SET")
    for s, d in per.items():
        print("  %-4s %s" % (s, dict(d)))
    times = sorted(r[4] for r in rows)
    if times:
        print("  time per target: median %.2f s, max %.1f s, total %.0f CPU s" % (times[len(times) // 2], times[-1], sum(times)))
    for setname in ("REC", "L6S", "L7S"):
        L = [r for r in rows if r[0] == setname]
        if L:
            nok = sum(1 for r in L if r[2] == "CERT_VERIFIED")
            print("  %s: %d of %d targets re-certified in the CM formulation; without a certificate: %s"
                  % (setname, nok, len(L), [(r[1], r[2], r[7]) for r in L if r[2] != "CERT_VERIFIED"][:10]))
    lc = [r for r in rows if r[0] == "CTL"]
    C.check(not any(r[2] == "CERT_VERIFIED" for r in lc), "no control (of %d) has a CM certificate; mod p: %s"
            % (len(lc), dict(collections.Counter(r[7] for r in lc))))
    C.check(not red, "no red flag%s" % ("" if not red else ": " + "; ".join(red[:5])))
    C.check(all(accepted.get(r[1]) for r in rows if r[2].startswith("CERT")), "every certificate found was accepted by p07_cm_check.py")
    summ = {"per_set": {k: dict(v) for k, v in per.items()}, "cap": a.cap, "workers": a.workers, "red_flags": red,
            "wall_seconds": time.time() - T0, "check_cpu_seconds": check_cpu,
            "certificates_content_sha256": {f: U.content_hash(os.path.join(certdir, f)) for f in files}}
    if a.pilot:
        full = sum(len(v) for k, v in tl.items()) + 80
        cpu = sum(times)
        npil = len(rows)
        cpu += check_cpu                       # the CM checker's time counts too
        proj = cpu / max(1, npil) * full / a.workers * 1.1
        worst = (cpu / max(1, npil) * full + 0) / a.workers
        print("\nPROJECTION for --go: %d targets + 80 controls; mean %.1f CPU s per job (certifier + checker %.0f s in total) "
              "-> about %s wall with %d workers" % (full - 80, cpu / max(1, npil), check_cpu, U.fmt_h(proj), a.workers))
        nrec = len(tl.get("REC", []))
        print("  worst case (every job uses its whole cap): %s" % U.fmt_h(((full - nrec) * a.cap + nrec * a.cap_rec) / a.workers))
        print("  rule: if the projection is above 2 h, stop and ask for GO (or lower --cap)")
        summ["projection_hours"] = proj / 3600
    U.atomic_write_json(os.path.join(out, "cm_summary.json"), summ)
    print("Total runtime %s" % U.fmt_h(time.time() - T0))
    return U.finish(C)


if __name__ == "__main__":
    sys.exit(main())
