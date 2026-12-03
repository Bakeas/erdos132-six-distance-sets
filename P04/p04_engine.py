# -*- coding: utf-8 -*-
"""
p04_engine.py  --  engine-side helpers for P04 (Erdos #132, worker project)

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What is in here (plain words)
-----------------------------
This file is used by p04_rank6.py (the production run) and p04_regen6.py
(re-creates a certificate from a recipe).  It is NOT used by p04_verify6.py,
the independent re-check, which only uses p03_cert_check.py.

1. Hashes.  From P04 on, every hash that is compared between machines is a
   CONTENT hash: SHA-256 of the uncompressed ASCII text with LF line endings.
   The SHA-256 of a .gz file itself (its "file hash") depends on the zlib
   build that compressed it, so it is only a LOCAL integrity check.
2. Environment record for the logs (Python, libraries, zlib, package list,
   SHA-256 of every code file).
3. Keep-awake on Windows (SetThreadExecutionState), released at the end.
4. The worker pool of P03 (p03_core.Pool, already run on Bakeas's PC) with two
   small additions: workers also know the P04 tasks, and tasks can be fed
   one by one from a function (so 537,230 tasks never sit in memory at once).
5. The P04 tasks that run inside the workers:
     p04_pipe   the certified pipeline of P03 (p03_core.task_pipeline6);
                the certificate text is returned gzip-compressed (mtime 0),
                together with its content hash;
     p04_modp   complete Groebner bases modulo extra primes (survivor audit);
   plus regen_certificate(), which re-runs the exact Q stage of the pipeline
   for a recipe (pattern + Rabinowitsch factor list).

Nothing in this file uses floating-point numbers to decide anything; times and
memory sizes are only measured and reported.
"""

import sys, os, time, json, gzip, hashlib, platform, subprocess, shutil, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_core as C            # the P03 engine (unchanged copy, hash recorded in every log)

# ---------------------------------------------------------------------------
# 0. constants shared by the P04 scripts
# ---------------------------------------------------------------------------

N_C6 = 537230                      # SzO Table 9, #CGM at n = 6
SZO_L6 = 20229                     # SzO Table 9, "#CGM up to (5)" at n = 6
C6_CONTENT_SHA256 = "8f8e837962dae215cd9faecc5e96b69b1794e85b35f06f78690f08ac35010aba"
NCHUNK = 1075                      # C6 is split into 1075 chunks of 499 or 500 patterns
PILOT_CHUNKS = (0, 537)            # the 2 fixed chunks of the pilot (500 patterns each)
TRIAGE_PRIME = C.TRIAGE_PRIME      # 2^61 - 1 (pass 1 and pass 2 triage)
AUDIT_PRIMES = (4611686018427387847, 9223372036854775783)   # 2^62 - 57 and 2^63 - 25 (pass 4)
ENGINE_TAG = "P03 pipeline6 (modp 2^61-1 triage -> factor search -> Q 'normal' Buchberger -> chain cert)"

# code files whose content hashes go into every log and every recipe
CODE_FILES = ("p03_core.py", "p03_cert_check.py", "p04_engine.py", "p04_rank6.py",
              "p04_verify6.py", "p04_regen6.py", "p04_hashes.py")
# the files that determine a certificate (recorded in every recipe)
RECIPE_CODE_FILES = ("p03_core.py", "p04_engine.py")


# ---------------------------------------------------------------------------
# 1. hashes
# ---------------------------------------------------------------------------

def content_bytes(path):
    """Uncompressed bytes of a file (.gz is decompressed; several gzip members
    are fine), with CRLF turned into LF."""
    if path.endswith(".gz"):
        with gzip.open(path, "rb") as f:
            data = f.read()
    else:
        with open(path, "rb") as f:
            data = f.read()
    return data.replace(b"\r\n", b"\n")


def content_hash(path):
    """CONTENT hash: SHA-256 of the uncompressed ASCII text, LF line endings.
    This is the hash to compare between machines."""
    h = hashlib.sha256()
    if path.endswith(".gz"):
        # streamed, so a multi-GB file does not need to fit in memory
        with gzip.open(path, "rb") as f:
            carry = b""
            for block in iter(lambda: f.read(1 << 22), b""):
                block = carry + block
                carry = b""
                if block.endswith(b"\r"):
                    carry, block = b"\r", block[:-1]
                h.update(block.replace(b"\r\n", b"\n"))
            h.update(carry)
        return h.hexdigest()
    return hashlib.sha256(content_bytes(path)).hexdigest()


def file_hash(path):
    """SHA-256 of the file bytes as stored on disk.  For .gz files this is a
    LOCAL integrity check only (it depends on the zlib build)."""
    return C.sha256_file(path)


def text_hash(txt):
    return hashlib.sha256(txt.encode("ascii")).hexdigest()


def list_text(lines):
    return "".join(s + "\n" for s in lines)


def list_hash(lines):
    """Content hash of a list written with write_list (one item per line, LF)."""
    return hashlib.sha256(list_text(lines).encode("ascii")).hexdigest()


def hash_line(path):
    """'content <hash>   (local file <hash>)' for logs."""
    ch = content_hash(path)
    fh = file_hash(path)
    if path.endswith(".gz"):
        return "content SHA-256 %s   (local .gz file hash %s, not comparable across machines)" % (ch, fh)
    return "content SHA-256 %s   (file hash %s)" % (ch, fh)


def replace_retry(src, dst, tries=20):
    """os.replace with retries: on Windows a virus scanner or the search
    indexer can hold a new file open for a moment (PermissionError)."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.25 * (i + 1))


def atomic_write_bytes(path, data):
    """Write bytes to path via path.tmp + fsync + rename (a crash never leaves
    a half-written file under the final name)."""
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    replace_retry(tmp, path)


def atomic_write_json(path, obj):
    atomic_write_bytes(path, (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode("ascii"))


def gz_bytes(raw):
    """Deterministic gzip (mtime 0)."""
    return gzip.compress(raw, compresslevel=6, mtime=0)


def write_list(path, lines):
    """Write a list (one item per line, LF; .gz -> gzip with mtime 0) and a
    sidecar path + '.content.sha256' holding the CONTENT hash."""
    raw = list_text(lines).encode("ascii")
    atomic_write_bytes(path, gz_bytes(raw) if path.endswith(".gz") else raw)
    ch = hashlib.sha256(raw).hexdigest()
    with open(path + ".content.sha256", "w", encoding="ascii", newline="\n") as f:
        f.write("%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n" % (ch, os.path.basename(path)))
    return ch


def open_checkpoint(path):
    """p03_core.Checkpoint (append-only JSONL of finished tasks), but first cut off a
    half-written last line left by a crash.  Without this, the next appended line
    would be glued to the broken one and lost at the following restart (harmless,
    the task would only be run again, but untidy)."""
    if os.path.exists(path):
        with open(path, "rb") as f:
            data = f.read()
        cut = data.rfind(b"\n") + 1
        if cut < len(data):
            with open(path, "r+b") as f:
                f.truncate(cut)
    return C.Checkpoint(path)


def read_list(path):
    """Read a list file (skips '#' header lines, as in P03)."""
    txt = content_bytes(path).decode("ascii")
    return [s for s in txt.split("\n") if s and not s.startswith("#")]


# ---------------------------------------------------------------------------
# 2. environment record and logging
# ---------------------------------------------------------------------------

class Tee:
    """Console + log file (APPEND mode, so a resumed run keeps the history)."""
    def __init__(self, logpath):
        self.f = open(logpath, "a", encoding="utf-8", newline="\n")
        self.out = sys.stdout
    def write(self, s):
        try:
            self.out.write(s)
        except UnicodeEncodeError:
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


def start_log(logpath):
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    os.makedirs(os.path.dirname(os.path.abspath(logpath)), exist_ok=True)
    sys.stdout = Tee(logpath)
    return logpath


def package_list(prefer_conda=True):
    """'conda list' of the active environment if possible, else the installed
    distributions (equivalent to 'pip freeze').  Returns (source, text)."""
    exe = os.environ.get("CONDA_EXE") if prefer_conda else None
    cands = []
    if exe and os.path.exists(exe):
        cands.append([exe, "list", "-p", sys.prefix])
    w = shutil.which("conda") if prefer_conda else None
    if w:
        cands.append([w, "list", "-p", sys.prefix])
    for cmd in cands:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                               shell=(os.name == "nt" and cmd[0].lower().endswith((".bat", ".cmd"))))
            if r.returncode == 0 and r.stdout.strip():
                return "conda list -p " + sys.prefix, r.stdout.rstrip()
        except Exception:
            pass
    try:
        from importlib import metadata
        rows = sorted({"%s==%s" % (d.metadata["Name"], d.version) for d in metadata.distributions()
                       if d.metadata["Name"]}, key=str.lower)
        return "installed distributions (importlib.metadata, like pip freeze)", "\n".join(rows)
    except Exception as e:
        return "package list unavailable", repr(e)


def env_record(title, code_dir=HERE, with_packages=True, prefer_conda=True):
    """Print the environment record that starts every P04 log."""
    import flint
    print("=" * 72)
    print(title)
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    print("python-flint:", flint.__version__)
    for mod in ("psutil", "sympy", "numpy"):
        try:
            m = __import__(mod)
            print("%-9s: %s" % (mod, getattr(m, "__version__", "?")))
        except Exception:
            print("%-9s: not installed" % mod)
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("CPU threads (os.cpu_count):", os.cpu_count())
    print("code files (content SHA-256 = LF-normalised text; file SHA-256 = bytes on disk):")
    for name in CODE_FILES:
        p = os.path.join(code_dir, name)
        if os.path.exists(p):
            print("  %-18s content %s  file %s" % (name, content_hash(p), file_hash(p)))
        else:
            print("  %-18s (not present)" % name)
    if with_packages:
        src, txt = package_list(prefer_conda)
        print("package list (%s):" % src)
        for line in txt.splitlines():
            print("  | " + line)
    print("=" * 72)
    sys.stdout.flush()


def code_hashes(names=CODE_FILES, code_dir=HERE):
    return {n: content_hash(os.path.join(code_dir, n)) for n in names if os.path.exists(os.path.join(code_dir, n))}


# ---------------------------------------------------------------------------
# 3. keep the PC awake (Windows)
# ---------------------------------------------------------------------------

class KeepAwake:
    """While active, Windows does not go to sleep because of the idle timer
    (SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)).  The screen
    may still turn off.  Released by __exit__ (also on errors and Ctrl+C).
    Choosing 'Sleep' by hand, or closing the window, still stops the run."""
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001

    def __init__(self):
        self.active = False

    def __enter__(self):
        if os.name != "nt":
            print("  keep-awake: not Windows, nothing to do")
            return self
        try:
            import ctypes
            f = ctypes.windll.kernel32.SetThreadExecutionState
            f.restype = ctypes.c_uint32
            f.argtypes = [ctypes.c_uint32]
            prev = f(self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED)
            if prev == 0:
                raise OSError("SetThreadExecutionState returned 0")
            self.active = True
            print("  keep-awake: ON (Windows will not sleep while this job runs; the screen may turn off)")
        except Exception as e:
            print("  keep-awake: FAILED (%r)." % (e,))
            print("  -> Please set Settings > System > Power & sleep > Sleep to 'Never' while the job runs.")
        sys.stdout.flush()
        return self

    def __exit__(self, *exc):
        if self.active:
            try:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(self.ES_CONTINUOUS))
                print("  keep-awake: released")
            except Exception:
                pass
            self.active = False
        return False


def free_disk_gb(path):
    try:
        return shutil.disk_usage(path).free / 1e9
    except Exception:
        return -1.0


# ---------------------------------------------------------------------------
# 4. tasks that run in the worker processes
# ---------------------------------------------------------------------------

def task_p04_pipe(pstr, budget, cap_modp, cap_small, cap_q):
    """The P03 certified pipeline on one system, with a total budget (seconds)
    for the stages (a) mod-p triage, (b) factor search, (c) Q computation.
    The worker also runs the independent checker (d) on the certificate.
    The certificate text is returned as one gzip member (mtime 0) of the
    line 'certificate text + LF', plus the content hash of the text."""
    res = C.task_pipeline6(pstr, cap_modp=cap_modp, cap_small=cap_small, cap_q=cap_q,
                           check=True, budget=budget, want_cert=True)
    txt = res.pop("cert", None)
    if txt is not None:
        raw = txt.encode("ascii")
        res["cert_sha256"] = hashlib.sha256(raw).hexdigest()
        res["cert_bytes"] = len(raw)
        if res.get("status") in ("kill", "kept_cert_rejected"):
            g = gz_bytes(raw + b"\n")
            res["cert_gz"] = g
            res["cert_gz_bytes"] = len(g)
    return res


def task_p04_modp(pstr, primes, time_cap):
    """Complete Groebner basis of the FULL system (all minors + the full
    Rabinowitsch polynomial) modulo each prime.  'gb_complete' = proper ideal
    mod p (heuristic evidence of survival, NOT a proof); 'kill' = 1 in the
    ideal mod p (NOT a proof of anything over Q)."""
    out = {"status": "ok", "modp": {}}
    t0 = time.perf_counter()
    for p in primes:
        t = time.perf_counter()
        st, steps = C._modp_status(pstr, None, time_cap, int(p))
        out["modp"][str(p)] = [st, steps, time.perf_counter() - t]
    out["t"] = time.perf_counter() - t0
    return out


C.TASKS["p04_pipe"] = task_p04_pipe
C.TASKS["p04_modp"] = task_p04_modp


def regen_certificate(pattern, factors, time_cap=None):
    """Re-create a chain certificate from a recipe: exactly stage (c) of
    p03_core.task_pipeline6 (Buchberger over Q, strategy 'normal', inputs not
    pre-reduced, on {all minors, 1 + u*Q}) followed by chain_certificate_json.
    This is deterministic: time and memory caps can only stop the run, never
    change its path.  Returns (text or None, status, info)."""
    fac = [tuple(f) for f in factors]
    t0 = time.perf_counter()
    ctxq, dq, pq = C.build_system(pattern, "Q", factors=fac)
    BQ = C.Buchberger(ctxq, pq, "Q", time_cap=time_cap, strategy="normal", reduce_inputs=False)
    st = BQ.run()
    info = {"t_q": time.perf_counter() - t0, "q_steps": BQ.steps}
    if st != "kill":
        return None, st, info
    t1 = time.perf_counter()
    txt, nterms, maxbits, nsteps = C.chain_certificate_json(pattern, dq, BQ)
    info.update(t_cert=time.perf_counter() - t1, cert_steps=nsteps)
    return txt, st, info


# ---------------------------------------------------------------------------
# 5. the pool: P03's pool + P04 tasks + streaming task feed
# ---------------------------------------------------------------------------

def _p04_worker_main(conn, extra_path, memcfg=None):
    """Worker body: importing this module registered the P04 tasks in
    p03_core.TASKS; then run P03's worker loop unchanged."""
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    C._worker_main(conn, extra_path, memcfg)


class Pool4(C.Pool):
    """p03_core.Pool (spawn start, per-task hard timeouts, memory limits,
    low priority) with workers that know the P04 tasks, and run_stream()."""

    def _start(self, w):
        parent, child = self.mp.Pipe()
        p = self.mp.Process(target=_p04_worker_main, args=(child, self.here, C.memory_config()), daemon=True)
        p.start()
        child.close()
        self.workers[w] = {"proc": p, "conn": parent, "task": None, "t0": None, "limit": None}

    def _send(self, w, t):
        tid, name, kw, lim = t
        try:
            self.workers[w]["conn"].send((tid, name, kw))
        except Exception:
            self._kill(w)
            self.workers[w]["conn"].send((tid, name, kw))
        W = self.workers[w]
        W["task"] = t
        W["t0"] = time.time()
        W["task_mem"] = -1.0
        W["mem_t"] = time.time()      # first memory sample about 1 s after the start

    def run_stream(self, next_task, on_result, progress_every=120.0, progress_fn=None):
        """Like p03_core.Pool.run, but next_task() is called whenever a worker
        is free; it returns (task_id, task_name, kwargs, hard_timeout) or None
        (nothing to do right now).  The loop ends when no worker is busy and
        next_task() returns None.  on_result(task_id, result) runs in this
        process and may queue new tasks (retries) for next_task()."""
        from multiprocessing.connection import wait
        busy = 0
        last = time.time()
        while True:
            for w in range(self.n):
                if self.workers[w]["task"] is None:
                    t = next_task()
                    if t is None:
                        break
                    self._send(w, t)
                    busy += 1
            if busy == 0:
                break
            conns = [self.workers[w]["conn"] for w in range(self.n) if self.workers[w]["task"] is not None]
            ready = wait(conns, timeout=0.5) if conns else []
            for w in range(self.n):
                W = self.workers[w]
                if W["task"] is None:
                    continue
                if W["conn"] in ready:
                    try:
                        tid, res = W["conn"].recv()
                    except Exception:
                        tid = W["task"][0]
                        res = {"status": "error", "error": "worker died"}
                        self._kill(w)
                        W = self.workers[w]
                    res.setdefault("wall", time.time() - (W["t0"] or time.time()))
                    res["task_mem_mb"] = max(W.get("task_mem", -1.0), res.get("rss_end_mb", -1.0))
                    W["task"] = None
                    busy -= 1
                    if res.get("recycle"):
                        self._kill(w, count=False)
                    on_result(tid, res)
                elif self._mem_check(w):
                    tid = W["task"][0]
                    el = time.time() - W["t0"]
                    tm = W.get("task_mem", -1.0)
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "hard_mem", "t": el, "wall": el, "task_mem_mb": tm})
                elif time.time() - W["t0"] > W["task"][3]:
                    tid = W["task"][0]
                    el = time.time() - W["t0"]
                    tm = W.get("task_mem", -1.0)
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "hard_timeout", "t": el, "wall": el, "task_mem_mb": tm})
                elif not W["proc"].is_alive():
                    tid = W["task"][0]
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "error", "error": "worker died"})
            if progress_fn is not None and time.time() - last >= progress_every:
                last = time.time()
                progress_fn()

    def terminate_all(self):
        """Stop every worker at once (used after Ctrl+C or a fatal error)."""
        for W in self.workers:
            try:
                W["proc"].terminate()
            except Exception:
                pass
        for W in self.workers:
            try:
                W["proc"].join(3)
            except Exception:
                pass
