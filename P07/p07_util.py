# -*- coding: utf-8 -*-
"""
p07_util.py   (Erdos #132, worker prompt P07)  --  small standard-library helpers

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

Plain words: hashing, logging, lists, low priority, keep-awake, the environment record.
Nothing in here does any mathematics.  It is written for P07 (it does not import or copy
p03_core.py, p03_cert_check.py, any engine file or any p06b_* file).

Hash rules (as since P04):
  content hash = SHA-256 of the uncompressed text with CRLF turned into LF (".gz" files are
                 decompressed first); used for every list, code file and text file;
  raw hash     = SHA-256 of the bytes on disk; used for binary files.  A ".gz" file hash
                 depends on the zlib build and is never compared across machines.
"""

import sys, os, io, json, gzip, time, hashlib, platform, zlib

HERE = os.path.dirname(os.path.abspath(__file__))

# accepted values written in the P07 prompt (full hashes)
KILLS7_SHA = "6824f0e783bea3521ea803c70b485515e2c022552eabb113913f43c0ab5db0fe"
L7_SHA = "89b0f6421788dac3162666d64e3da18a972e1a5685e31da2a1440c08318aa7d8"
HARD6_CERT_SHA = "90f5061f01b8ec233ed92c66574aabec154b19b18a480191122e22510b572912"
SAMPLE_L6_SHA = "a7e30fe82c2fcc87325cadabf88c7e43edc6d98f1f4ae8c399576603a623b71d"
SAMPLE_L7_SHA = "a9f1d9d79e29e1d00c71d336e6d14d2ba4f9447904a91fd517994303f628a312"
HARD6_PATTERN = "001023145143223"
# accepted values written in the prompt only in short form (first 8 and last 4 hex digits);
# the full value is read at run time from the accepted files and must have this form
SHORT = {"L6_v3": ("171fd4dc", "9b67"), "controls13": ("fb0a3f12", "bb17"),
         "kills6_add": ("cac7ac28", "be10")}
COUNTS = {"L6_v3": 20229, "L7": 4667, "kills7": 10065, "kills6_add": 75, "C6": 537230, "C7": 14732,
          "certs6": 516925}
SZO_CGM = {4: 25, 5: 1193, 6: 537230, 7: 14732, 8: 1565, 9: 635, 10: 228, 11: 62, 12: 15, 13: 3, 14: 0}
SZO_UPTO5 = {4: 24, 5: 922, 6: 20229, 7: 4667, 8: 1565}


def short_ok(name, h):
    a, b = SHORT[name]
    return isinstance(h, str) and len(h) == 64 and h.startswith(a) and h.endswith(b)


class Fatal(Exception):
    pass


# ----------------------------------------------------------------------------- hashes, lists
def read_bytes_any(path):
    raw = open(path, "rb").read()
    if path.endswith(".gz"):
        raw = gzip.decompress(raw)
    return raw


def content_hash(path):
    """SHA-256 of the uncompressed text with LF line endings."""
    return hashlib.sha256(read_bytes_any(path).replace(b"\r\n", b"\n")).hexdigest()


def raw_hash(path, bufsize=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def text_hash(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode("ascii")).hexdigest()


def read_list(path):
    """Pattern lines of a list file (header lines starting with '#' and blank lines dropped)."""
    txt = read_bytes_any(path).decode("ascii").replace("\r\n", "\n")
    # first token only: controls6.txt has "pattern  description" lines (fix by the orchestrator, 2 Dec 2026)
    return [l.split()[0] for l in txt.split("\n") if l.strip() and not l.startswith("#")]


def list_text(lines):
    return "".join(l + "\n" for l in lines)


def list_hash(lines):
    return hashlib.sha256(list_text(lines).encode("ascii")).hexdigest()


def sidecar(path):
    """The hash recorded in PATH.content.sha256 (first word), or None."""
    p = path + ".content.sha256"
    if not os.path.exists(p):
        return None
    return open(p, encoding="ascii").read().split()[0].strip()


def atomic_write_text(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    replace_retry(tmp, path)


def atomic_write_json(path, obj):
    atomic_write_text(path, json.dumps(obj, indent=1, sort_keys=True) + "\n")


def write_list(path, lines, header=()):
    text = "".join(h + "\n" for h in header) + list_text(lines)
    atomic_write_text(path, text)
    h = text_hash(text)
    atomic_write_text(path + ".content.sha256", "%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n"
                      % (h, os.path.basename(path)))
    return h


def replace_retry(src, dst, tries=30):
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:          # Windows: a virus scanner may hold the new file for a moment
            time.sleep(0.2 * (i + 1))
    os.replace(src, dst)


def gz_members(path, chunk=1 << 20):
    """Yield the decompressed bytes of each gzip member of a file, streaming: the file is read in
    1 MB chunks, so the cost is linear in the file size (no copy of the rest of the file per
    member).  A file that ends inside a member raises ValueError (a damaged or cut-off file)."""
    with open(path, "rb") as f:
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        parts, pending, started = [], b"", False
        while True:
            data = pending or f.read(chunk)
            pending = b""
            if not data:
                break
            started = True
            parts.append(d.decompress(data))
            if d.eof:
                parts.append(d.flush())
                yield b"".join(parts)
                parts, started = [], False
                pending = d.unused_data
                d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        if started:
            raise ValueError("%s ends inside a gzip member (damaged or cut off)" % path)


def gz_bytes(raw):
    """gzip one member with mtime 0 (deterministic for one zlib build)."""
    bio = io.BytesIO()
    with gzip.GzipFile(fileobj=bio, mode="wb", mtime=0, compresslevel=6) as g:
        g.write(raw)
    return bio.getvalue()


# ----------------------------------------------------------------------------- logging
class Tee(object):
    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8")
        self.out = sys.__stdout__

    def write(self, s):
        self.out.write(s)
        self.f.write(s)

    def flush(self):
        self.out.flush()
        self.f.flush()


def start_log(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    t = Tee(path)
    sys.stdout = t
    print("\n" + "=" * 100)
    print("log started %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    return t


def version_of(dist):
    try:
        from importlib import metadata
        return metadata.version(dist)
    except Exception:
        return "not installed"


def env_record(title, code_files=(), extra=()):
    """Print the environment record: Python, OS, package versions, zlib, code hashes."""
    print(title)
    print("  AI-generated code (Claude, Anthropic); not reviewed by a human.")
    print("  time %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    print("  python %s on %s (%s)" % (sys.version.split()[0], platform.platform(), platform.machine()))
    print("  executable %s" % sys.executable)
    for d in ("python-flint", "sympy", "mpmath", "numpy", "psutil"):
        print("  %-13s %s" % (d, version_of(d)))
    print("  zlib %s (runtime %s)" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("  cpu_count %s" % os.cpu_count())
    for f in list(code_files) + list(extra):
        p = f if os.path.isabs(f) else os.path.join(HERE, f)
        if os.path.exists(p):
            print("  code %-28s content SHA-256 %s" % (os.path.basename(p), content_hash(p)))
        else:
            print("  code %-28s MISSING" % os.path.basename(p))
    sys.stdout.flush()


class Checks(object):
    """Collects [OK]/[FAIL] lines; .ok() is True if nothing failed."""

    def __init__(self):
        self.fails = []
        self.n = 0

    def check(self, cond, what):
        self.n += 1
        print("  [%s] %s" % ("OK  " if cond else "FAIL", what))
        sys.stdout.flush()
        if not cond:
            self.fails.append(what)
        return bool(cond)

    def ok(self):
        return not self.fails


def finish(chk, extra_fail=None):
    if extra_fail:
        print("RESULT: FAIL %s" % extra_fail)
        return 1
    if chk.ok():
        print("RESULT: PASS")
        return 0
    print("RESULT: FAIL %d check(s) failed: %s" % (len(chk.fails), "; ".join(chk.fails)[:300]))
    return 1


# ----------------------------------------------------------------------------- OS helpers
def set_low_priority():
    """BELOW_NORMAL on Windows, nice 10 elsewhere."""
    try:
        if os.name == "nt":
            import ctypes
            BELOW_NORMAL = 0x00004000
            h = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(h, BELOW_NORMAL)
        else:
            os.nice(10)
    except Exception as e:
        print("  (could not lower the priority: %r)" % (e,))


class KeepAwake(object):
    """Windows: keep the PC from sleeping while a long run is going (released on exit)."""

    def __enter__(self):
        self.on = False
        if os.name == "nt":
            try:
                import ctypes
                ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
                self.on = bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))
            except Exception:
                self.on = False
            if not self.on:
                print("  NOTE: keep-awake failed; please set Windows sleep to 'Never' while this runs.")
        return self

    def __exit__(self, *a):
        if os.name == "nt" and self.on:
            try:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            except Exception:
                pass
        return False


def free_disk_gb(path):
    import shutil
    return shutil.disk_usage(path).free / 1e9


def fmt_h(sec):
    sec = float(sec)
    if sec < 120:
        return "%.0f s" % sec
    if sec < 7200:
        return "%.1f min" % (sec / 60)
    return "%.2f h" % (sec / 3600)


def p(*parts):
    """A path relative to the P07 folder (scripts never use absolute paths)."""
    return os.path.normpath(os.path.join(HERE, *parts))
