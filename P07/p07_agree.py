# -*- coding: utf-8 -*-
"""
p07_agree.py   (Erdos #132, worker prompt P07, task T2)  --  agreement test of the two checkers

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
Both checkers judge the SAME certificate texts, each in its OWN process:
    first checker  = p03_cert_check.verify_certificate_text  (copy in ..\\P06b, byte-identical to P03's)
    second checker = p07_check2.verify_text                  (this package)
The texts are: a seeded random sample of genuine certificates from the given files, and
tampered versions (p07_check2.tamper_battery plus a few "edge" cases) of a seeded subset of
them and of every self-test certificate.  The verdicts (accepted / rejected) must agree on
every single text; genuine ones must be accepted, tampered ones rejected (an edge case that
is still a valid proof may be accepted, but then by BOTH).

    python p07_agree.py --certs FILE [FILE ...] [--sample N] [--tamper-sample M] [--out DIR]
    (internal: --side first|second --bundle B --verdicts V)
Last line: RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, re, json, time, argparse, random, subprocess, hashlib, gzip, io

HERE = os.path.dirname(os.path.abspath(__file__))
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def write_bundle(path, items):
    with gzip.open(path, "wt", encoding="ascii") as f:
        for it in items:
            f.write(json.dumps(it) + "\n")


def read_bundle(path):
    with gzip.open(path, "rt", encoding="ascii") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def side(which, bundle, verdicts):
    """Run ONE checker over the bundle (separate process)."""
    if which == "first":
        sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "P06b")))
        import p03_cert_check as F

        def judge(t):
            try:
                ok, msg = F.verify_certificate_text(t)
                return bool(ok), str(msg)[:120]
            except Exception as e:
                return False, "exception %r" % (e,)
    else:
        sys.path.insert(0, HERE)
        import p07_check2 as S

        def judge(t):
            ok, msg, _ = S.verify_text(t)
            return bool(ok), msg[:120]
    out = open(verdicts, "w", encoding="ascii")
    t0 = time.time()
    for it in read_bundle(bundle):
        t = time.process_time()
        ok, msg = judge(it["text"])
        out.write(json.dumps({"id": it["id"], "ok": ok, "msg": msg, "cpu": time.process_time() - t}) + "\n")
        out.flush()
    other = "p07_check2" if which == "first" else "p03_cert_check"
    loaded = [m for m in sys.modules if m.split(".")[0] in (other, "p03_core", "p05_engine", "p06_engine")]
    out.write(json.dumps({"id": "__modules__", "loaded": loaded}) + "\n")
    out.close()
    return 0


def edge_cases(o):
    """Edge cases whose correct verdict is not 'reject' a priori (they probe rule differences)."""
    import copy
    E = []
    if o.get("format") == "chain":
        a = copy.deepcopy(o)
        for g in a["gens"]:
            if g[0] == "M" and g[1] != g[2]:
                g[1], g[2] = g[2], g[1]
                break
        E.append(("EDGE: rows and columns of one minor swapped (the same polynomial: C is symmetric)", a))
        a = copy.deepcopy(o)
        a["steps"][-1][1] = str(-int(a["steps"][-1][1]))
        E.append(("EDGE: sign of the last divisor changed (still a nonzero constant)", a))
        a = copy.deepcopy(o)
        a["steps"].append(["L", "1", [[["e", len(a["steps"]) - 1], [[[0] * (max(int(c) for c in a["pattern"]) + 1), "2"]]]]])
        E.append(("EDGE: one extra step 2*E_last (still a nonzero constant)", a))
        a = copy.deepcopy(o)
        a["extra"] = 1
        E.append(("EDGE: an unknown extra key", a))
    else:
        a = copy.deepcopy(o)
        a["D"] = str(-int(a["D"]))
        for ent in a["cof"]:
            for t in ent[1]:
                t[1] = str(-int(t[1]))
        E.append(("EDGE: all signs changed (still a valid identity)", a))
    return E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--certs", nargs="*", default=[])
    ap.add_argument("--p04-files", type=int, default=0, help="add a seeded sample of N files of ..\\P04\\certs6 (Windows run)")
    ap.add_argument("--p06-files", type=int, default=0, help="add a seeded sample of N files of ..\\P06\\certs7 (Windows run)")
    ap.add_argument("--sample", type=int, default=4000)
    ap.add_argument("--tamper-sample", type=int, default=120)
    ap.add_argument("--max-bytes-tamper", type=int, default=3_000_000)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--out", default=os.path.join(HERE, "agree"))
    ap.add_argument("--side", default=None)
    ap.add_argument("--bundle", default=None)
    ap.add_argument("--verdicts", default=None)
    a = ap.parse_args()
    if a.side:
        return side(a.side, a.bundle, a.verdicts)
    sys.path.insert(0, HERE)
    import p07_util as U
    import p07_check2 as S
    os.makedirs(a.out, exist_ok=True)
    U.start_log(os.path.join(a.out, "p07_agree.log"))
    U.env_record("p07_agree.py  (Erdos #132, P07 T2: agreement of the two checkers)",
                 ("p07_agree.py", "p07_check2.py", "p07_util.py"), (os.path.join("..", "P06b", "p03_cert_check.py"),))
    chk = U.Checks()
    T = time.time()
    rng = random.Random(a.seed)
    genuine = []
    import glob
    for nf, sub in ((a.p04_files, ("..", "P04", "certs6")), (a.p06_files, ("..", "P06", "certs7"))):
        if nf:
            fl = sorted(glob.glob(os.path.join(HERE, *sub, "*.jsonl.gz")))
            pick = sorted(rng.sample(fl, min(nf, len(fl))))
            print("seeded sample of %d of the %d files in %s" % (len(pick), len(fl), os.path.join(*sub)))
            a.certs = list(a.certs) + pick
    # pass 1: count the certificate texts of every file (nothing is kept in memory)
    index = []                                   # (file, position in file, length)
    for f in a.certs:
        for i, t in enumerate(S.iter_texts(f)):
            index.append((f, i, len(t)))
    print("genuine certificates available: %d (from %d files)" % (len(index), len(a.certs)))
    pick = sorted(range(len(index))) if len(index) <= a.sample else sorted(rng.sample(range(len(index)), a.sample))
    small = [j for j in pick if index[j][2] <= a.max_bytes_tamper]
    tpick = set(small if len(small) <= a.tamper_sample else rng.sample(small, a.tamper_sample))
    pickset = set(pick)
    # self-test fixtures
    fx = []
    for f in [os.path.join("..", "P05", "selftest_cert6.json"), os.path.join("..", "P06", "selftest_cert7.json")] + \
             [os.path.join("..", "P06b", "selftest_cert%d.json" % n) for n in range(8, 15)]:
        pth = os.path.normpath(os.path.join(HERE, f))
        if os.path.exists(pth):
            fx.append((os.path.basename(pth), open(pth, encoding="ascii").read()))
    ctl = {}
    for n, f in ((6, os.path.join("..", "P03", "controls6.txt")), (7, os.path.join("..", "P05", "controls7.txt"))):
        pth = os.path.normpath(os.path.join(HERE, f))
        if os.path.exists(pth):
            ctl[n] = U.read_list(pth)
    for n in range(8, 14):
        pth = os.path.normpath(os.path.join(HERE, "..", "P06b", "controls%d.txt" % n))
        if os.path.exists(pth):
            ctl[n] = U.read_list(pth)
    # pass 2: stream the selected texts (and their tampered versions) into the bundle
    bundle = os.path.join(a.out, "bundle.jsonl.gz")
    items = []                                   # metadata only: (id, kind, what)
    nt = ne = ntsrc = 0
    bf = gzip.open(bundle, "wt", encoding="ascii")

    def emit(iid, kind, what, text):
        bf.write(json.dumps({"id": iid, "kind": kind, "what": what, "text": text}) + "\n")
        items.append({"id": iid, "kind": kind, "what": what})

    def tamper_all(gid, t):
        nonlocal nt, ne, ntsrc
        o = json.loads(t)
        n, k = S._pattern(o["pattern"])
        control = next((c for c in ctl.get(n, []) if max(int(x) for x in c) + 1 == k), None)
        ntsrc += 1
        for j, (what, x) in enumerate(S.tamper_battery(o, control)):
            emit("T:%s:%d" % (gid, j), "tampered", what, json.dumps(x))
            nt += 1
        for j, (what, x) in enumerate(edge_cases(o)):
            emit("E:%s:%d" % (gid, j), "edge", what, json.dumps(x))
            ne += 1
    j = 0
    for f in a.certs:
        for i, t in enumerate(S.iter_texts(f)):
            if j in pickset:
                gid = "%s#%d" % (os.path.basename(f), i)
                emit("G:" + gid, "genuine", "genuine", t)
                if j in tpick:
                    tamper_all(gid, t)
            j += 1
    for gid, t in fx:
        emit("F:" + gid, "genuine", "self-test fixture", t)
        tamper_all(gid, t)
    bf.close()
    print("texts to judge: %d genuine, %d tampered (from %d certificates), %d edge cases" % (len(items) - nt - ne, nt, ntsrc, ne))
    print("bundle %s: content SHA-256 %s" % (bundle, U.content_hash(bundle)))
    procs = []
    for which in ("first", "second"):
        vf = os.path.join(a.out, "verdicts_%s.jsonl" % which)
        procs.append((which, vf, subprocess.Popen([sys.executable, os.path.abspath(__file__), "--side", which, "--bundle", bundle, "--verdicts", vf])))
    for which, vf, pr in procs:
        pr.wait()
        chk.check(pr.returncode == 0, "the %s checker ran in its own process (exit code %s)" % (which, pr.returncode))
    V = {}
    for which, vf, _ in procs:
        V[which] = {}
        for line in open(vf, encoding="ascii"):
            r = json.loads(line)
            if r["id"] == "__modules__":
                chk.check(not r["loaded"], "%s checker process: the other checker / engine modules were not loaded (%s)" % (which, r["loaded"] or "none"))
            else:
                V[which][r["id"]] = r
    dis = []
    cnt = {"genuine": [0, 0], "tampered": [0, 0], "edge": [0, 0]}
    cpu = {"first": 0.0, "second": 0.0}
    for it in items:
        a1, a2 = V["first"].get(it["id"]), V["second"].get(it["id"])
        if a1 is None or a2 is None:
            dis.append((it["id"], it["what"], "missing verdict"))
            continue
        cpu["first"] += a1["cpu"]
        cpu["second"] += a2["cpu"]
        if a1["ok"] != a2["ok"]:
            dis.append((it["id"], it["what"], "first %s (%s) / second %s (%s)" % (a1["ok"], a1["msg"][:60], a2["ok"], a2["msg"][:60])))
        cnt[it["kind"]][0] += 1
        cnt[it["kind"]][1] += a1["ok"]
    for d in dis[:30]:
        print("  DISAGREEMENT %s [%s]: %s" % d)
    chk.check(not dis, "the two checkers agree on every one of the %d texts (%d disagreements)" % (len(items), len(dis)))
    chk.check(cnt["genuine"][1] == cnt["genuine"][0], "all %d genuine certificates accepted by both" % cnt["genuine"][0])
    # Some tamper kinds change numbers inside the chain; such a change CAN leave a valid proof (for
    # example when the extra term cancels later in the chain, or multiplies a zero polynomial).
    # For those "semantic" kinds the rule is agreement of the two checkers (checked above); every
    # "structural" kind (indices, colours, limits, factor rules, two Rabinowitsch polynomials, a
    # zero divisor, no steps, a control pattern) must be rejected by both.
    SEMANTIC = ("one coefficient in a middle step changed", "divisor of a middle step changed", "the last 3 steps removed",
                "the generators reordered", "a coefficient changed", "a generator removed")
    struct_acc, sem_acc = [], []
    for it in items:
        if it["kind"] != "tampered":
            continue
        r1, r2 = V["first"].get(it["id"]), V["second"].get(it["id"])
        if (r1 and r1["ok"]) or (r2 and r2["ok"]):
            (sem_acc if it["what"] in SEMANTIC else struct_acc).append((it["id"], it["what"], r1 and r1["msg"][:60], r2 and r2["msg"][:60]))
    chk.check(not struct_acc, "all %d tampered certificates of a structural kind rejected by both (%d accepted)"
              % (sum(1 for it in items if it["kind"] == "tampered" and it["what"] not in SEMANTIC), len(struct_acc)))
    print("  tampered certificates of a semantic kind that are STILL VALID proofs (accepted by both checkers, %d of %d):"
          % (len(sem_acc), sum(1 for it in items if it["kind"] == "tampered" and it["what"] in SEMANTIC)))
    for x in sem_acc[:20]:
        print("    %s [%s]: first: %s / second: %s" % x)
    print("  edge cases: %d (still valid proofs or harmless changes; both verdicts per kind below)" % cnt["edge"][0])
    seen = set()
    for it in items:
        if it["kind"] == "edge" and it["what"] not in seen:
            seen.add(it["what"])
            r1, r2 = V["first"].get(it["id"]), V["second"].get(it["id"])
            print("    %-80s first: %s / second: %s" % (it["what"][:80], r1 and r1["ok"], r2 and r2["ok"]))
    by = {}
    for it in items:
        if it["kind"] == "tampered":
            r1, r2 = V["first"].get(it["id"]), V["second"].get(it["id"])
            b = by.setdefault(re.sub(r"[0-9]{8,}\.*", "<pattern>", it["what"])[:62], [0, 0, 0])
            b[0] += 1
            b[1] += bool(r1 and not r1["ok"])
            b[2] += bool(r2 and not r2["ok"])
    print("  tampered versions by kind (count, rejected by first, rejected by second):")
    for w, b in sorted(by.items()):
        print("    %-62s %5d %5d %5d" % (w, b[0], b[1], b[2]))
    print("  CPU seconds: first checker %.0f, second checker %.0f" % (cpu["first"], cpu["second"]))
    U.atomic_write_json(os.path.join(a.out, "agree_summary.json"), {"texts": len(items), "counts": cnt, "disagreements": dis[:200],
                                                                    "cpu": cpu, "bundle_sha256": U.content_hash(bundle)})
    print("Total runtime %s" % U.fmt_h(time.time() - T))
    return U.finish(chk)


if __name__ == "__main__":
    sys.exit(main())
