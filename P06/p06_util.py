# -*- coding: utf-8 -*-
"""
p06_util.py  --  small standard-library helpers for the P06 scripts (Erdos #132, worker project)

AI-generated (Claude, Anthropic), 30 Nov 2026.  Not reviewed by a human yet.
Written for P06 from p05_util.py (P05) and p04_engine.py (P04); those files are unchanged.

What is in here (plain words)
-----------------------------
* CONTENT hashes (the only hashes compared between machines): SHA-256 of the
  uncompressed ASCII text with LF line endings (CRLF is turned into LF first).
* Reading and writing pattern lists (one pattern per line, LF; .gz files are
  written with gzip mtime 0) with a sidecar file  <name>.content.sha256.
* Atomic writes (tmp + fsync + rename, with retries for Windows).
* The environment record that starts every P06 log (Python, platform, zlib,
  installed packages, content hash of every code file).
* A console + log-file "Tee" (append mode), an [OK]/[FAIL] collector,
  BELOW_NORMAL priority, keep-awake on Windows, free disk space.
* The known content hashes of the inputs from P03, P04, P05 (checked at start).

It uses only the Python standard library.  It is NOT used by the engine-free
re-check programs p06_verify_recert.py and p06_verify7.py (they have their own
small helpers on purpose).
"""

import sys, os, time, json, gzip, hashlib, platform, zlib, subprocess, shutil

HERE = os.path.dirname(os.path.abspath(__file__))

# code files of the P06 package (their content hashes go into every log)
CODE_FILES = ("p06_util.py", "p06_engine.py", "p06_gen_check.py", "p06_recertify.py", "p06_verify_recert.py",
              "p06_rank7.py", "p06_verify7.py", "p06_regen7.py", "p05_engine.py", "p03_core.py", "p03_cert_check.py")

# content hashes of the unchanged files shipped as byte-identical copies
P03_CORE_SHA = "cba8a4e752f4f11bfe355bf609d324e19419d6c78e3c09eb889f15d8c90205d9"
P03_CHECK_SHA = "7eec832455d083ddfc733d80a8c42134fb45a95f87eea7026f77febf5ae5ac11"
P05_ENGINE_SHA = "ee04d663e4044c46566e55555e8bac4810991421f17377f7464e30b685b44874"
# P05 files that are RUN from ..\P05 (never changed); their content hashes are checked first
P05_FILES = {"p05_gen.py": "3d2ec0c84361d08a40fe98d167b7963870df1c01d7d2afff4180a30aba649d2c",
             "p05_gen_ref.py": "036135393cb81a7c829b983c5ce7313adf4be7ea5e9a7fcac18ed24543e5ff0c",
             "p05_util.py": "79e200245e13974e284819a112865617e622db422013f6861322a2c015439092",
             "p05_engine.py": P05_ENGINE_SHA,
             "p03_core.py": P03_CORE_SHA, "p03_cert_check.py": P03_CHECK_SHA}

# reference values (SzO = Szollosi-Ostergard, EJC 27(1) 2020 #P1.23, Table 9, p. 16)
SZO_C = {4: 25, 5: 1193, 6: 537230, 7: 14732, 8: 1565}
SZO_L = {4: 24, 5: 922, 6: 20229, 7: 4667, 8: 1565}

# accepted inputs (content SHA-256), from the orchestrator's review of 30 Nov 2026
L5_SHA = "80d5abff73ffcf515d85ecfe9ae5cec504c8cdc55bb71520055eef6ab541a794"
C6_SHA = "8f8e837962dae215cd9faecc5e96b69b1794e85b35f06f78690f08ac35010aba"
CONTROLS6_SHA = "748d263455800aafc26255a74c9fea1661994af1134dad4084a6e5069b873055"
CONTROLS7_SHA = "a44127ded709be4123fe752904569ee005c9cd0486a9a008e4d7ebd7367b1934"
L6_SHA = "fcf7d77544a7336abff991efe5367193539b59aa9115678afa96d839ae988d2b"
STATUS6_SHA = "98514fae316976a5728d3f90ccd85a049f8395c3cd8f28151ffb1541c9405419"
L6_LABELS_SHA = "f3e112b5a493cb37302880ceaf21ccb39b4bd01f62bb6e75569e1d2fb197ebfc"
SUMMARY6_SHA = "2d6f7167e399b96acfb65e7d689209ee353b35eb9e7a1bea9b4a5be11d8d0d44"
L6_V2_SHA = "bc6a16db682d2d165c1a06a16c1d8cff6e34af3eaa2d1d0f1c3be8aa65580296"
KILLS6_ADD_SHA = "cac7ac287c23694b7708a0845f2733819969e37548f4b57e3ec76c1aabe8be10"
RECERT6_TSV_SHA = "e29c80461b49397fcfb2841a28270e6cc4060fac13e45c5250f73b63dbd8b7ee"
HARD6 = "001023145143223"     # the level-6 pattern with an E1 constant but no certificate after P05 T2

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


class Fatal(Exception):
    pass


# ---------------------------------------------------------------------------
# hashes and lists
# ---------------------------------------------------------------------------

def content_hash(path):
    """SHA-256 of the uncompressed text with LF line endings (streamed)."""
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


def hash_line(path):
    ch = content_hash(path)
    if path.endswith(".gz"):
        return "content SHA-256 %s   (local .gz file hash %s, not comparable across machines)" % (ch, file_hash(path))
    return "content SHA-256 %s" % ch


def list_text(lines):
    return "".join(s + "\n" for s in lines)


def list_hash(lines):
    return hashlib.sha256(list_text(lines).encode("ascii")).hexdigest()


def read_text(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        return f.read().decode("ascii").replace("\r\n", "\n")


def read_list(path):
    """Pattern list: one item per line; '#' lines are skipped; anything after
    the first whitespace is ignored (as in controls6.txt)."""
    out = []
    for s in read_text(path).split("\n"):
        s = s.strip()
        if s and not s.startswith("#"):
            out.append(s.split()[0])
    return out


def read_tsv(path):
    """(header, list of rows as lists); only for files of moderate size."""
    lines = [l for l in read_text(path).split("\n") if l]
    hdr = lines[0].split("\t")
    return hdr, [l.split("\t") for l in lines[1:]]


def replace_retry(src, dst, tries=20):
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:          # Windows: a virus scanner may hold a new file for a moment
            if i == tries - 1:
                raise
            time.sleep(0.25 * (i + 1))


def atomic_write_bytes(path, data):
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


def gz_bytes(raw, level=6):
    return gzip.compress(raw, compresslevel=level, mtime=0)


def write_list(path, lines):
    """One item per line, LF; .gz = gzip with mtime 0.  Writes <path>.content.sha256.
    Returns the CONTENT hash."""
    raw = list_text(lines).encode("ascii")
    atomic_write_bytes(path, gz_bytes(raw, 9) if path.endswith(".gz") else raw)
    ch = hashlib.sha256(raw).hexdigest()
    with open(path + ".content.sha256", "w", encoding="ascii", newline="\n") as f:
        f.write("%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n" % (ch, os.path.basename(path)))
    return ch


def write_text_with_hash(path, text):
    """Write an ASCII text file (LF) and its .content.sha256 sidecar; returns the content hash."""
    raw = text.encode("ascii")
    atomic_write_bytes(path, raw)
    ch = hashlib.sha256(raw).hexdigest()
    with open(path + ".content.sha256", "w", encoding="ascii", newline="\n") as f:
        f.write("%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n" % (ch, os.path.basename(path)))
    return ch


def sidecar_hash(path):
    """The hash recorded in <path>.content.sha256, or None."""
    p = path + ".content.sha256"
    if not os.path.exists(p):
        return None
    return open(p, encoding="ascii").read().split()[0]


# ---------------------------------------------------------------------------
# logging and the environment record
# ---------------------------------------------------------------------------

class Tee:
    """Console + log file (append mode, so a resumed run keeps its history)."""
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


def start_log(logpath):
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    os.makedirs(os.path.dirname(os.path.abspath(logpath)), exist_ok=True)
    sys.stdout = Tee(logpath)
    return logpath


def package_list():
    """'conda list' of the active environment if possible, else the installed
    distributions (like 'pip freeze').  Returns (source, text)."""
    cands = []
    exe = os.environ.get("CONDA_EXE")
    if exe and os.path.exists(exe):
        cands.append([exe, "list", "-p", sys.prefix])
    w = shutil.which("conda")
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


def version_of(dist):
    try:
        from importlib import metadata
        return metadata.version(dist)
    except Exception:
        return "not installed"


def env_record(title, code_dir=HERE, with_packages=True, extra_files=()):
    """Print the environment record that starts every P06 log.  Library versions are
    read from the installed metadata, so nothing heavy is imported here."""
    print("=" * 72)
    print(title)
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    for dist in ("python-flint", "numpy", "psutil", "sympy"):
        print("%-13s: %s" % (dist, version_of(dist)))
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("CPU threads (os.cpu_count):", os.cpu_count())
    print("code files (content SHA-256 = LF-normalised text):")
    for name in CODE_FILES:
        p = os.path.join(code_dir, name)
        if os.path.exists(p):
            print("  %-22s %s" % (name, content_hash(p)))
    for p in extra_files:
        if os.path.exists(p):
            print("  %-22s %s   (%s)" % (os.path.basename(p), content_hash(p), os.path.normpath(p)))
    if with_packages:
        src, txt = package_list()
        print("package list (%s):" % src)
        for line in txt.splitlines():
            print("  | " + line)
    print("=" * 72)
    sys.stdout.flush()


def code_hashes(code_dir=HERE):
    return {n: content_hash(os.path.join(code_dir, n)) for n in CODE_FILES if os.path.exists(os.path.join(code_dir, n))}


def check_copies(code_dir=HERE):
    """The shipped p03_core.py / p03_cert_check.py / p05_engine.py must be the unchanged files."""
    bad = []
    for name, want in (("p03_core.py", P03_CORE_SHA), ("p03_cert_check.py", P03_CHECK_SHA),
                       ("p05_engine.py", P05_ENGINE_SHA)):
        p = os.path.join(code_dir, name)
        if not os.path.exists(p) or content_hash(p) != want:
            bad.append(name)
    return bad


class Checks:
    def __init__(self):
        self.fails = []
        self.n_ok = 0
    def check(self, cond, msg):
        if cond:
            self.n_ok += 1
            print("  [OK]   " + msg)
        else:
            self.fails.append(msg)
            print("  [FAIL] " + msg)
        sys.stdout.flush()
        return bool(cond)
    def result_line(self):
        if self.fails:
            return "RESULT: FAIL " + "; ".join(self.fails[:3]) + (" ..." if len(self.fails) > 3 else "")
        return "RESULT: PASS"


def set_low_priority():
    """BELOW_NORMAL priority on Windows (nice 10 elsewhere)."""
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
        else:
            os.nice(10)
    except Exception:
        pass


class KeepAwake:
    """While active, Windows does not go to sleep because of the idle timer
    (SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)).  The screen may
    still turn off.  Released on exit (also after errors and Ctrl+C).  Choosing
    'Sleep' by hand, closing a laptop lid or a Windows Update restart still stop a run."""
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


def fmt_h(sec):
    if sec is None or sec != sec:
        return "?"
    if sec < 90:
        return "%.0f s" % sec
    if sec < 3600:
        return "%.0f min" % (sec / 60.0)
    return "%.1f h" % (sec / 3600.0)


def boot_ci(xs, B=2000, seed=1):
    """Bootstrap 95% interval of the mean (statistics only, never a decision about a pattern)."""
    import random
    if not xs:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(xs)
    vals = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
    return vals[int(0.025 * B)], vals[int(0.975 * B)]


# ---------------------------------------------------------------------------
# small pattern helpers (pure Python; used for reports, never for a kill)
# ---------------------------------------------------------------------------

def eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def npoints(L):
    n = 1
    while n * (n - 1) // 2 < L:
        n += 1
    return n


def rename(v):
    m = {}
    return tuple(m.setdefault(c, len(m)) for c in v)


def orbit(pstr):
    """All first-appearance vectors equivalent to the pattern (all point orders)."""
    import itertools
    v = tuple(int(c) for c in pstr)
    n = npoints(len(v))
    el = [(i, j) for j in range(1, n) for i in range(j)]
    return {rename(tuple(v[eidx(p[a], p[b])] for a, b in el)) for p in itertools.permutations(range(n))}


def has_subpattern(vstr, orb, m):
    """True if some m-point sub-pattern of v is equivalent to the pattern whose orbit is orb."""
    import itertools
    v = tuple(int(c) for c in vstr)
    n = npoints(len(v))
    el = [(i, j) for j in range(1, m) for i in range(j)]
    for pts in itertools.combinations(range(n), m):
        if rename(tuple(v[eidx(pts[a], pts[b])] for a, b in el)) in orb:
            return True
    return False
