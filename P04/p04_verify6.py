# -*- coding: utf-8 -*-
"""
p04_verify6.py   (Erdos #132, worker prompt P04, task T2)  --  independent pass 3

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
It re-checks, independently, every kill of the level-6 run.

* It uses ONLY the Python standard library and p03_cert_check.py (the small
  checker that rebuilds every equation from the pattern string and multiplies
  everything out with exact Python integers).  It never imports python-flint,
  p03_core, p04_engine or any other engine code.  (At the end it checks that
  none of them was loaded.)
* Every stored certificate (certs6\\*.jsonl.gz) is checked in separate worker
  processes.
* For a kill stored as a RECIPE (storage policy S3: certificates larger than
  300 KB gzip are not kept), it runs p04_regen6.py -- the engine -- as a
  SEPARATE program to re-create the certificate text, then checks that text
  here with the checker and compares its SHA-256 with the hash recorded when
  the kill was made.  Both must match.
* It recomputes the kill list (patterns with a verified certificate) and
  L6 = C6 minus the kill list by itself, and compares their CONTENT hashes
  with kills6.txt.gz and L6.txt written by p04_rank6.py.  Any difference is a
  fatal error.
* It also runs a self-test: tampered certificates must be rejected.

Commands (Anaconda Prompt, env c7, in the P04 folder):
    python p04_verify6.py                 re-check the full run in this folder
    python p04_verify6.py --dir pilot     re-check the pilot
    add --fresh to forget earlier results and check everything again
p04_rank6.py runs this automatically as pass 3.  Resumable (results per
certificate file are kept in verify6\\, with the file's size and time stamp;
a file that changed is checked again).  The last line is RESULT: PASS or
RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, hashlib, argparse, subprocess, platform, zlib, copy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_cert_check as K

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

EXPECTED_C6 = "8f8e837962dae215cd9faecc5e96b69b1794e85b35f06f78690f08ac35010aba"
N_C6 = 537230
FORBIDDEN_MODULES = ("flint", "p03_core", "p04_engine", "p04_rank6", "p04_regen6", "sympy")
CODE_FILES = ("p04_verify6.py", "p03_cert_check.py", "p04_regen6.py", "p04_engine.py", "p03_core.py")


# ---------------------------------------------------------------------------
# own small helpers (deliberately NOT shared with p04_engine)
# ---------------------------------------------------------------------------

def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def content_hash(path):
    """SHA-256 of the uncompressed text with LF line endings."""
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


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_patterns(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        txt = f.read().decode("ascii").replace("\r\n", "\n")
    return [s for s in txt.split("\n") if s and not s.startswith("#")]


def atomic_write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    for i in range(20):                  # Windows: a virus scanner may hold a new file for a moment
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
    """Windows: no sleep while this runs (standalone use; p04_rank6 also does this)."""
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
    print("p04_verify6.py  (Erdos #132, worker prompt P04, task T2: independent pass 3)")
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("uses only: the Python standard library + p03_cert_check.py (no python-flint, no engine code)")
    print("code files (content SHA-256 / file SHA-256):")
    for n in CODE_FILES:
        p = os.path.join(HERE, n)
        if os.path.exists(p):
            print("  %-18s content %s  file %s" % (n, content_hash(p), file_hash(p)))
    src, txt = "installed distributions (importlib.metadata, like pip freeze)", ""
    exe = os.environ.get("CONDA_EXE")
    if exe and os.path.exists(exe):
        try:
            r = subprocess.run([exe, "list", "-p", sys.prefix], capture_output=True, text=True, timeout=180)
            if r.returncode == 0 and r.stdout.strip():
                src, txt = "conda list -p " + sys.prefix, r.stdout.rstrip()
        except Exception:
            pass
    if not txt:
        try:
            from importlib import metadata
            txt = "\n".join(sorted({"%s==%s" % (d.metadata["Name"], d.version) for d in metadata.distributions()
                                    if d.metadata["Name"]}, key=str.lower))
        except Exception as e:
            txt = repr(e)
    print("package list (%s):" % src)
    for line in txt.splitlines():
        print("  | " + line)
    print("=" * 72)
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# worker: check every certificate of one file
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
                if obj.get("format") == "chain":
                    ok, msg = K.verify_chain_obj(obj)
                else:
                    ok, msg = K.verify_certificate_obj(obj)
            except Exception as e:
                pat, ok, msg = "?", False, "unreadable certificate: %r" % (e,)
            out.append((pat, bool(ok), str(msg)[:200], sha, time.perf_counter() - t, len(line)))
    return path, out


# ---------------------------------------------------------------------------
# self-test: tampered certificates must FAIL
# ---------------------------------------------------------------------------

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
    if mg:
        mg[0][2] = [0, 1, 5]
        out.append(("minor with an index outside the 5x5 matrix",) + tuple(V(o)))
    o = copy.deepcopy(obj); o["pattern"] = o["pattern"].replace("1", "7", 1)
    out.append(("pattern string with a colour that does not exist",) + tuple(V(o)))
    if control_pattern:
        o = copy.deepcopy(obj); o["pattern"] = control_pattern
        out.append(("same certificate for exact planar control %s" % control_pattern,) + tuple(V(o)))
    return out


# ---------------------------------------------------------------------------
# recipes: regenerate in separate engine processes, then check here
# ---------------------------------------------------------------------------

def run_regen_batches(batches, vdir, workers, ram_gb, time_cap=None):
    """batches: list of (batch_id, [recipe, ...]).  Runs p04_regen6.py for every
    batch that has no output yet (at most `workers` at a time).  time_cap: seconds
    per recipe (None = p04_regen6's default); a cap can only stop a regeneration,
    and a stopped one counts as NOT regenerated.  Returns
    {batch_id: (out_path, status_list)}."""
    regen = os.path.join(HERE, "p04_regen6.py")
    per_mb = max(512, int(ram_gb * 1024 / max(1, workers)))
    procs = []
    results = {}
    queue = []
    for bid, recs in batches:
        out = os.path.join(vdir, "regen_%s.jsonl.gz" % bid)
        stat = out + ".status.json"
        if os.path.exists(stat) and os.path.exists(out):
            results[bid] = (out, json.load(open(stat)))
            continue
        inp = os.path.join(vdir, "regen_%s.in.jsonl" % bid)
        atomic_write(inp, "".join(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n" for r in recs).encode("ascii"))
        cmd = [sys.executable, regen, "--in", inp, "--out", out, "--log", os.path.join(vdir, "regen_%s.log" % bid),
               "--ram-mb", str(per_mb)]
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
                results[bid] = (None, [{"error": "p04_regen6.py failed (exit %s), see its log" % pr.returncode}])
        procs = still
    return results


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=HERE, help="run folder (default: this folder; the pilot is 'pilot')")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--c6", default=None)
    ap.add_argument("--controls", default=None)
    ap.add_argument("--fresh", action="store_true", help="forget earlier results in verify6\\ and check everything again")
    args = ap.parse_args()
    rd = os.path.abspath(args.dir if os.path.isabs(args.dir) else os.path.join(os.getcwd(), args.dir))
    vdir = os.path.join(rd, "verify6")
    if args.fresh and os.path.isdir(vdir):
        import shutil
        shutil.rmtree(vdir)
    os.makedirs(vdir, exist_ok=True)
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    sys.stdout = Tee(os.path.join(rd, "p04_verify6.log"))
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
    sp = os.path.join(rd, "verify6_summary.json")
    if os.path.exists(sp):
        os.remove(sp)
    T0 = time.time()
    try:
        with KeepAwake():
            cfg = json.load(open(os.path.join(rd, "run_config.json")))
            print("\nrun folder: %s  (mode %s)" % (rd, cfg["mode"]))
            # 1. pattern list
            c6 = args.c6 or cfg["c6_path"]
            if not os.path.exists(c6):
                c6 = os.path.join(HERE, "..", "P03", "C6.txt.gz")
            ch = content_hash(c6)
            print("  C6.txt.gz: content SHA-256 %s  (local file hash %s)" % (ch, file_hash(c6)))
            if not check(ch == EXPECTED_C6, "C6 content hash is the expected 8f8e8379...0aba"):
                raise SystemExit
            C6 = sorted(read_patterns(c6))
            check(len(C6) == N_C6 and len(set(C6)) == N_C6, "|C6| = 537,230 distinct patterns")
            nch = int(cfg["nchunk"])
            lim = int(cfg.get("debug_limit") or 0)
            if lim:
                print("  DEBUG: chunks limited to %d patterns each (sandbox testing only)" % lim)
            if cfg["mode"] == "pilot":
                uni = sorted(p for j in cfg["pilot_chunks"] for p in (C6[j::nch][:lim] if lim else C6[j::nch]))
                print("  pilot: pattern list recomputed here = chunks %s of %d (every %d-th pattern) -> %d patterns"
                      % (cfg["pilot_chunks"], nch, nch, len(uni)))
            elif lim:
                uni = sorted(p for j in range(nch) for p in C6[j::nch][:lim])
            else:
                uni = C6
            uset = set(uni)
            ctrl = args.controls or cfg["controls_path"]
            if not os.path.exists(ctrl):
                ctrl = os.path.join(HERE, "..", "P03", "controls6.txt")
            controls = [l.split()[0] for l in open(ctrl, encoding="ascii") if l.strip()]
            check(len(controls) == 341, "341 positive controls read")
            # 2. stored certificates
            cdir = os.path.join(rd, "certs6")
            files = sorted(os.path.join(cdir, f) for f in os.listdir(cdir) if f.endswith(".jsonl.gz")) if os.path.isdir(cdir) else []
            print("\nSTORED CERTIFICATES: %d files in certs6\\ (%.3f GB)" % (len(files), sum(os.path.getsize(f) for f in files) / 1e9))
            # self-test first (needs one genuine level-6 chain certificate)
            print("\nSELF-TEST of the checker (tampered certificates must be rejected)")
            st_obj = None
            for fpath in files:
                with gzip.open(fpath, "rb") as f:
                    for line in f:
                        if len(line) > 2_000_000:
                            continue
                        o = json.loads(line)
                        if (o.get("format") == "chain" and 20 <= len(o["steps"]) <= 3000
                                and any(g[0] in ("RAB", "RABQ") for g in o["gens"])):
                            st_obj = o
                            break
                if st_obj:
                    break
            selftest_ok = None
            if st_obj:
                kk = max(st_obj["pattern"])
                cp = next((c for c in controls if max(c) == kk), None)
                res = chain_selftest(st_obj, cp)
                for name, ok, msg in res:
                    print("    %-58s -> %s (%s)" % (name, "accepted" if ok else "rejected", msg[:52]))
                selftest_ok = res[0][1] and not any(r[1] for r in res[1:])
                check(selftest_ok, "the checker accepts the genuine certificate and rejects all %d tampered versions" % (len(res) - 1))
            else:
                print("    (no suitable certificate found; self-test skipped)")
            def stamp(f):
                st = os.stat(f)
                return [st.st_size, st.st_mtime_ns]
            def saved(f):
                """Results saved by an earlier (interrupted) run, if the file has not changed since."""
                pj = os.path.join(vdir, os.path.basename(f) + ".json")
                if not os.path.exists(pj):
                    return None
                d = json.load(open(pj))
                if not isinstance(d, dict) or d.get("stamp") != stamp(f):
                    return None
                return d["results"]
            todo = [f for f in files if saved(f) is None]
            print("\n  checking %d files (%d already checked earlier), %d worker processes" % (len(todo), len(files) - len(todo), args.workers))
            sys.stdout.flush()
            if todo:
                import multiprocessing as mp
                ctx = mp.get_context("spawn")
                t0 = time.time()
                last = time.time()
                ndone = 0
                with ctx.Pool(processes=min(args.workers, len(todo)), initializer=_init_worker, maxtasksperchild=8) as pool:
                    for path, out in pool.imap_unordered(check_file, todo):
                        atomic_write(os.path.join(vdir, os.path.basename(path) + ".json"),
                                     json.dumps({"stamp": stamp(path), "results": out}, separators=(",", ":")).encode("ascii"))
                        ndone += 1
                        if time.time() - last >= 120:
                            last = time.time()
                            el = time.time() - t0
                            print("  [%s pass3] %d / %d files, %.0f s, ETA %.0f min"
                                  % (time.strftime("%H:%M"), ndone, len(todo), el, el / ndone * (len(todo) - ndone) / 60.0))
                            sys.stdout.flush()
            verified = {}
            failed = []
            dup = 0
            cpu_check = 0.0
            nstored = 0
            shas = {}
            for f in files:
                out = saved(f)
                if out is None:
                    raise RuntimeError("no check result for %s" % f)
                for pat, ok, msg, sha, t, nb in out:
                    cpu_check += t
                    if ok:
                        if pat in verified:
                            dup += 1
                        verified[pat] = "stored"
                        shas[pat] = sha
                        nstored += 1
                    else:
                        failed.append((pat, os.path.basename(f), msg))
            print("  stored certificates: %d accepted, %d rejected, check CPU time %.0f s" % (nstored, len(failed), cpu_check))
            check(not failed, "every stored certificate is accepted by the checker")
            for x in failed[:10]:
                print("    REJECTED: %s in %s: %s" % x)
            check(dup == 0, "no pattern has two stored certificates")
            # cross-check with the content hashes recorded when the kills were made
            mism = 0
            rdir = os.path.join(rd, "res6")
            nrec = 0
            if os.path.isdir(rdir):
                for fn in sorted(os.listdir(rdir)):
                    if fn.endswith(".jsonl.gz"):
                        for line in gzip.open(os.path.join(rdir, fn), "rb"):
                            o = json.loads(line)
                            r = o["r"]
                            if r.get("status") == "kill" and r.get("stored") == "full":
                                nrec += 1
                                if shas.get(o["p"]) != r.get("cert_sha256"):
                                    mism += 1
            check(mism == 0, "every stored certificate has the content hash recorded when the kill was made (%d compared)" % nrec)
            # 3. recipes
            rp = os.path.join(rd, "recipes6.jsonl")
            recipes = [json.loads(l) for l in open(rp, encoding="ascii") if l.strip()] if os.path.exists(rp) else []
            print("\nRECIPES (kills whose certificate was not stored): %d" % len(recipes))
            cpu_regen = 0.0
            nrec_ok = 0
            if recipes:
                bs = max(1, min(25, -(-len(recipes) // args.workers)))
                batches = [("b%05d" % (i // bs), recipes[i:i + bs]) for i in range(0, len(recipes), bs)]
                todo_b = [b for b in batches if not os.path.exists(os.path.join(vdir, "recipes_%s.json" % b[0]))]
                print("  %d batches of up to %d; %d still to do; regenerating with p04_regen6.py (separate engine processes)"
                      % (len(batches), bs, len(todo_b)))
                sys.stdout.flush()
                t0 = time.time()
                for i in range(0, len(todo_b), 4 * args.workers):
                    group = todo_b[i:i + 4 * args.workers]
                    got = run_regen_batches(group, vdir, args.workers, args.ram_gb)
                    outs = [got[b][0] for b, _ in group if got[b][0]]
                    checked = {}
                    if outs:
                        import multiprocessing as mp
                        with mp.get_context("spawn").Pool(processes=min(args.workers, len(outs)), initializer=_init_worker,
                                                          maxtasksperchild=8) as pool:
                            for path, out in pool.imap_unordered(check_file, outs):
                                checked[path] = out
                    for bid, recs in group:
                        out, stl = got[bid]
                        res = []
                        bypat = {}
                        if out:
                            for pat, ok, msg, sha, t, nb in checked.get(out, []):
                                bypat[pat] = (ok, msg, sha, t)
                        tregen = {s.get("pattern"): s.get("t", 0.0) for s in stl if isinstance(s, dict)}
                        for r in recs:
                            p = r["pattern"]
                            if p in bypat:
                                ok, msg, sha, t = bypat[p]
                                good = ok and sha == r["cert_sha256"]
                                why = msg if not ok else ("content hash differs from the recipe" if not good else msg)
                                res.append([p, good, why, sha, t, tregen.get(p, 0.0)])
                            else:
                                res.append([p, False, "not regenerated", None, 0.0, tregen.get(p, 0.0)])
                        atomic_write(os.path.join(vdir, "recipes_%s.json" % bid), json.dumps(res).encode("ascii"))
                        if out and os.path.exists(out):
                            os.remove(out)           # the regenerated text is not kept (it was checked)
                    print("  [%s pass3 recipes] %d / %d batches, %.0f s" % (time.strftime("%H:%M"), min(i + len(group), len(todo_b)),
                                                                           len(todo_b), time.time() - t0))
                    sys.stdout.flush()
                rfail = []
                for bid, recs in batches:
                    for p, good, msg, sha, t, tr in json.load(open(os.path.join(vdir, "recipes_%s.json" % bid))):
                        cpu_regen += float(tr) + float(t)
                        if good:
                            if p in verified:
                                dup += 1
                            verified[p] = "recipe"
                            nrec_ok += 1
                        else:
                            rfail.append((p, msg, sha))
                print("  recipes: %d regenerated, checked and hash-matched; %d failed; CPU %.0f s" % (nrec_ok, len(rfail), cpu_regen))
                for x in rfail[:10]:
                    print("    RECIPE FAILED: %s: %s (hash %s)" % x)
                check(not rfail, "every recipe regenerates a certificate that the checker accepts, with the recorded content hash")
                # tampered recipes must not pass
                # The smallest recipe (deterministic choice).  The tampered versions get a 120 s cap per
                # regeneration: a cap only stops the run, and a stopped run produces no certificate (= rejected).
                r0 = min(recipes, key=lambda r: (int(r.get("cert_gz_bytes") or 0), r["pattern"]))
                print("  recipe self-test (on the smallest recipe, %s; at most 120 s per tampered recipe):" % r0["pattern"])
                t1 = dict(r0)
                t1["factors"] = r0["factors"][1:] if r0["factors"] else [["x", 1]]
                t2 = dict(r0)
                t2["cert_sha256"] = ("0" if r0["cert_sha256"][0] != "0" else "1") + r0["cert_sha256"][1:]
                got = run_regen_batches([("selftest_a", [t1]), ("selftest_b", [t2])], vdir, 2, args.ram_gb, time_cap=120.0)
                rej = []
                for bid, tr in (("selftest_a", t1), ("selftest_b", t2)):
                    out, stl = got[bid]
                    acc = False
                    if out and os.path.exists(out):
                        _, lst = check_file(out)
                        acc = any(ok and sha == tr["cert_sha256"] and pat == tr["pattern"] for pat, ok, msg, sha, t, nb in lst)
                    rej.append(not acc)
                    for x in (out, (out or "") + ".status.json", os.path.join(vdir, "regen_%s.in.jsonl" % bid)):
                        if x and os.path.exists(x):
                            os.remove(x)
                print("    recipe with one Rabinowitsch factor removed/added       -> %s" % ("rejected" if rej[0] else "ACCEPTED"))
                print("    recipe with a wrong certificate hash                    -> %s" % ("rejected" if rej[1] else "ACCEPTED"))
                check(all(rej), "tampered recipes are rejected")
            # 4. kill list and L6
            print("\nKILL LIST AND L6 (recomputed here)")
            kills = sorted(verified)
            outside = [p for p in kills if p not in uset]
            check(not outside, "every verified kill is a pattern of the list (%d outside)" % len(outside))
            check(dup == 0, "no pattern is killed twice")
            ck = [c for c in controls if c in verified]
            check(not ck, "no positive control has a verified kill")
            kset = set(kills)
            L6 = [p for p in uni if p not in kset]
            hk = write_patterns(os.path.join(vdir, "kills6_check.txt.gz"), kills)
            hl = write_patterns(os.path.join(vdir, "L6_check.txt"), L6)
            print("  verified kills: %d   content SHA-256 %s" % (len(kills), hk))
            print("  L6 = list minus kills: %d   content SHA-256 %s" % (len(L6), hl))
            t1k = os.path.join(rd, "kills6.txt.gz")
            t1l = os.path.join(rd, "L6.txt")
            hk1 = content_hash(t1k) if os.path.exists(t1k) else None
            hl1 = content_hash(t1l) if os.path.exists(t1l) else None
            print("  p04_rank6's kills6.txt.gz: content SHA-256 %s (local file hash %s)" % (hk1, file_hash(t1k) if hk1 else None))
            print("  p04_rank6's L6.txt       : content SHA-256 %s" % hl1)
            check(hk == hk1, "kill list: identical content hash")
            check(hl == hl1, "L6: identical content hash")
            loaded = [m for m in FORBIDDEN_MODULES if m in sys.modules]
            check(not loaded, "no engine module was loaded by this program (%s)" % (loaded or "none"))
            summary.update(n_kills=len(kills), n_stored_ok=nstored, n_recipe_ok=nrec_ok, n_recipes=len(recipes),
                           n_failed=len(failed), n_L6=len(L6), kills_content_sha256=hk, L6_content_sha256=hl,
                           cpu_check_s=cpu_check, cpu_regen_s=cpu_regen, selftest_ok=selftest_ok,
                           wall_s=time.time() - T0, workers=args.workers)
    except SystemExit:
        pass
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
