# -*- coding: utf-8 -*-
"""
p04_hashes.py  --  content hashes vs file hashes  (Erdos #132, worker prompt P04, task T0)

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.
Uses only the Python standard library.

What it does (plain words)
--------------------------
A ".gz" file is a compressed file.  Two computers can compress the SAME text
into DIFFERENT bytes, because they use different builds of the compression
library (zlib).  So the SHA-256 of the .gz file ("file hash") can differ
between Windows and Linux even when the text inside is identical.
From P04 on we compare CONTENT hashes: SHA-256 of the uncompressed text, with
LF line endings.

    python p04_hashes.py FILE [FILE ...]
        prints the content hash and the (local) file hash of every file.
    python p04_hashes.py --t0 ..\\P03\\C6.txt.gz
        T0 check: (1) the content hash of C6 must be the one the orchestrator
        found on Linux (8f8e8379...0aba); (2) re-compresses the text exactly as
        P03 did (gzip, mtime 0, level 9) with THIS machine's zlib and shows that
        the new file hash depends on zlib while the content hash does not.
    python p04_hashes.py --compare A.gz B.gz
        decompresses both files and compares the bytes.
The last line is RESULT: PASS or RESULT: FAIL <reason>.
Everything printed is also appended to p04_hashes.log (next to this script),
which starts with the environment record (Python, zlib, package list, and the
content and file SHA-256 of this script).
"""

import sys, os, gzip, hashlib, zlib, io, platform, time

HERE = os.path.dirname(os.path.abspath(__file__))

C6_CONTENT_SHA256 = "8f8e837962dae215cd9faecc5e96b69b1794e85b35f06f78690f08ac35010aba"
C6_FILE_SHA256_WINDOWS = "cb69dd7b9fcdb3ad2b62340d2a65b43c4348fdda350f8c79b875366f69a58802"   # P03 run on Bakeas's PC
C6_FILE_SHA256_LINUX = "49c49eb21f2dc2d9902a041e1159a0c8299587c8974b43f5d81fa9ab3ae2b0f1"     # orchestrator / sandbox


def uncompressed(path):
    with open(path, "rb") as f:
        data = f.read()
    if path.endswith(".gz"):
        data = gzip.decompress(data)
    return data.replace(b"\r\n", b"\n")


def content_hash(path):
    return hashlib.sha256(uncompressed(path)).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def show(path):
    print("  %s" % path)
    print("     content SHA-256 : %s" % content_hash(path))
    print("     file SHA-256    : %s%s" % (file_hash(path), "   (local check only: .gz bytes depend on zlib)" if path.endswith(".gz") else ""))


def p03_style_gzip(raw):
    """Exactly how P03's write_list_with_hash wrote .gz files."""
    bio = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=bio, mtime=0) as g:
        g.write(raw)
    return bio.getvalue()


class _Tee:
    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8", newline="\n")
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


def env_record():
    me = os.path.abspath(__file__)
    print("=" * 72)
    print("p04_hashes.py  (Erdos #132, P04 T0)   started %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   : %s" % sys.version.replace("\n", " "))
    print("Platform : %s" % platform.platform())
    print("zlib     : ZLIB_VERSION %s, ZLIB_RUNTIME_VERSION %s" % (zlib.ZLIB_VERSION, getattr(zlib, "ZLIB_RUNTIME_VERSION", "?")))
    print("this script: content SHA-256 %s  file SHA-256 %s" % (content_hash(me), file_hash(me)))
    try:
        from importlib import metadata
        rows = sorted({"%s==%s" % (d.metadata["Name"], d.version) for d in metadata.distributions()
                       if d.metadata["Name"]}, key=str.lower)
    except Exception as e:
        rows = [repr(e)]
    print("package list (installed distributions, like pip freeze):")
    for r in rows:
        print("  | " + r)
    print("=" * 72)


def main(argv):
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    sys.stdout = _Tee(os.path.join(HERE, "p04_hashes.log"))
    env_record()
    fails = []
    if len(argv) >= 2 and argv[0] == "--t0":
        path = argv[1]
        show(path)
        raw = uncompressed(path)
        ch = hashlib.sha256(raw).hexdigest()
        fh = file_hash(path)
        ok = ch == C6_CONTENT_SHA256
        print("  [%s] content hash = orchestrator's Linux content hash %s..." % ("OK" if ok else "FAIL", C6_CONTENT_SHA256[:12]))
        if not ok:
            fails.append("C6 content hash differs")
        which = {C6_FILE_SHA256_WINDOWS: "the Windows P03 file", C6_FILE_SHA256_LINUX: "the Linux (sandbox) P03 file"}.get(fh, "neither known P03 file")
        print("  this file's own file hash is that of %s" % which)
        re = p03_style_gzip(raw)
        rh = hashlib.sha256(re).hexdigest()
        print("  re-compressed here exactly as P03 did (gzip, mtime=0, level 9): file hash %s" % rh)
        print("     = %s" % {C6_FILE_SHA256_WINDOWS: "the Windows file hash", C6_FILE_SHA256_LINUX: "the Linux file hash"}.get(rh, "a third value"))
        print("  gzip header of the original : %s" % open(path, "rb").read(10).hex())
        print("  gzip header of the re-written: %s   (10-byte header: mtime 0, no file name)" % re[:10].hex())
        orig = open(path, "rb").read()
        same = next((i for i in range(min(len(orig), len(re))) if orig[i] != re[i]), None)
        print("  sizes %d vs %d bytes; first differing byte at offset %s" % (len(orig), len(re), same))
        back = gzip.decompress(re)
        ok2 = back == raw
        print("  [%s] decompressing the re-written file gives exactly the same %d bytes" % ("OK" if ok2 else "FAIL", len(raw)))
        if not ok2:
            fails.append("re-compressed file decompresses differently")
    elif len(argv) == 3 and argv[0] == "--compare":
        a, b = argv[1], argv[2]
        show(a); show(b)
        da, db = uncompressed(a), uncompressed(b)
        same = da == db
        print("  [%s] uncompressed contents are %s (%d and %d bytes)" % ("OK" if same else "FAIL", "identical" if same else "DIFFERENT", len(da), len(db)))
        if not same:
            fails.append("contents differ")
    elif argv:
        for p in argv:
            show(p)
    else:
        print(__doc__)
    print("RESULT: PASS" if not fails else "RESULT: FAIL " + "; ".join(fails))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
