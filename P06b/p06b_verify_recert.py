# -*- coding: utf-8 -*-
"""
p06b_verify_recert.py   (Erdos #132, worker prompt P06b)  --  independent re-check of p06b_recertify.py

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.
Generalised from p06_verify_recert.py (P06, unchanged) to any level n >= 7.

What this script does, in plain words
-------------------------------------
It re-checks, independently, every new kill found by p06b_recertify.py (level n).
* It uses ONLY the Python standard library and p03_cert_check.py (the small
  checker that rebuilds every equation from the pattern string and multiplies
  everything out with exact integers).  It never imports python-flint, p03_core,
  p05_engine, p06_engine or any other engine code, and at the end it checks that
  none of them was loaded.  It has its own small helpers (no p06b_util).
* Self-test first: a genuine certificate of the same level (selftest_cert<n>.json, shipped
  with P06b; if there is none for this level, the one of the highest level below, and the
  log says so) must be accepted, and tampered versions must be rejected.
* It checks every certificate file in <dir>\\certs\\ in separate worker processes,
  compares each certificate's SHA-256 with the value recorded when it was found,
  and requires that the certificate is for that very pattern, which must be a target.
* It recomputes the list of new kills and the new list (base list minus the new
  kills) by itself from base_list.txt, whose content hash must equal the accepted
  hash of the input (L<n>.txt of rank<n>\\summary<n>.json), and compares the CONTENT
  hashes with the files of p06b_recertify.py.
* No positive control may have a verified certificate.

Command (p06b_recertify.py runs it automatically; it can also be run by hand):
    python p06b_verify_recert.py --dir recert8
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, hashlib, argparse, platform, zlib, copy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_cert_check as K

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

FORBIDDEN_MODULES = ("flint", "p03_core", "p05_engine", "p06_engine", "p06b_recertify", "p06b_util", "p06_util", "p05_util",
                     "p04_engine", "sympy", "numpy")
P03_CHECK_SHA = "7eec832455d083ddfc733d80a8c42134fb45a95f87eea7026f77febf5ae5ac11"
# shipped control lists (content SHA-256, count); own copy on purpose
CONTROLS = {7: ("a44127ded709be4123fe752904569ee005c9cd0486a9a008e4d7ebd7367b1934", 350),
            8: ("f262c2a88b7830fbf792f4e6f577d43de56d5993fb3cbfa548223a9bcadcfe65", 267),
            9: ("60802935587a2d61f013640b785a2ded20f08ed20d299795d1a5e1ac7c6b318b", 157),
            10: ("4f27d36960481a7f30a5325ea38b4dd480b26858f9e22895f8c5777cc7211204", 68),
            11: ("c62dcb43a94fe844873ab6f671ea2a4ced160b3d7caae5d9b203ffb2e4f9841f", 24),
            12: ("a60e10cc3c5f70f4978d50716aeb807a1ec957e018b5786368db371c5f67ae63", 8),
            13: ("fb0a3f12f5be59500b60503c9102eb9c8ec92bb7b6faa996b672311add04bb17", 3)}


def NAMES(n):
    return ("kills%d_add.txt" % n, "L%d_v2.txt" % n, "L%d_v2_labels.tsv" % n)


# ---------------------------------------------------------------------------
# own small helpers (deliberately not shared with the engine side)
# ---------------------------------------------------------------------------

def content_hash(path):
    h = hashlib.sha256()
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def read_patterns(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        txt = f.read().decode("ascii").replace("\r\n", "\n")
    return [s.split()[0] for s in txt.split("\n") if s.strip() and not s.startswith("#")]


def list_hash(lines):
    return hashlib.sha256("".join(s + "\n" for s in lines).encode("ascii")).hexdigest()


def atomic_write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.25 * (i + 1))


class Tee:
    def __init__(self, logpath):
        self.f = open(logpath, "a", encoding="utf-8", newline="\n")
        self.out = sys.stdout
    def write(self, s):
        try:
            self.out.write(s)
        except Exception:
            pass
        self.f.write(s)
        self.f.flush()
    def flush(self):
        try:
            self.out.flush()
        except Exception:
            pass
        self.f.flush()


class Checks:
    def __init__(self):
        self.fails = []
    def check(self, cond, msg):
        print(("  [OK]   " if cond else "  [FAIL] ") + msg)
        sys.stdout.flush()
        if not cond:
            self.fails.append(msg)
        return bool(cond)


def low_priority():
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
        else:
            os.nice(10)
    except Exception:
        pass


def check_one(path):
    """Worker: read one certificate file and run the checker on it."""
    low_priority()
    t0 = time.perf_counter()
    try:
        raw = gzip.decompress(open(path, "rb").read())
    except Exception as e:
        return {"path": path, "ok": False, "msg": "unreadable: %r" % (e,)}
    if not raw.endswith(b"\n"):
        return {"path": path, "ok": False, "msg": "no final newline"}
    txt = raw[:-1].decode("ascii")
    sha = hashlib.sha256(raw[:-1]).hexdigest()
    try:
        pat = json.loads(txt).get("pattern")
    except Exception:
        pat = None
    ok, msg = K.verify_certificate_text(txt)
    return {"path": path, "ok": bool(ok), "msg": msg, "sha": sha, "pattern": pat, "t": time.perf_counter() - t0}


def tamper_tests(obj, control, nmat):
    """(name, object, should_be_accepted) for a genuine chain certificate."""
    tests = [("genuine (%s, %d steps)" % (obj["pattern"], len(obj["steps"])), obj, True)]
    mid = len(obj["steps"]) // 2
    t = copy.deepcopy(obj); c = t["steps"][mid][2][0][1][0]; c[1] = str(2 * int(c[1]) + 1)
    tests.append(("one coefficient in a middle step changed", t, False))
    t = copy.deepcopy(obj); t["steps"][mid][1] = str(int(t["steps"][mid][1]) + 1)
    tests.append(("divisor of a middle step changed", t, False))
    t = copy.deepcopy(obj); t["steps"][-1][1] = "0"
    tests.append(("divisor 0 in the last step", t, False))
    t = copy.deepcopy(obj); t["gens"].append(["RAB"])
    tests.append(("a second Rabinowitsch polynomial", t, False))
    t = copy.deepcopy(obj)
    for g in t["gens"]:
        if g[0] in ("RAB", "RABQ"):
            g[:] = ["RABQ", [["xx", 2, 1]]]
    if not any(g[0] == "RABQ" for g in t["gens"]):
        t["gens"].append(["RABQ", [["xx", 2, 1]]])
    tests.append(("Rabinowitsch factor 'x2 - x1' (not allowed)", t, False))
    t = copy.deepcopy(obj); t["steps"][3][2][0][0] = ["e", 3]
    tests.append(("a step refers to itself", t, False))
    t = copy.deepcopy(obj)
    mg = [g for g in t["gens"] if g[0] == "M"]
    if mg:
        mg[0][2] = [0, 1, nmat]
        tests.append(("minor with an index outside the %dx%d matrix" % (nmat, nmat), t, False))
    t = copy.deepcopy(obj); t["pattern"] = t["pattern"].replace("1", "7", 1)
    tests.append(("pattern string with a colour that does not exist", t, False))
    t = copy.deepcopy(obj); t["steps"] = t["steps"][:-3]
    tests.append(("the last 3 steps removed", t, False))
    if control:
        t = copy.deepcopy(obj); t["pattern"] = control
        tests.append(("the same certificate for the planar control %s" % control, t, False))
    return tests


def selftest(chk, level, controls, ctrl_path):
    lv = max([k for k in range(7, level + 1) if os.path.exists(os.path.join(HERE, "selftest_cert%d.json" % k))] or [0])
    print("\nSELF-TEST of the checker at level %d (tampered certificates must be rejected)" % lv)
    if lv != level:
        print("  NOTE: no genuine level-%d certificate is shipped; the highest level below with one is %d" % (level, lv))
        cp = os.path.join(os.path.dirname(ctrl_path), "controls%d.txt" % lv) if lv != 7 else os.path.join(HERE, "..", "P05", "controls7.txt")
        controls = set(read_patterns(cp)) if os.path.exists(cp) else set()
    name = "selftest_cert%d.json" % lv
    fp = os.path.join(HERE, name)
    sc = fp + ".content.sha256"
    want = open(sc, encoding="ascii").read().split()[0] if os.path.exists(sc) else None
    if not chk.check(os.path.exists(fp) and want is not None and content_hash(fp) == want,
                     "fixture %s present with the expected content hash" % name):
        return
    obj = json.loads(open(fp, encoding="ascii").read().strip())
    k = max(obj["pattern"])
    control = next((c for c in sorted(controls) if max(c) == k), None)
    n = 1
    while n * (n - 1) // 2 < len(obj["pattern"]):
        n += 1
    tests = tamper_tests(obj, control, n - 1)
    good = True
    for nm, o, want_ok in tests:
        ok, msg = K.verify_chain_obj(o)
        print("    %-62s -> %s (%s)" % (nm, "accepted" if ok else "rejected", msg[:60]))
        good = good and (bool(ok) == want_ok)
    chk.check(good, "the checker accepts the genuine level-%d certificate and rejects all %d tampered versions" % (level, len(tests) - 1))


def main():
    ap = argparse.ArgumentParser(description="independent re-check of p06b_recertify.py (standard library + checker only)")
    ap.add_argument("--dir", required=True, help="the recert<n> output folder")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    d = os.path.abspath(a.dir)
    sys.stdout = Tee(os.path.join(d, "p06b_verify_recert.log"))
    print("=" * 72)
    print("p06b_verify_recert.py  (Erdos #132, worker prompt P06b: independent re-check of p06b_recertify.py)")
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("uses only: the Python standard library + p03_cert_check.py")
    for nm in ("p06b_verify_recert.py", "p03_cert_check.py"):
        print("  %-22s content SHA-256 %s" % (nm, content_hash(os.path.join(HERE, nm))))
    print("=" * 72)
    low_priority()
    chk = Checks()
    t0 = time.time()
    summ = {"result": "FAIL", "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        chk.check(content_hash(os.path.join(HERE, "p03_cert_check.py")) == P03_CHECK_SHA, "p03_cert_check.py is the unchanged P03 checker")
        cfg = json.load(open(os.path.join(d, "config.json"), encoding="ascii"))
        level = int(cfg["level"])
        src = cfg["source"]
        kname, lname, labname = NAMES(level)
        controls = set(read_patterns(cfg["controls_path"])) if os.path.exists(cfg.get("controls_path", "")) else set()
        want_c, cnt_c = CONTROLS.get(level, (None, None))
        chk.check(len(controls) == cnt_c and content_hash(cfg["controls_path"]) == want_c,
                  "%d positive controls read from %s (the shipped list of level %d)" % (len(controls), cfg.get("controls_path"), level))
        selftest(chk, level, controls, cfg["controls_path"])
        base_path = os.path.join(d, "base_list.txt")
        base = read_patterns(base_path)
        hb = content_hash(base_path)
        chk.check(hb == src.get("base_content_sha256"), "base_list.txt content hash = the hash recorded at the start")
        S = json.load(open(src["summary_path"], encoding="ascii"))
        chk.check(S.get("L%d_content_sha256" % level) == hb, "base_list.txt = L%d.txt of %s (content hash)" % (level, src["summary_path"]))
        chk.check(content_hash(src["base_path"]) == hb, "the level-%d run's L%d.txt still has this content hash" % (level, level))
        targets = cfg.get("targets") or []
        tset = set(targets)
        bset = set(base)
        chk.check(all(p in bset for p in targets), "every stage-2 target (%d) is in the base list" % len(targets))
        rec = {}
        jp = os.path.join(d, "journal.jsonl")
        if os.path.exists(jp):
            for line in open(jp, "rb").read().split(b"\n"):
                if line:
                    try:
                        o = json.loads(line)
                    except Exception:
                        continue
                    rec[o["p"]] = o["r"]
        certdir = os.path.join(d, "certs")
        files = sorted(f for f in os.listdir(certdir) if f.endswith(".json.gz")) if os.path.isdir(certdir) else []
        print("\nCERTIFICATES: %d files in certs\\" % len(files))
        results = []
        if files:
            import multiprocessing as mp
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=max(1, min(a.workers, len(files))), mp_context=mp.get_context("spawn")) as ex:
                results = list(ex.map(check_one, [os.path.join(certdir, f) for f in files]))
        verified, failed = [], []
        for f, r in zip(files, results):
            p = f[:-len(".json.gz")]
            good = r["ok"] and r.get("pattern") == p and p in tset and rec.get(p, {}).get("cert_sha256") == r.get("sha") \
                and rec.get(p, {}).get("status") == "kill"
            print("  %s  %s  %s" % (p, "verified" if good else "NOT VERIFIED", r["msg"][:70] if not good else "%.1f s" % r.get("t", 0)))
            (verified if good else failed).append(p)
        missing = [p for p, r in rec.items() if r.get("status") == "kill" and p not in set(verified) and p not in set(failed)]
        chk.check(not missing, "every certificate reported as accepted by the engine has a file (%d missing)" % len(missing))
        for p in failed:
            if rec.get(p, {}).get("status") == "kill":
                chk.check(False, "%s: the engine's worker accepted it, this re-check does not" % p)
        verified.sort()
        chk.check(not (set(verified) & controls), "no positive control has a verified certificate")
        vset = set(verified)
        newlist = [p for p in base if p not in vset]
        hk, hl = list_hash(verified), list_hash(newlist)
        print("\nLISTS (recomputed here)")
        print("  new kills: %d   content SHA-256 %s" % (len(verified), hk))
        print("  %-9s: %d   content SHA-256 %s" % (lname[:-4], len(newlist), hl))
        for name, h in ((kname, hk), (lname, hl)):
            fp = os.path.join(d, name)
            if os.path.exists(fp):
                ch = content_hash(fp)
                chk.check(ch == h, "%s of p06b_recertify.py: content hash %s %s" % (name, ch, "= recomputed" if ch == h else "!= recomputed"))
        loaded = [m for m in FORBIDDEN_MODULES if m in sys.modules]
        chk.check(not loaded, "no engine module was loaded by this program (%s)" % (", ".join(loaded) or "none"))
        summ.update({"level": level, "n_verified": len(verified), "n_failed": len(failed), "verified": verified,
                     "kills_content_sha256": hk, "newlist_content_sha256": hl, "n_new": len(newlist)})
    except Exception as e:
        chk.check(False, "error: %r" % (e,))
    summ["result"] = "PASS" if not chk.fails else "FAIL"
    summ["fails"] = chk.fails[:20]
    atomic_write(os.path.join(d, "verify_recert_summary.json"), (json.dumps(summ, indent=1, sort_keys=True) + "\n").encode("ascii"))
    print("\nTotal runtime: %.1f s" % (time.time() - t0))
    print("RESULT: PASS" if not chk.fails else "RESULT: FAIL " + "; ".join(chk.fails[:3]))
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
