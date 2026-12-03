# -*- coding: utf-8 -*-
"""
p07_manifest.py   (Erdos #132, worker prompt P07, task T4)  --  a reproducibility manifest

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
It walks the folders P03, P04, P05, P06, P06b and P07 READ-ONLY and writes two files into
P07\\manifest\\ (the only folder it writes to):

  manifest.tsv         one line per file: path (relative to the "Erdos 132" folder, with "/"),
                       size in bytes, SHA-256, how the hash was taken, and the role of the file
                       (code / input list / output list / log / summary / certificate bundle /
                       run data / other).
                       Hash rule: text files (.py .txt .md .json .jsonl .tsv .log .sha256 .csv
                       .bat .out) are hashed as "content" = SHA-256 of the bytes with CRLF turned
                       into LF (the project's content hash; a file copied between Windows and
                       Linux keeps it).  Everything else (.gz, .zip, binaries) is hashed as the
                       raw bytes.
                       Certificate files are hashed like every other file; they are never opened
                       beyond reading their bytes for the hash.
  manifest_summary.md  per level: the counts and content hashes of the pattern lists found on
                       disk, compared with (i) the accepted values written in the P07 prompt and
                       (ii) the sandbox reference run shipped in ..\\P06b\\reference_logs; plus
                       the certificate folders (files, GB) and the T1 leaf certificates.
                       The machine column says where each value was produced: "Windows" = this
                       PC (the file on disk), "sandbox" = the sandbox reference; "both" when the
                       two hashes are equal.

Nothing is uploaded anywhere; this is meant for a later archive (for example Zenodo).

Commands (Anaconda Prompt, env c7, in the P07 folder):
    python p07_manifest.py              the full manifest (about 5-15 minutes for ~70 GB; disk-bound)
    python p07_manifest.py --threads 4  number of hashing threads (default 4)
Last line: RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, hashlib, argparse, re, threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import p07_util as U

FOLDERS = ("P03", "P04", "P05", "P06", "P06b", "P07")
TEXT_EXT = {".py", ".txt", ".md", ".json", ".jsonl", ".tsv", ".log", ".sha256", ".csv", ".bat", ".out"}
LIST_RE = re.compile(r"^(C\d+|L\d+(_v\d)?|kills\d+(_add(_b)?|_check)?|controls\d+|second_path_sample200(_L7)?|undecided\d+|L\d+)\.txt(\.gz)?$")


# ------------------------------------------------------------------------------ hashing
def hash_file(path):
    """(kind, sha256): 'content' (CRLF -> LF, streamed) for text files, 'raw' otherwise."""
    ext = os.path.splitext(path)[1].lower()
    h = hashlib.sha256()
    with open(path, "rb") as f:
        if ext in TEXT_EXT:
            carry = b""
            while True:
                b = f.read(1 << 22)
                if not b:
                    break
                b = carry + b
                carry = b""
                if b.endswith(b"\r"):            # a CR at the chunk end may start a CRLF
                    carry, b = b"\r", b[:-1]
                h.update(b.replace(b"\r\n", b"\n"))
            h.update(carry)
            return "content", h.hexdigest()
        while True:
            b = f.read(1 << 22)
            if not b:
                break
            h.update(b)
    return "raw", h.hexdigest()


def role_of(rel):
    parts = rel.split("/")
    name = parts[-1]
    low = name.lower()
    dirs = [d.lower() for d in parts[:-1]]
    if low.endswith(".py") or low.endswith(".bat"):
        return "code"
    if any(d.startswith("certs") or d == "certs" for d in dirs) or low.startswith("selftest_cert") \
            or low.startswith("certs_n") or (low.startswith("leaf_") and low.endswith(".json")) \
            or low in ("cm_certs.jsonl.gz",) or re.match(r"selftest_.*\.json(\.gz)?$", low):
        return "certificate bundle"
    if low.endswith(".content.sha256"):
        return "summary"
    if LIST_RE.match(name):
        return "input list" if low.startswith("controls") else "output list"
    if low.endswith(".log") or low.endswith(".out") or "log" in dirs[-1:] or any(d.startswith("reference_logs") for d in dirs):
        return "log"
    if "summary" in low or low.endswith(".md") or low.startswith("readme") or low.endswith("_report.md"):
        return "summary"
    if low.endswith(".zip"):
        return "other"
    if any(d.startswith(("res", "journal", "verdicts", "verify", "pilot", "gen", "rank", "recert", "check2", "cm", "agree")) for d in dirs) \
            or low.startswith(("recipes", "status", "journal", "pass", "progress", "times", "run_config", "regen")) or low.endswith((".tsv", ".jsonl", ".json")):
        return "run data"
    return "other"


def walk():
    out = []
    for top in FOLDERS:
        base = os.path.join(ROOT, top)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = sorted(d for d in dn if d != "__pycache__" and not (top == "P07" and d == "manifest" and os.path.normpath(dp) == os.path.normpath(HERE)))
            for f in sorted(fn):
                if f.endswith(".pyc"):
                    continue
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                out.append((rel, full))
    return out


# ------------------------------------------------------------------------------ the summary
ACCEPTED = {   # (full hash or (prefix, suffix)), count -- as written in the P07 prompt
    "L6_v3": (("171fd4dc", "9b67"), 20229),
    "kills6_add": (("cac7ac28", "be10"), 75),
    "kills7": ("6824f0e783bea3521ea803c70b485515e2c022552eabb113913f43c0ab5db0fe", 10065),
    "L7": ("89b0f6421788dac3162666d64e3da18a972e1a5685e31da2a1440c08318aa7d8", 4667),
    "L7_v2": ("89b0f6421788dac3162666d64e3da18a972e1a5685e31da2a1440c08318aa7d8", 4667),
    "sample_L6": ("a7e30fe82c2fcc87325cadabf88c7e43edc6d98f1f4ae8c399576603a623b71d", 200),
    "sample_L7": ("a9f1d9d79e29e1d00c71d336e6d14d2ba4f9447904a91fd517994303f628a312", 200),
    "controls13": (("fb0a3f12", "bb17"), 3),
    "L13_v2": (("fb0a3f12", "bb17"), 3),
}


def acc_match(name, h):
    if name not in ACCEPTED or h is None:
        return ""
    a = ACCEPTED[name][0]
    ok = (h == a) if isinstance(a, str) else (h.startswith(a[0]) and h.endswith(a[1]))
    return "yes" if ok else "NO"


def count_lines(path):
    try:
        return len(U.read_list(path))
    except Exception:
        return None


def list_rows(hashes):
    """(level, name, relpath) of the main lists."""
    R = []
    R.append((6, "C6", "P03/C6.txt.gz"))
    R.append((6, "kills6", "P04/kills6.txt.gz"))
    R.append((6, "L6", "P04/L6.txt"))
    R.append((6, "sample_L6", "P05/analysis6/second_path_sample200.txt"))
    R.append((6, "kills6_add", "P05/recert6/kills6_add.txt"))
    R.append((6, "L6_v2", "P05/recert6/L6_v2.txt"))
    R.append((6, "kills6_add_b", "P06/recert6b/kills6_add_b.txt"))
    R.append((6, "L6_v3", "P06/recert6b/L6_v3.txt"))
    R.append((7, "C7", "P06/gen7/C7.txt.gz"))
    R.append((7, "kills7", "P06/kills7.txt.gz"))
    R.append((7, "L7", "P06/L7.txt"))
    R.append((7, "L7_v2", "P06/recert7/L7_v2.txt"))
    R.append((7, "sample_L7", "P06/recert7/second_path_sample200_L7.txt"))
    for n in range(8, 15):
        R.append((n, "C%d" % n, "P06b/gen%d/C%d.txt.gz" % (n, n)))
        R.append((n, "L%d" % n, "P06b/rank%d/L%d.txt" % (n, n)))
        R.append((n, "L%d_v2" % n, "P06b/recert%d/L%d_v2.txt" % (n, n)))
        if n <= 13:
            R.append((n, "controls%d" % n, "P06b/controls%d.txt" % n))
    return R


def sandbox_reference():
    """Sandbox hashes from the files shipped in ..\\P06b\\reference_logs (read only)."""
    ref = {}
    cs = os.path.join(ROOT, "P06b", "reference_logs", "t4_chain", "chain_summary.json")
    if os.path.exists(cs):
        for lv in json.load(open(cs, encoding="ascii"))["levels"]:
            n = lv["level"]
            ref["C%d" % n] = (lv.get("C_content_sha256"), lv.get("n_C"))
            ref["L%d_v2" % n] = (lv.get("Lv2_content_sha256"), lv.get("n_Lv2"))
    for name, rel in (("L7", "P06b/reference_logs/t0_level7_full/L7.txt.content.sha256"),
                      ("L7_v2", "P06b/reference_logs/t0_recert7/L7_v2.txt.content.sha256"),
                      ("kills7", "P06b/reference_logs/t0_level7_full/kills7.txt.gz.content.sha256")):
        p = os.path.join(ROOT, *rel.split("/"))
        if os.path.exists(p):
            ref[name] = (open(p, encoding="ascii").read().split()[0], None)
    for n in range(8, 15):
        p = os.path.join(ROOT, "P06b", "reference_logs", "t4_chain", "level%d" % n, "C%d.txt.gz.content.sha256" % n)
        if os.path.exists(p) and "C%d" % n not in ref:
            ref["C%d" % n] = (open(p, encoding="ascii").read().split()[0], None)
    return ref


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = a.out or U.p("manifest")
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, "p07_manifest.log"))
    U.env_record("p07_manifest.py  (Erdos #132, P07 T4: reproducibility manifest)", ("p07_manifest.py", "p07_util.py"))
    U.set_low_priority()
    chk = U.Checks()
    T = time.time()
    files = walk()
    tot = sum(os.path.getsize(f) for _, f in files)
    print("files: %d, %.2f GB in %s" % (len(files), tot / 1e9, ", ".join(t for t in FOLDERS if os.path.isdir(os.path.join(ROOT, t)))))
    res = {}
    lock = threading.Lock()
    state = {"bytes": 0, "last": time.time()}

    def job(item):
        rel, full = item
        sz = os.path.getsize(full)
        kind, h = hash_file(full)
        with lock:
            state["bytes"] += sz
            if time.time() - state["last"] > 60:
                state["last"] = time.time()
                el = time.time() - T
                print("  [%s] %.1f / %.1f GB hashed, elapsed %s" % (time.strftime("%H:%M"), state["bytes"] / 1e9, tot / 1e9, U.fmt_h(el)))
                sys.stdout.flush()
        return rel, sz, kind, h
    with U.KeepAwake():
        with ThreadPoolExecutor(max_workers=max(1, a.threads)) as ex:
            for rel, sz, kind, h in ex.map(job, sorted(files, key=lambda x: -os.path.getsize(x[1]))):
                res[rel] = (sz, kind, h)
    rows = []
    for rel, full in files:
        sz, kind, h = res[rel]
        rows.append((rel, sz, h, kind, role_of(rel)))
    lines = ["path\tsize_bytes\tsha256\thash_kind\trole"] + ["%s\t%d\t%s\t%s\t%s" % r for r in rows]
    U.atomic_write_text(os.path.join(out, "manifest.tsv"), "\n".join(lines) + "\n")
    mh = U.content_hash(os.path.join(out, "manifest.tsv"))
    roles = {}
    for r in rows:
        x = roles.setdefault(r[4], [0, 0])
        x[0] += 1
        x[1] += r[1]
    print("manifest.tsv: %d files, content SHA-256 %s" % (len(rows), mh))
    for k, v in sorted(roles.items()):
        print("  %-20s %7d files %9.2f GB" % (k, v[0], v[1] / 1e9))
    chk.check(len(rows) == len(files) and all(len(r[2]) == 64 for r in rows), "every file hashed (%d)" % len(rows))

    # ---------------- summary
    ref = sandbox_reference()
    md = ["# Erdos #132 project - reproducibility manifest summary", "",
          "Made by `p07_manifest.py` (AI-generated, Claude/Anthropic) on %s. Full file list: `manifest.tsv` "
          "(%d files, %.2f GB; content SHA-256 `%s`)." % (time.strftime("%Y-%m-%d %H:%M"), len(rows), tot / 1e9, mh), "",
          "Hash rule: content SHA-256 (CRLF->LF) for text files, raw-byte SHA-256 for `.gz` and binaries. "
          "List hashes below are content hashes of the uncompressed list text.", "",
          "Machine column: **Windows** = the file on this PC; **sandbox** = the sandbox reference shipped in "
          "`P06b/reference_logs`; **both** = the two hashes are equal. *Prompt* = the accepted value written in the P07 prompt.", "",
          "## Pattern lists per level", "",
          "| level | list | file | patterns | content SHA-256 (this PC) | = prompt | sandbox reference | machines |",
          "|---|---|---|---|---|---|---|---|"]
    found = {}
    for lev, name, rel in list_rows(res):
        full = os.path.join(ROOT, *rel.split("/"))
        if not os.path.exists(full):
            md.append("| %d | %s | `%s` | - | (not on this PC) | | %s | %s |" % (lev, name, rel, (ref.get(name, (None,))[0] or "")[:16], "sandbox" if ref.get(name) else ""))
            continue
        h = U.content_hash(full)
        cnt = count_lines(full)
        found[name] = (h, cnt)
        am = acc_match(name, h)
        rh = ref.get(name, (None, None))[0]
        here = "Windows" if os.name == "nt" else "this machine (not Windows)"
        mach = "both" if (rh and rh == h) else (here + (" (sandbox differs!)" if rh else ""))
        if am == "NO" or (rh and rh != h):
            chk.check(False, "%s: content hash %s differs from %s" % (name, h[:16], "the prompt" if am == "NO" else "the sandbox reference"))
        md.append("| %d | %s | `%s` | %s | `%s` | %s | %s | %s |" % (lev, name, rel, "{:,}".format(cnt) if cnt is not None else "?", h, am or "-",
                                                                 ("`%s...`" % rh[:16]) if rh else "-", mach))
    # level counts vs SzO
    md += ["", "## Counts against Szollosi-Ostergard, EJC 27(1) 2020 #P1.23, Table 9 (#CGM)", "",
           "| n | |C_n| on this PC | SzO #CGM | kept after recertification | SzO up to (5) |", "|---|---|---|---|---|"]
    for n in range(6, 15):
        c = found.get("C%d" % n, (None, None))[1]
        kept = found.get("L6_v3" if n == 6 else "L%d_v2" % n, (None, None))[1]
        md.append("| %d | %s | %s | %s | %s |" % (n, "{:,}".format(c) if c is not None else "-", "{:,}".format(U.SZO_CGM[n]),
                                                 "{:,}".format(kept) if kept is not None else "-", "{:,}".format(U.SZO_UPTO5[n]) if n in U.SZO_UPTO5 else "-"))
        if c is not None:
            chk.check(c == U.SZO_CGM[n], "|C%d| = %d = SzO #CGM" % (n, c))
    # certificate folders
    md += ["", "## Certificate files (hashed only, never opened)", "", "| folder | files | GB |", "|---|---|---|"]
    cf = {}
    for r in rows:
        if r[4] == "certificate bundle":
            d = r[0].rsplit("/", 1)[0] if "/" in r[0] else "."
            x = cf.setdefault(d, [0, 0])
            x[0] += 1
            x[1] += r[1]
    for d, x in sorted(cf.items()):
        md.append("| `%s` | %d | %.3f |" % (d, x[0], x[1] / 1e9))
    c6 = cf.get("P04/certs6")
    if c6:
        md.append("")
        md.append("`P04/certs6`: %d files (the prompt: 1,146 files, 49.8 GB, 516,925 certificates)." % c6[0])
    # T1 leaves
    leaves = sorted(r for r in rows if r[0].startswith("P07/t1/leaf_"))
    if leaves:
        md += ["", "## T1 leaf certificates (P07)", "", "| file | content SHA-256 |", "|---|---|"]
        for r in leaves:
            md.append("| `%s` | `%s` |" % (r[0], r[2]))
    md += ["", "## Roles", "", "| role | files | GB |", "|---|---|---|"]
    for k, v in sorted(roles.items()):
        md.append("| %s | %d | %.3f |" % (k, v[0], v[1] / 1e9))
    md += ["", "AI assistance: the code, the runs and this summary were made with Claude (Anthropic). Nothing here has been reviewed by a human yet.", ""]
    U.atomic_write_text(os.path.join(out, "manifest_summary.md"), "\n".join(md))
    print("manifest_summary.md written (content SHA-256 %s)" % U.content_hash(os.path.join(out, "manifest_summary.md")))
    print("Total runtime %s" % U.fmt_h(time.time() - T))
    return U.finish(chk)


if __name__ == "__main__":
    sys.exit(main())
