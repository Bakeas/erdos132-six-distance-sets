# -*- coding: utf-8 -*-
"""
p05_util.py  --  small standard-library helpers for the P05 scripts (Erdos #132, worker project)

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What is in here (plain words)
-----------------------------
* CONTENT hashes (the only hashes compared between machines): SHA-256 of the
  uncompressed ASCII text with LF line endings (CRLF is turned into LF first).
* Reading and writing pattern lists (one pattern per line, LF; .gz files are
  written with gzip mtime 0) with a sidecar file  <name>.content.sha256.
* Atomic writes (tmp + fsync + rename, with retries for Windows).
* The environment record that starts every P05 log (Python, platform, zlib,
  installed packages, content hash of every code file).
* A console + log-file "Tee" (append mode) and a small [OK]/[FAIL] collector.

It uses only the Python standard library.  It is used by p05_l6_analysis.py,
p05_recertify.py and p05_gen.py.  It is NOT used by p05_verify_recert.py or
p05_gen_ref.py (they have their own helpers on purpose).
"""

import sys, os, time, json, gzip, hashlib, platform, zlib, subprocess, shutil

HERE = os.path.dirname(os.path.abspath(__file__))

# code files of the P05 package (their content hashes go into every log)
CODE_FILES = ("p05_util.py", "p05_l6_analysis.py", "p05_engine.py", "p05_recertify.py",
              "p05_verify_recert.py", "p05_gen.py", "p05_gen_ref.py",
              "p03_core.py", "p03_cert_check.py")

# content hashes of the unchanged P03 files (they are shipped as byte-identical copies)
P03_CORE_SHA = "cba8a4e752f4f11bfe355bf609d324e19419d6c78e3c09eb889f15d8c90205d9"
P03_CHECK_SHA = "7eec832455d083ddfc733d80a8c42134fb45a95f87eea7026f77febf5ae5ac11"

# reference values (SzO = Szollosi-Ostergard, EJC 27(1) 2020 #P1.23, Table 9, p. 16)
SZO_C = {4: 25, 5: 1193, 6: 537230, 7: 14732, 8: 1565}
SZO_L = {4: 24, 5: 922, 6: 20229, 7: 4667, 8: 1565}
C6_CONTENT_SHA256 = "8f8e837962dae215cd9faecc5e96b69b1794e85b35f06f78690f08ac35010aba"
L5_CONTENT_SHA256 = "80d5abff73ffcf515d85ecfe9ae5cec504c8cdc55bb71520055eef6ab541a794"
CONTROLS6_CONTENT_SHA256 = "748d263455800aafc26255a74c9fea1661994af1134dad4084a6e5069b873055"
CONTROLS7_CONTENT_SHA256 = "a44127ded709be4123fe752904569ee005c9cd0486a9a008e4d7ebd7367b1934"   # p05_gen_ref.py --controls7 (350)

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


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


def text_hash(txt):
    return hashlib.sha256(txt.encode("ascii")).hexdigest()


def list_text(lines):
    return "".join(s + "\n" for s in lines)


def list_hash(lines):
    return hashlib.sha256(list_text(lines).encode("ascii")).hexdigest()


def read_text(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        return f.read().decode("ascii").replace("\r\n", "\n")


def read_list(path):
    """Pattern list: one item per line; '#' lines (headers, as in L5.txt) are skipped;
    anything after the first whitespace is ignored (as in controls6.txt)."""
    out = []
    for s in read_text(path).split("\n"):
        s = s.strip()
        if s and not s.startswith("#"):
            out.append(s.split()[0])
    return out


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
    d = os.path.dirname(os.path.abspath(logpath))
    os.makedirs(d, exist_ok=True)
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


def env_record(title, code_dir=HERE, with_packages=True):
    """Print the environment record that starts every P05 log.  Library versions are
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
            print("  %-20s %s" % (name, content_hash(p)))
    if with_packages:
        src, txt = package_list()
        print("package list (%s):" % src)
        for line in txt.splitlines():
            print("  | " + line)
    print("=" * 72)
    sys.stdout.flush()


def code_hashes(code_dir=HERE):
    return {n: content_hash(os.path.join(code_dir, n)) for n in CODE_FILES if os.path.exists(os.path.join(code_dir, n))}


def check_p03_copies(code_dir=HERE):
    """The shipped p03_core.py / p03_cert_check.py must be the unchanged P03 files."""
    bad = []
    for name, want in (("p03_core.py", P03_CORE_SHA), ("p03_cert_check.py", P03_CHECK_SHA)):
        p = os.path.join(code_dir, name)
        if os.path.exists(p) and content_hash(p) != want:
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


def fmt_h(sec):
    if sec is None or sec != sec:
        return "?"
    if sec < 90:
        return "%.0f s" % sec
    if sec < 3600:
        return "%.0f min" % (sec / 60.0)
    return "%.1f h" % (sec / 3600.0)
