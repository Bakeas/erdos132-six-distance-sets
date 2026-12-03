# -*- coding: utf-8 -*-
"""
p06_verify7.py   (Erdos #132, worker prompt P06a, task T2)  --  independent pass 3 of the level-7 run

AI-generated (Claude, Anthropic), 30 Nov 2026.  Not reviewed by a human yet.
Adapted from p04_verify6.py (P04, unchanged).

What this script does, in plain words
-------------------------------------
It re-checks, independently, every kill of the level-7 run (p06_rank7.py).
* It uses ONLY the Python standard library and p03_cert_check.py (the small checker
  that rebuilds every equation from the pattern string and multiplies everything out
  with exact integers).  It never imports python-flint, numpy, p03_core, p05_engine,
  p06_engine or any other engine code (at the end it checks that none was loaded).
* SELF-TEST first: a genuine LEVEL-7 certificate (selftest_cert7.json, shipped with P06)
  must be accepted, and 11 tampered versions must be rejected (among them the same
  certificate attached to a controls7 pattern, and a minor index outside the 6x6 matrix).
  So the unchanged checker is tested at n = 7 every time.
* Every stored certificate (certs7\\*.jsonl.gz) is checked in separate worker processes,
  and its SHA-256 must be the hash recorded when the kill was made.
* For a kill stored as a RECIPE (policy S3), it starts p06_regen7.py -- the engine -- as a
  SEPARATE program to re-create the certificate text, then checks that text here and
  compares its SHA-256 with the recipe.  Tampered recipes must be rejected (self-test).
* It recomputes the pattern list (C7, or the pilot's two chunks by the same hash rule,
  implemented here again), the kill list and L7 = list minus kills, and compares the
  CONTENT hashes with kills7.txt.gz and L7.txt of p06_rank7.py.
* HEREDITY CHECK: every 6-point sub-pattern of every L7 pattern, put into canonical form
  by brute force (all 720 orders, own code), must be in L6_v3.
* No positive control (controls7) may have a verified kill.

Commands (p06_rank7.py runs this automatically as pass 3):
    python p06_verify7.py --dir pilot7      re-check the pilot
    python p06_verify7.py --dir .           re-check the full run (in the P06 folder)
    add --fresh to forget earlier results and check everything again
The last line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, hashlib, argparse, subprocess, platform, zlib, copy, itertools

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_cert_check as K

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

FORBIDDEN_MODULES = ("flint", "numpy", "sympy", "p03_core", "p05_engine", "p06_engine", "p06_rank7", "p06_regen7", "p06_util")
P03_CHECK_SHA = "7eec832455d083ddfc733d80a8c42134fb45a95f87eea7026f77febf5ae5ac11"
CONTROLS7_SHA = "a44127ded709be4123fe752904569ee005c9cd0486a9a008e4d7ebd7367b1934"
FIXTURE = "selftest_cert7.json"
CODE_FILES = ("p06_verify7.py", "p03_cert_check.py", "p06_regen7.py", "p06_engine.py", "p05_engine.py", "p03_core.py")


# ---------------------------------------------------------------------------
# own small helpers (deliberately NOT shared with the engine side)
# ---------------------------------------------------------------------------

def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def content_hash(path):
    h = hashlib.sha256()
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        carry = b""
        for block in iter(lambda: f.read(1 << 22), b""):
            block = carry + block
            carry = b""
            if block.endswith(b"\r"):
                carry, block = b"\r", block[:-1]
            h.update(block.replace(b"\r\n", b"\n"))
        h.update(carry)
    return h.hexdigest()


def read_patterns(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        txt = f.read().decode("ascii").replace("\r\n", "\n")
    return [s.split()[0] for s in txt.split("\n") if s.strip() and not s.startswith("#")]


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


def write_patterns(path, lines):
    raw = "".join(s + "\n" for s in lines).encode("ascii")
    atomic_write(path, gzip.compress(raw, 6, mtime=0) if path.endswith(".gz") else raw)
    return sha_bytes(raw)


class Tee:
    def __init__(self, logpath):
        self.f = open(logpath, "a", encoding="utf-8", newline="\n")
        self.out = sys.stdout
    def write(self, s):
        try:
            self.out.write(s)
        except Exception:
            try:
                self.out.write(s.encode("ascii", "backslashreplace").decode("ascii"))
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


def low_priority():
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
        else:
            os.nice(10)
    except Exception:
        pass


class KeepAwake:
    def __enter__(self):
        self.on = False
        if os.name == "nt":
            try:
                import ctypes
                f = ctypes.windll.kernel32.SetThreadExecutionState
                f.restype = ctypes.c_uint32
                f.argtypes = [ctypes.c_uint32]
                self.on = f(0x80000001) != 0
            except Exception:
                self.on = False
            print("  keep-awake: %s" % ("ON" if self.on else "FAILED - please set Sleep to 'Never' while this runs"))
        return self
    def __exit__(self, *a):
        if self.on:
            try:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(0x80000000))
            except Exception:
                pass
        return False


def env_record():
    print("=" * 72)
    print("p06_verify7.py  (Erdos #132, worker prompt P06a, task T2: independent pass 3)")
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("uses only: the Python standard library + p03_cert_check.py (no python-flint, no numpy, no engine code)")
    print("code files (content SHA-256):")
    for n in CODE_FILES:
        p = os.path.join(HERE, n)
        if os.path.exists(p):
            print("  %-18s %s" % (n, content_hash(p)))
    print("=" * 72)
    sys.stdout.flush()


def chunk_of(p, nchunk):
    """The pilot's chunk rule, implemented here again: first 48 bits of SHA-256(pattern) mod nchunk."""
    return int(hashlib.sha256(p.encode("ascii")).hexdigest()[:12], 16) % nchunk


# ---------------------------------------------------------------------------
# brute-force canonical forms (own code) for the heredity check
# ---------------------------------------------------------------------------

def _eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


_ORD6 = None


def _orders6():
    global _ORD6
    if _ORD6 is None:
        pairs = [(a, b) for b in range(1, 6) for a in range(b)]
        _ORD6 = [tuple(_eidx(o[a], o[b]) for (a, b) in pairs) for o in itertools.permutations(range(6))]
    return _ORD6


def _first_app(seq):
    m = {}
    return tuple(m.setdefault(c, len(m)) for c in seq)


def canon6(vec):
    best = None
    for ix in _orders6():
        w = _first_app([vec[t] for t in ix])
        if best is None or w < best:
            best = w
    return best


def heredity_part(args):
    """Worker: (list of 7-point patterns, set of L6 strings) -> list of (pattern, j, sub) failures."""
    pats, l6path = args
    low_priority()
    L6 = set(read_patterns(l6path))
    memo = {}
    bad = []
    for s in pats:
        v = tuple(int(c) for c in s)
        for j in range(7):
            pts = [i for i in range(7) if i != j]
            sub = _first_app([v[_eidx(pts[a], pts[b])] for b in range(1, 6) for a in range(b)])
            c = memo.get(sub)
            if c is None:
                c = "".join(str(x) for x in canon6(sub))
                memo[sub] = c
            if c not in L6:
                bad.append((s, j, c))
    return bad


# ---------------------------------------------------------------------------
# certificates
# ---------------------------------------------------------------------------

def _init_worker():
    low_priority()
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)


def check_file(path):
    """Returns (path, [(pattern, ok, message, sha256 of the line, seconds, bytes), ...])."""
    out = []
    with gzip.open(path, "rb") as f:
        for line in f:
            line = line.rstrip(b"\r\n")
            if not line:
                continue
            sha = sha_bytes(line)
            t = time.perf_counter()
            try:
                obj = json.loads(line)
                pat = obj.get("pattern", "?")
                ok, msg = (K.verify_chain_obj(obj) if obj.get("format") == "chain" else K.verify_certificate_obj(obj))
            except Exception as e:
                pat, ok, msg = "?", False, "unreadable certificate: %r" % (e,)
            out.append((pat, bool(ok), str(msg)[:200], sha, time.perf_counter() - t, len(line)))
    return path, out


def chain_selftest(obj, control_pattern):
    V = K.verify_chain_obj
    out = [("genuine (%s, %d steps)" % (obj["pattern"], len(obj["steps"])),) + tuple(V(obj))]
    mid = len(obj["steps"]) // 2
    o = copy.deepcopy(obj); t = o["steps"][mid][2][0][1][0]; t[1] = str(2 * int(t[1]) + 1)
    out.append(("one coefficient in a middle step changed",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"][mid][1] = str(int(o["steps"][mid][1]) + 1)
    out.append(("divisor of a middle step changed",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"][-1][1] = "0"
    out.append(("divisor 0 in the last step",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["gens"].append(["RAB"])
    out.append(("a second Rabinowitsch polynomial",) + tuple(V(o)))
    o = copy.deepcopy(obj)
    for g in o["gens"]:
        if g[0] in ("RAB", "RABQ"):
            g[:] = ["RABQ", [["xx", 2, 1]]]
    if not any(g[0] == "RABQ" for g in o["gens"]):
        o["gens"].append(["RABQ", [["xx", 2, 1]]])
    out.append(("Rabinowitsch factor 'x2 - x1' (not allowed)",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"][3][2][0][0] = ["e", 3]
    out.append(("step refers to itself",) + tuple(V(o)))
    o = copy.deepcopy(obj)
    mg = [g for g in o["gens"] if g[0] == "M"]
    mg[0][2] = [0, 1, 6]
    out.append(("minor with an index outside the 6x6 matrix (column 6)",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["pattern"] = o["pattern"].replace("1", "7", 1)
    out.append(("pattern string with a colour that does not exist",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["pattern"] = o["pattern"][:15]
    out.append(("the same certificate for its own first 6 points (a 6-point pattern)",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["steps"] = o["steps"][:-3]
    out.append(("the last 3 steps removed",) + tuple(V(o)))
    if control_pattern:
        o = copy.deepcopy(obj); o["pattern"] = control_pattern
        out.append(("same certificate for the controls7 pattern %s" % control_pattern,) + tuple(V(o)))
    return out


def run_regen_batches(batches, vdir, workers, ram_gb, time_cap=None):
    regen = os.path.join(HERE, "p06_regen7.py")
    per_mb = max(512, int(ram_gb * 1024 / max(1, workers)))
    procs, results, queue = [], {}, []
    for bid, recs in batches:
        out = os.path.join(vdir, "regen_%s.jsonl.gz" % bid)
        stat = out + ".status.json"
        if os.path.exists(stat) and os.path.exists(out):
            results[bid] = (out, json.load(open(stat)))
            continue
        inp = os.path.join(vdir, "regen_%s.in.jsonl" % bid)
        atomic_write(inp, "".join(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n" for r in recs).encode("ascii"))
        cmd = [sys.executable, regen, "--in", inp, "--out", out, "--log", os.path.join(vdir, "regen_%s.log" % bid), "--ram-mb", str(per_mb)]
        if time_cap is not None:
            cmd += ["--time-cap", str(float(time_cap))]
        queue.append((bid, cmd, out, stat))
    while queue or procs:
        while queue and len(procs) < workers:
            bid, cmd, out, stat = queue.pop(0)
            procs.append((bid, subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT), out, stat))
        time.sleep(0.5)
        still = []
        for bid, pr, out, stat in procs:
            if pr.poll() is None:
                still.append((bid, pr, out, stat))
            elif os.path.exists(stat) and os.path.exists(out):
                results[bid] = (out, json.load(open(stat)))
            else:
                results[bid] = (None, [{"error": "p06_regen7.py failed (exit %s), see its log" % pr.returncode}])
        procs = still
    return results


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=HERE)
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--fresh", action="store_true")
    args = ap.parse_args()
    rd = os.path.abspath(args.dir if os.path.isabs(args.dir) else os.path.join(os.getcwd(), args.dir))
    vdir = os.path.join(rd, "verify7")
    if args.fresh and os.path.isdir(vdir):
        import shutil
        shutil.rmtree(vdir)
    os.makedirs(vdir, exist_ok=True)
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    sys.stdout = Tee(os.path.join(rd, "p06_verify7.log"))
    env_record()
    low_priority()
    fails = []
    def check(cond, msg):
        print(("  [OK]   " if cond else "  [FAIL] ") + msg)
        sys.stdout.flush()
        if not cond:
            fails.append(msg)
        return cond
    summary = {"result": "FAIL", "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    sp = os.path.join(rd, "verify7_summary.json")
    if os.path.exists(sp):
        os.remove(sp)
    T0 = time.time()
    try:
        with KeepAwake():
            check(content_hash(os.path.join(HERE, "p03_cert_check.py")) == P03_CHECK_SHA, "p03_cert_check.py is the unchanged P03 checker")
            cfg = json.load(open(os.path.join(rd, "run_config.json")))
            print("\nrun folder: %s  (mode %s)" % (rd, cfg["mode"]))
            c7 = cfg["c7_path"]
            ch = content_hash(c7)
            check(ch == cfg["c7_content_sha256"], "C7 content hash %s = the hash recorded when the run started" % ch)
            C7 = sorted(read_patterns(c7))
            check(len(C7) == cfg["n_c7"] and len(set(C7)) == len(C7), "|C7| = %d distinct patterns" % len(C7))
            l6 = cfg["l6_path"]
            check(content_hash(l6) == cfg["l6_content_sha256"], "L6_v3 content hash = the hash recorded when the run started")
            nch = int(cfg["nchunk"])
            lim = int(cfg.get("debug_limit") or 0)
            groups = {}
            for p in C7:
                groups.setdefault(chunk_of(p, nch), []).append(p)
            if cfg["mode"] == "pilot":
                uni = sorted(p for j in cfg["pilot_chunks"] for p in (groups.get(j, [])[:lim] if lim else groups.get(j, [])))
                print("  pilot: pattern list recomputed here = chunks %s of %d (SHA-256 rule) -> %d patterns" % (cfg["pilot_chunks"], nch, len(uni)))
            elif lim:
                uni = sorted(p for j in range(nch) for p in groups.get(j, [])[:lim])
            else:
                uni = C7
            uset = set(uni)
            ctrl = cfg["controls_path"]
            check(content_hash(ctrl) == CONTROLS7_SHA, "controls7.txt content hash a44127de...1934")
            controls = read_patterns(ctrl)
            check(len(controls) == 350, "350 positive controls read")
            # self-test
            print("\nSELF-TEST of the checker at n = 7 (tampered certificates must be rejected)")
            fp = os.path.join(HERE, FIXTURE)
            want = open(fp + ".content.sha256", encoding="ascii").read().split()[0] if os.path.exists(fp + ".content.sha256") else None
            selftest_ok = False
            if check(os.path.exists(fp) and want and content_hash(fp) == want, "fixture %s present with its recorded content hash" % FIXTURE):
                obj = json.loads(open(fp, encoding="ascii").read().strip())
                kk = max(obj["pattern"])
                cp = next((c for c in sorted(controls) if max(c) == kk), None)
                res = chain_selftest(obj, cp)
                for name, ok, msg in res:
                    print("    %-66s -> %s (%s)" % (name, "accepted" if ok else "rejected", msg[:48]))
                selftest_ok = res[0][1] and not any(r[1] for r in res[1:]) and len(obj["pattern"]) == 21
                check(selftest_ok, "the checker accepts the genuine level-7 certificate and rejects all %d tampered versions" % (len(res) - 1))
            # stored certificates
            cdir = os.path.join(rd, "certs7")
            files = sorted(os.path.join(cdir, f) for f in os.listdir(cdir) if f.endswith(".jsonl.gz")) if os.path.isdir(cdir) else []
            print("\nSTORED CERTIFICATES: %d files in certs7\\ (%.3f GB)" % (len(files), sum(os.path.getsize(f) for f in files) / 1e9))
            def stamp(f):
                st = os.stat(f)
                return [st.st_size, st.st_mtime_ns]
            def saved(f):
                pj = os.path.join(vdir, os.path.basename(f) + ".json")
                if not os.path.exists(pj):
                    return None
                d = json.load(open(pj))
                return d["results"] if isinstance(d, dict) and d.get("stamp") == stamp(f) else None
            todo = [f for f in files if saved(f) is None]
            print("  checking %d files (%d already checked earlier), %d worker processes" % (len(todo), len(files) - len(todo), args.workers))
            sys.stdout.flush()
            if todo:
                import multiprocessing as mp
                t0 = time.time()
                last = time.time()
                nd = 0
                with mp.get_context("spawn").Pool(processes=min(args.workers, len(todo)), initializer=_init_worker, maxtasksperchild=4) as pool:
                    for path, out in pool.imap_unordered(check_file, todo):
                        atomic_write(os.path.join(vdir, os.path.basename(path) + ".json"),
                                     json.dumps({"stamp": stamp(path), "results": out}, separators=(",", ":")).encode("ascii"))
                        nd += 1
                        if time.time() - last >= 120:
                            last = time.time()
                            print("  [%s pass3] %d / %d files, %.0f s" % (time.strftime("%H:%M"), nd, len(todo), time.time() - t0))
                            sys.stdout.flush()
            verified, failed, shas = {}, [], {}
            dup, cpu_check, nstored = 0, 0.0, 0
            for f in files:
                out = saved(f)
                if out is None:
                    raise RuntimeError("no check result for %s" % f)
                for pat, ok, msg, sha, t, nb in out:
                    cpu_check += t
                    if ok:
                        dup += pat in verified
                        verified[pat] = "stored"
                        shas[pat] = sha
                        nstored += 1
                    else:
                        failed.append((pat, os.path.basename(f), msg))
            print("  stored certificates: %d accepted, %d rejected, check CPU time %.0f s" % (nstored, len(failed), cpu_check))
            check(not failed, "every stored certificate is accepted by the checker")
            for x in failed[:10]:
                print("    REJECTED: %s in %s: %s" % x)
            mism, nrec = 0, 0
            rdir = os.path.join(rd, "res7")
            for fn in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
                if fn.endswith(".jsonl.gz"):
                    for line in gzip.open(os.path.join(rdir, fn), "rb"):
                        o = json.loads(line)
                        r = o["r"]
                        if r.get("status") == "kill" and r.get("stored") == "full":
                            nrec += 1
                            mism += shas.get(o["p"]) != r.get("cert_sha256")
            check(mism == 0, "every stored certificate has the content hash recorded when the kill was made (%d compared)" % nrec)
            # recipes
            rp = os.path.join(rd, "recipes7.jsonl")
            recipes = [json.loads(l) for l in open(rp, encoding="ascii") if l.strip()] if os.path.exists(rp) else []
            print("\nRECIPES (kills whose certificate was not stored): %d" % len(recipes))
            cpu_regen, nrec_ok = 0.0, 0
            if recipes:
                bs = max(1, min(10, -(-len(recipes) // args.workers)))
                batches = [("b%05d" % (i // bs), recipes[i:i + bs]) for i in range(0, len(recipes), bs)]
                todo_b = [b for b in batches if not os.path.exists(os.path.join(vdir, "recipes_%s.json" % b[0]))]
                print("  %d batches of up to %d; %d still to do; regenerating with p06_regen7.py (separate engine processes)" % (len(batches), bs, len(todo_b)))
                sys.stdout.flush()
                t0 = time.time()
                for i in range(0, len(todo_b), 4 * args.workers):
                    group = todo_b[i:i + 4 * args.workers]
                    got = run_regen_batches(group, vdir, args.workers, args.ram_gb)
                    outs = [got[b][0] for b, _ in group if got[b][0]]
                    checked = {}
                    if outs:
                        import multiprocessing as mp
                        with mp.get_context("spawn").Pool(processes=min(args.workers, len(outs)), initializer=_init_worker, maxtasksperchild=4) as pool:
                            for path, out in pool.imap_unordered(check_file, outs):
                                checked[path] = out
                    for bid, recs in group:
                        out, stl = got[bid]
                        res, bypat = [], {}
                        if out:
                            for pat, ok, msg, sha, t, nb in checked.get(out, []):
                                bypat[pat] = (ok, msg, sha, t)
                        tregen = {s.get("pattern"): s.get("t", 0.0) for s in stl if isinstance(s, dict)}
                        for r in recs:
                            p = r["pattern"]
                            if p in bypat:
                                ok, msg, sha, t = bypat[p]
                                good = ok and sha == r["cert_sha256"]
                                res.append([p, good, msg if not ok else ("content hash differs from the recipe" if not good else msg), sha, t, tregen.get(p, 0.0)])
                            else:
                                res.append([p, False, "not regenerated", None, 0.0, tregen.get(p, 0.0)])
                        atomic_write(os.path.join(vdir, "recipes_%s.json" % bid), json.dumps(res).encode("ascii"))
                        if out and os.path.exists(out):
                            os.remove(out)
                    print("  [%s pass3 recipes] %d / %d batches, %.0f s" % (time.strftime("%H:%M"), min(i + len(group), len(todo_b)), len(todo_b), time.time() - t0))
                    sys.stdout.flush()
                rfail = []
                for bid, recs in batches:
                    for p, good, msg, sha, t, tr in json.load(open(os.path.join(vdir, "recipes_%s.json" % bid))):
                        cpu_regen += float(tr) + float(t)
                        if good:
                            dup += p in verified
                            verified[p] = "recipe"
                            nrec_ok += 1
                        else:
                            rfail.append((p, msg, sha))
                print("  recipes: %d regenerated, checked and hash-matched; %d failed; CPU %.0f s" % (nrec_ok, len(rfail), cpu_regen))
                for x in rfail[:10]:
                    print("    RECIPE FAILED: %s: %s (hash %s)" % x)
                check(not rfail, "every recipe regenerates a certificate that the checker accepts, with the recorded content hash")
                r0 = min(recipes, key=lambda r: (int(r.get("cert_gz_bytes") or 0), r["pattern"]))
                print("  recipe self-test (on the smallest recipe, %s, method %s; at most 120 s per tampered recipe):" % (r0["pattern"], r0["method"]))
                t1r = dict(r0)
                if r0.get("factors"):
                    t1r["factors"] = r0["factors"][1:] if len(r0["factors"]) > 1 else r0["factors"] + [["x", 1]] if ["x", 1] not in r0["factors"] else [["x1", 1]]
                    lab1 = "recipe with a changed Rabinowitsch factor list"
                else:
                    t1r["method"] = "replay-normal-RAB-p2" if r0["method"] != "replay-normal-RAB-p2" else "replay-normal-RAB"
                    lab1 = "recipe with another method"
                t2r = dict(r0)
                t2r["cert_sha256"] = ("0" if r0["cert_sha256"][0] != "0" else "1") + r0["cert_sha256"][1:]
                got = run_regen_batches([("selftest_a", [t1r]), ("selftest_b", [t2r])], vdir, 2, args.ram_gb, time_cap=120.0)
                rej = []
                for bid, tr in (("selftest_a", t1r), ("selftest_b", t2r)):
                    out, stl = got[bid]
                    acc = False
                    if out and os.path.exists(out):
                        _, lst = check_file(out)
                        acc = any(ok and sha == tr["cert_sha256"] and pat == tr["pattern"] for pat, ok, msg, sha, t, nb in lst)
                    rej.append(not acc)
                    for x in (out, (out or "") + ".status.json", os.path.join(vdir, "regen_%s.in.jsonl" % bid)):
                        if x and os.path.exists(x):
                            os.remove(x)
                print("    %-56s -> %s" % (lab1, "rejected" if rej[0] else "ACCEPTED"))
                print("    %-56s -> %s" % ("recipe with a wrong certificate hash", "rejected" if rej[1] else "ACCEPTED"))
                check(all(rej), "tampered recipes are rejected")
            # kill list and L7
            print("\nKILL LIST AND L7 (recomputed here)")
            kills = sorted(verified)
            outside = [p for p in kills if p not in uset]
            check(not outside, "every verified kill is a pattern of the list (%d outside)" % len(outside))
            check(dup == 0, "no pattern is killed twice")
            ck = [c for c in controls if c in verified]
            check(not ck, "no positive control has a verified kill")
            kset = set(kills)
            L7 = [p for p in uni if p not in kset]
            hk = write_patterns(os.path.join(vdir, "kills7_check.txt.gz"), kills)
            hl = write_patterns(os.path.join(vdir, "L7_check.txt"), L7)
            print("  verified kills: %d   content SHA-256 %s" % (len(kills), hk))
            print("  L7 = list minus kills: %d   content SHA-256 %s" % (len(L7), hl))
            t1k, t1l = os.path.join(rd, "kills7.txt.gz"), os.path.join(rd, "L7.txt")
            hk1 = content_hash(t1k) if os.path.exists(t1k) else None
            hl1 = content_hash(t1l) if os.path.exists(t1l) else None
            print("  p06_rank7's kills7.txt.gz: content SHA-256 %s" % hk1)
            print("  p06_rank7's L7.txt       : content SHA-256 %s" % hl1)
            check(hk == hk1, "kill list: identical content hash")
            check(hl == hl1, "L7: identical content hash")
            # heredity
            print("\nHEREDITY CHECK: every 6-point sub-pattern of every L7 pattern (canonical form by brute force) is in L6_v3")
            t0 = time.time()
            W = max(1, args.workers)
            parts = [(L7[i::W], l6) for i in range(W) if L7[i::W]]
            bad = []
            if parts:
                import multiprocessing as mp
                with mp.get_context("spawn").Pool(processes=len(parts), initializer=_init_worker) as pool:
                    for b in pool.imap_unordered(heredity_part, parts):
                        bad.extend(b)
            print("  %d patterns x 7 sub-patterns checked in %.0f s; failures: %d %s" % (len(L7), time.time() - t0, len(bad), bad[:3]))
            her = "PASS" if not bad else "FAIL"
            check(not bad, "heredity: all %d sub-patterns are in L6_v3" % (7 * len(L7)))
            loaded = [m for m in FORBIDDEN_MODULES if m in sys.modules]
            check(not loaded, "no engine module was loaded by this program (%s)" % (loaded or "none"))
            summary.update(n_kills=len(kills), n_stored_ok=nstored, n_recipe_ok=nrec_ok, n_recipes=len(recipes), n_failed=len(failed),
                           n_L7=len(L7), kills_content_sha256=hk, L7_content_sha256=hl, cpu_check_s=cpu_check, cpu_regen_s=cpu_regen,
                           selftest_ok=selftest_ok, heredity=her, wall_s=time.time() - T0, workers=args.workers)
    except KeyboardInterrupt:
        print("\nInterrupted (Ctrl+C). Run the same command again to continue.")
        print("RESULT: FAIL interrupted")
        return 130
    except Exception as e:
        import traceback
        traceback.print_exc()
        fails.append("exception %r" % (e,))
    summary["result"] = "PASS" if not fails else "FAIL"
    summary["fails"] = fails
    atomic_write(sp, (json.dumps(summary, indent=1, sort_keys=True) + "\n").encode("ascii"))
    print("\nTotal runtime: %.1f s" % (time.time() - T0))
    print("RESULT: PASS" if not fails else "RESULT: FAIL " + "; ".join(fails[:3]))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
