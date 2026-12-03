# -*- coding: utf-8 -*-
"""
p05_verify_recert.py   (Erdos #132, worker prompt P05, task T2)  --  independent re-check of the recertification

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
It re-checks, independently, every new kill found by p05_recertify.py.
* It uses ONLY the Python standard library and p03_cert_check.py (the small
  checker that rebuilds every equation from the pattern string and multiplies
  everything out with exact integers).  It never imports python-flint,
  p03_core, p05_engine or any other engine code, and at the end it checks
  that none of them was loaded.  It has its own small helpers (no p05_util).
* It checks every certificate file in recert6\\certs\\ in separate worker
  processes, compares each certificate's SHA-256 with the value recorded when
  it was found, and requires that the certificate is for that very pattern.
* It recomputes the list of new kills and L6_v2 = (the kept list L6 of the
  level-6 run) minus the new kills, by itself, from base_L6.txt (whose content
  hash must equal the L6 hash recorded in ..\\P04\\summary6.json), and compares
  the CONTENT hashes with kills6_add.txt and L6_v2.txt of p05_recertify.py.
* A self-test runs first: a genuine level-6 certificate (selftest_cert6.json,
  shipped with P05) must be accepted, and tampered versions must be rejected.

Command (p05_recertify.py runs it automatically; it can also be run by hand):
    python p05_verify_recert.py --dir recert6
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, hashlib, argparse, platform, zlib, copy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_cert_check as K

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

FORBIDDEN_MODULES = ("flint", "p03_core", "p05_engine", "p05_recertify", "p05_util", "p04_engine", "sympy", "numpy")
P03_CHECK_SHA = "7eec832455d083ddfc733d80a8c42134fb45a95f87eea7026f77febf5ae5ac11"
SELFTEST_FILE = "selftest_cert6.json"
SELFTEST_SHA = "7b7c361ddce66063cf175991698d13635d8a6b2ecca21aa50702b562ae50df1d"   # content hash of the fixture file
SELFTEST_CONTROL = "000001010203435"          # an exact planar control (R12 + centre) with 6 colours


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


def check_one(path):
    """Worker: read one certificate file and run the checker on it."""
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


def selftest(chk):
    print("\nSELF-TEST of the checker (tampered certificates must be rejected)")
    fp = os.path.join(HERE, SELFTEST_FILE)
    if not chk.check(os.path.exists(fp) and content_hash(fp) == SELFTEST_SHA, "fixture %s present with the expected content hash" % SELFTEST_FILE):
        return
    txt = open(fp, encoding="ascii").read().strip()
    obj = json.loads(txt)
    tests = [("genuine", obj, True)]
    t = copy.deepcopy(obj)                             # change one coefficient in a middle step
    st = t["steps"][len(t["steps"]) // 2]
    st[2][0][1][0][1] = str(int(st[2][0][1][0][1]) + 1)
    tests.append(("one coefficient changed", t, False))
    t = copy.deepcopy(obj)
    t["steps"][-1][1] = "0"
    tests.append(("divisor 0 in the last step", t, False))
    t = copy.deepcopy(obj)
    t["gens"].append(["RAB"])
    tests.append(("a second Rabinowitsch polynomial", t, False))
    t = copy.deepcopy(obj)
    for g in t["gens"]:
        if g[0] == "RABQ":
            g[1] = [["xx", 2, 1]]
    tests.append(("Rabinowitsch factor 'x2 - x1' (not allowed)", t, False))
    t = copy.deepcopy(obj)
    t["steps"][3][2][0][0] = ["e", 3]
    tests.append(("a step refers to itself", t, False))
    t = copy.deepcopy(obj)
    t["pattern"] = SELFTEST_CONTROL
    tests.append(("the same certificate for the planar control %s" % SELFTEST_CONTROL, t, False))
    t = copy.deepcopy(obj)
    t["steps"] = t["steps"][:-3]
    tests.append(("the last 3 steps removed", t, False))
    good = True
    for name, o, want in tests:
        ok, msg = K.verify_chain_obj(o)
        print("    %-55s -> %s (%s)" % (name, "accepted" if ok else "rejected", msg[:70]))
        good = good and (bool(ok) == want)
    chk.check(good, "the checker accepts the genuine certificate and rejects all %d tampered versions" % (len(tests) - 1))


def main():
    ap = argparse.ArgumentParser(description="independent re-check of p05_recertify.py (standard library + checker only)")
    ap.add_argument("--dir", required=True, help="the recert6 output folder")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    d = os.path.abspath(a.dir)
    sys.stdout = Tee(os.path.join(d, "p05_verify_recert.log"))
    print("=" * 72)
    print("p05_verify_recert.py  (Erdos #132, worker prompt P05, task T2: independent re-check)")
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("uses only: the Python standard library + p03_cert_check.py")
    for nm in ("p05_verify_recert.py", "p03_cert_check.py"):
        print("  %-22s content SHA-256 %s" % (nm, content_hash(os.path.join(HERE, nm))))
    print("=" * 72)
    chk = Checks()
    t0 = time.time()
    summ = {"result": "FAIL", "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        chk.check(content_hash(os.path.join(HERE, "p03_cert_check.py")) == P03_CHECK_SHA, "p03_cert_check.py is the unchanged P03 checker")
        selftest(chk)
        cfg = json.load(open(os.path.join(d, "config.json"), encoding="ascii"))
        targets = cfg["targets"]
        src = cfg["source"]
        base_path = os.path.join(d, "base_L6.txt")
        base = read_patterns(base_path)
        chk.check(content_hash(base_path) == src.get("L6_content_sha256"), "base_L6.txt content hash = the L6 hash recorded at the start")
        if src.get("summary6"):
            S = json.load(open(src["summary6"], encoding="ascii"))
            chk.check(S.get("L6_content_sha256") == src.get("L6_content_sha256"),
                      "the L6 hash recorded at the start = L6_content_sha256 in %s" % src["summary6"])
        bset = set(base)
        chk.check(all(p in bset for p in targets), "every target is in the base list")
        controls = set(read_patterns(cfg["controls_path"])) if os.path.exists(cfg.get("controls_path", "")) else set()
        # journal: recorded certificate hashes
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
            good = r["ok"] and r.get("pattern") == p and p in set(targets) \
                and rec.get(p, {}).get("cert_sha256") == r.get("sha")
            print("  %s  %s  %s" % (p, "verified" if good else "NOT VERIFIED", r["msg"][:70] if not good else "%.1f s" % r.get("t", 0)))
            (verified if good else failed).append(p)
        missing = [p for p, r in rec.items() if r.get("status") == "cert_ok" and p not in set(verified) and p not in set(failed)]
        chk.check(not missing, "every certificate reported as accepted by the engine has a file (%d missing)" % len(missing))
        for p in failed:
            if rec.get(p, {}).get("status") == "cert_ok":
                chk.check(False, "%s: the engine's worker accepted it, this re-check does not" % p)
        verified.sort()
        chk.check(not (set(verified) & controls), "no positive control has a verified certificate")
        if cfg.get("controls_smoke"):
            chk.check(not verified, "controls smoke test: no target has a verified certificate (found %d)" % len(verified))
        vset = set(verified)
        L6v2 = [p for p in base if p not in vset]
        hk, hl = list_hash(verified), list_hash(L6v2)
        print("\nLISTS (recomputed here)")
        print("  new kills: %d   content SHA-256 %s" % (len(verified), hk))
        print("  L6_v2    : %d   content SHA-256 %s" % (len(L6v2), hl))
        for name, h in (("kills6_add.txt", hk), ("L6_v2.txt", hl)):
            fp = os.path.join(d, name)
            if os.path.exists(fp):
                ch = content_hash(fp)
                chk.check(ch == h, "%s of p05_recertify.py: content hash %s %s" % (name, ch, "= recomputed" if ch == h else "!= recomputed"))
        loaded = [m for m in FORBIDDEN_MODULES if m in sys.modules]
        chk.check(not loaded, "no engine module was loaded by this program (%s)" % (", ".join(loaded) or "none"))
        summ.update({"n_verified": len(verified), "n_failed": len(failed), "verified": verified,
                     "kills_add_content_sha256": hk, "L6_v2_content_sha256": hl, "n_L6_v2": len(L6v2)})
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
