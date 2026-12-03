#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p08_make_archive.py  --  P08 Task D: build the public release folder of the Erdos #132 project.

AI-generated (Claude, Anthropic), 3 Dec 2026, for the worker prompt P08.  Not reviewed by a human.

WHAT IT DOES (plain words)
--------------------------
It reads the project folders P03 ... P07 READ-ONLY and writes only into ..\\release\\ (next to
P03 ... P08 in the "Erdos 132" folder):

  ..\\release\\erdos132-six-distance-sets\\   the repository folder (for GitHub and Zenodo):
        README.md, LICENSE (MIT, for code), LICENSE-DATA.md (CC BY 4.0, for data and text),
        CITATION.cff, SHA256SUMS.txt (every file of the folder),
        paper\\       the paper (.tex, .pdf) from ..\\P08\\paper,
        P03\\ ... P07\\ the selected files, in the same sub-folders as on this PC,
        P08\\         the P08 scripts, the Task A log, the P08 report,
        orchestrator_checks\\   the orchestrator's check scripts (shipped in P08_package.zip),
        certificates_plan.md and certificates_hashes\\ (copies, see below).
  ..\\release\\certificates_plan.md            how to archive the certificate bundles that are NOT
                                               in the repository (folders, files, sizes, hash
                                               lists, two archiving options with part sizes).
  ..\\release\\certificates_hashes\\*.tsv       one hash list per certificate folder (from manifest.tsv).
  ..\\release\\p08_make_archive.log            the log.

Which files go into the repository (rules of the P08 prompt):
  * every p0*.py file of P03 ... P07 (the two fixed P07 files are checked by their hashes);
  * every pattern list (manifest roles "input list" and "output list"), the survivor-label files
    *_labels.tsv, and the hash sidecars of these files (*.sha256, *.content.sha256);
  * every log and every summary (roles "log" and "summary"; reports, READMEs, JSON summaries);
  * the manifest (P07\\manifest\\manifest.tsv, manifest_summary.md, p07_manifest.log);
  * the T1 leaf certificates (leaf_*.json) and the small self-test certificates (selftest_*),
    which the checkers' --selftest needs;
  * the orchestrator's check scripts, the paper, and the P08 files;
  * the Cayley-Menger certificates only if their total is below 1 GB.
  Never copied: kill-certificate bundles (folders certs*, *.jsonl.gz certificate files, the
  regenerated text of recipes), run data, and every file above 100 MB.

Every copied file is verified: before copying, against manifest.tsv (size and the hash kind listed
there: "content" = SHA-256 with CRLF -> LF, or "raw" = SHA-256 of the bytes); after copying, the
copy is hashed again.  Files that are not in manifest.tsv are verified against the hashes shipped
in P08\\SHA256SUMS.txt (package files) or the hashes accepted by the orchestrator (manifest
files); only files made on this PC by P08 itself (the Task A log) have no expected hash and are
marked "new" in SHA256SUMS.txt.  Nothing is uploaded; nothing outside ..\\release is written.

Usage (Anaconda Prompt):
    conda activate c7
    cd /d "C:\\Users\\bakea\\Desktop\\big money problems\\Erdos 132\\P08"
    python p08_make_archive.py                 build (about 1-3 minutes)
    python p08_make_archive.py --plan-only     only the certificate plan and the selection, from
                                               manifest.tsv, without copying or hashing
Options: --part-gb 10 (part size used in the plan), --date YYYY-MM-DD (CITATION.cff).
Last line: RESULT: PASS  or  RESULT: FAIL <reason>.
"""
import sys, os, time, json, hashlib, argparse, shutil, platform, re, csv, fnmatch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
REPO_NAME = "erdos132-six-distance-sets"
REPO_URL = "https://github.com/Bakeas/erdos132-six-distance-sets"
MAX_FILE = 100 * 10**6                      # the prompt's rule: nothing above 100 MB
CM_LIMIT = 1 * 10**9                        # CM certificates only if their total is below 1 GB
TEXT_EXT = {".py", ".txt", ".md", ".json", ".jsonl", ".tsv", ".log", ".sha256", ".csv", ".bat", ".out",
            ".tex", ".bib", ".cff"}
# hashes accepted by the orchestrator (P08 prompt)
KNOWN = {
    "P07/manifest/manifest.tsv": "3ad27d14d85f9c07ecb54fa991bb388bb8735098f93c989d51ed9391f44980fe",
    "P07/manifest/manifest_summary.md": "22880cec737cffcdf6a56edd379cd3564d07010259ae32fb63fde81a63d01f0c",
}
FIXED_P07 = {"P07/p07_check2.py": "e15ccca0cd4f8d4581c35896ec886b596d7b8e1ac4f57ad70e9fe634f0431f91",
             "P07/p07_util.py": "8865d4f5a8c02004046ba9f890fa0c6fcf24d9db59cc7591d42f90dca967a35e"}

LOGF = None
FAILS = []
def log(*a):
    s = " ".join(str(x) for x in a)
    print(s); sys.stdout.flush()
    if LOGF:
        LOGF.write(s + "\n"); LOGF.flush()
def check(ok, what):
    log("  [%s] %s" % ("OK  " if ok else "FAIL", what))
    if not ok: FAILS.append(what)
    return ok

def hash_file(path, kind=None):
    """kind 'content' (CRLF -> LF, streamed) or 'raw'; default from the extension."""
    if kind is None:
        kind = "content" if os.path.splitext(path)[1].lower() in TEXT_EXT else "raw"
    h = hashlib.sha256()
    with open(path, "rb") as f:
        if kind == "content":
            carry = b""
            while True:
                b = f.read(1 << 22)
                if not b: break
                b = carry + b; carry = b""
                if b.endswith(b"\r"):
                    carry, b = b"\r", b[:-1]
                h.update(b.replace(b"\r\n", b"\n"))
            h.update(carry)
        else:
            while True:
                b = f.read(1 << 22)
                if not b: break
                h.update(b)
    return kind, h.hexdigest()

def gb(x): return "%.2f GB" % (x / 1e9)
def mb(x): return "%.1f MB" % (x / 1e6)

# ------------------------------------------------------------------ selection rules
LIST_ROLES = ("input list", "output list")
def is_cert_folder(rel):
    return any(d.lower().startswith("certs") for d in rel.split("/")[:-1])
def is_kill_cert(rel, role):
    """kill-certificate bundles: folders certs*, *.jsonl.gz certificate files (and their sidecars),
    regenerated recipe text; NOT the leaf certificates and NOT the small self-test fixtures."""
    name = rel.split("/")[-1].lower()
    if name.startswith("leaf_") and name.endswith(".json"):
        return False
    if name.startswith("selftest_"):
        return False
    if is_cert_folder(rel):
        return True
    if role == "certificate bundle":
        return True
    if name.startswith("regen_") and name.endswith(".jsonl.gz"):
        return True                      # certificate text regenerated from recipes
    if name.startswith("certs") and (".jsonl" in name or name.endswith(".gz")):
        return True
    return False

def select(rows):
    """returns (include: list of rows, excluded_certs: list of rows, reasons: dict)"""
    by_path = {r["path"]: r for r in rows}
    inc, certs, skipped = [], [], {}
    list_names = set()
    for r in rows:
        p, role = r["path"], r["role"]
        name = p.split("/")[-1]
        if role in LIST_ROLES or name.endswith("_labels.tsv"):
            list_names.add(p)
    cm_paths = [r for r in rows if re.match(r"^P07/cm(_pilot)?/certs/", r["path"])]
    cm_total = sum(int(r["size_bytes"]) for r in cm_paths)
    cm_in = cm_total < CM_LIMIT
    for r in rows:
        p, role, size = r["path"], r["role"], int(r["size_bytes"])
        name = p.split("/")[-1]
        top = p.split("/")[0]
        why = None
        if re.match(r"^P07/cm(_pilot)?/certs/", p):
            why = "include" if cm_in else "cert"
        elif is_kill_cert(p, role):
            why = "cert"
        elif role == "code":
            why = "include" if name.lower().startswith("p0") and name.lower().endswith(".py") else "code (not p0*.py)"
        elif p in list_names:
            why = "include"
        elif name.endswith(".sha256") and (p[:-len(".content.sha256")] in list_names or p[:-len(".sha256")] in list_names):
            why = "include"
        elif role in ("log", "summary"):
            why = "include"
        elif name.startswith(("leaf_", "selftest_")):
            why = "include"
        else:
            why = role
        if why == "include" and size > MAX_FILE:
            why = "above 100 MB"
        if why == "include":
            inc.append(r)
        elif why == "cert":
            certs.append(r)
        else:
            skipped.setdefault(why, [0, 0])
            skipped[why][0] += 1; skipped[why][1] += size
    return inc, certs, skipped, cm_total, cm_in

# ------------------------------------------------------------------ certificate plan
def folder_of(p):
    return "/".join(p.split("/")[:-1]) or "."

LEVEL_OF = [  # (regex on the folder, level label used for grouping by level)
    (r"^P03$", "P03: levels 4-5, and level-6 benchmark certificates"),
    (r"^P03/reference_sandbox_logs$", "P03: levels 4-5, and level-6 benchmark certificates"),
    (r"^P04/certs6$", "level 6, first pass (P04)"),
    (r"^P04/pilot/certs6$", "level 6, pilot (P04)"),
    (r"^P05", "level 6, recertification (P05, P06)"),
    (r"^P06/recert6b", "level 6, recertification (P05, P06)"),
    (r"^P06/certs7$", "level 7 (P06)"),
    (r"^P06/pilot7", "level 7, pilot (P06, P06b)"),
    (r"^P06b/pilot7", "level 7, pilot (P06, P06b)"),
    (r"^P06b", "levels 8-13 (P06b; no kills)"),
    (r"^P07/cm", "Cayley-Menger certificates (P07)"),
    (r"^P07/check2", "level 7, pilot recipes regenerated by the second checker (P07)"),
    (r"^P07", "other (P07)"),
    (r"^P06", "other (P06)"),
]
def level_of(folder):
    for rx, lab in LEVEL_OF:
        if re.match(rx, folder):
            return lab
    return "other"

def split_parts(files, part_bytes):
    """greedy split of (path, size) in order into parts of at most part_bytes (a single bigger file
    makes its own part)"""
    parts, cur, cs = [], [], 0
    for p, s in files:
        if cur and cs + s > part_bytes:
            parts.append((cur, cs)); cur, cs = [], 0
        cur.append(p); cs += s
    if cur: parts.append((cur, cs))
    return parts

def write_plan(certs, out_dir, part_gb, manifest_sha):
    hdir = os.path.join(out_dir, "certificates_hashes")
    os.makedirs(hdir, exist_ok=True)
    folders = {}
    for r in certs:
        folders.setdefault(folder_of(r["path"]), []).append(r)
    lines = []
    A = lines.append
    A("# Certificate bundles of the Erdos #132 replication: archiving plan")
    A("")
    A("Made by `p08_make_archive.py` (AI-generated, Claude/Anthropic) on %s from `manifest.tsv` (content SHA-256 `%s`)." % (time.strftime("%Y-%m-%d %H:%M"), manifest_sha))
    A("")
    A("These files are **not** in the repository (they are too large, or they are kill-certificate bundles, which the")
    A("P08 rules keep out of the repository). Every one of them is listed, with its size and SHA-256, in `manifest.tsv`")
    A("(in the repository: `P07/manifest/manifest.tsv`), and per folder in `certificates_hashes/<folder>.tsv` (same")
    A("columns as `manifest.tsv`). A downloaded file is correct if its SHA-256 (raw bytes for `.gz`, content hash with")
    A("CRLF -> LF for text files, as in the column `hash_kind`) equals the listed value. To re-check certificates, unpack")
    A("each archive into the `Erdos 132` folder so that the files return to the paths listed (for example")
    A("`P04/certs6/...`) and run the checkers of P04 ... P07 (README of the repository, section *How to reproduce*).")
    A("")
    A("## Folders")
    A("")
    A("| folder | level | files | total size | hash list (file) | SHA-256 of the hash list |")
    A("|---|---|---|---|---|---|")
    tot_n = tot_s = 0
    for fo in sorted(folders):
        rs = sorted(folders[fo], key=lambda r: r["path"])
        fname = fo.replace("/", "__") + ".tsv"
        with open(os.path.join(hdir, fname), "w", encoding="utf-8", newline="\n") as f:
            f.write("path\tsize_bytes\tsha256\thash_kind\trole\n")
            for r in rs:
                f.write("%s\t%s\t%s\t%s\t%s\n" % (r["path"], r["size_bytes"], r["sha256"], r["hash_kind"], r["role"]))
        hk, hh = hash_file(os.path.join(hdir, fname), "content")
        n = len(rs); s = sum(int(r["size_bytes"]) for r in rs)
        tot_n += n; tot_s += s
        A("| `%s` | %s | %d | %s | `certificates_hashes/%s` | `%s` |" % (fo, level_of(fo), n, gb(s) if s >= 1e8 else mb(s), fname, hh))
    A("| **total** | | **%d** | **%s** | | |" % (tot_n, gb(tot_s)))
    A("")
    part_bytes = int(part_gb * 1e9)
    # option A: records by level
    levels = {}
    for fo, rs in folders.items():
        levels.setdefault(level_of(fo), []).extend(rs)
    A("## Option A: several Zenodo records, split by level")
    A("")
    A("One record per level group; each record holds one or more zip files (store mode, no recompression: the `.gz`")
    A("files are already compressed), each at most %g GB. Sizes are the sums of the file sizes; a zip adds a little" % part_gb)
    A("overhead per file. **Check the current size limits of Zenodo (per file and per record) before the upload**; with")
    A("a smaller limit, use a smaller `--part-gb` and run `python p08_make_archive.py --plan-only --part-gb <limit>` again.")
    A("")
    A("| record | folders | files | size | parts (at most %g GB each) |" % part_gb)
    A("|---|---|---|---|---|")
    for lab in sorted(levels):
        rs = sorted(levels[lab], key=lambda r: r["path"])
        parts = split_parts([(r["path"], int(r["size_bytes"])) for r in rs], part_bytes)
        fos = sorted(set(folder_of(r["path"]) for r in rs))
        A("| %s | %s | %d | %s | %s |" % (lab, ", ".join("`%s`" % f for f in fos), len(rs),
              gb(sum(int(r["size_bytes"]) for r in rs)), "; ".join("part %d: %d files, %s" % (i + 1, len(p), gb(s)) for i, (p, s) in enumerate(parts))))
    A("")
    A("## Option B: one compressed archive per folder")
    A("")
    A("One zip (store mode) per folder, split into parts of at most %g GB where needed, all in one or two records." % part_gb)
    A("The same remark on limits applies (**check the current limit before upload**).")
    A("")
    A("| folder | archive | parts (at most %g GB each) |" % part_gb)
    A("|---|---|---|")
    for fo in sorted(folders):
        rs = sorted(folders[fo], key=lambda r: r["path"])
        parts = split_parts([(r["path"], int(r["size_bytes"])) for r in rs], part_bytes)
        base = fo.replace("/", "__")
        if len(parts) == 1:
            A("| `%s` | `%s.zip` | %s |" % (fo, base, gb(parts[0][1]) if parts[0][1] >= 1e8 else mb(parts[0][1])))
        else:
            A("| `%s` | `%s.partNN.zip` | %s |" % (fo, base, "; ".join("part %02d: %d files (%s ... %s), %s" % (
                i + 1, len(p), p[0].split("/")[-1], p[-1].split("/")[-1], gb(s)) for i, (p, s) in enumerate(parts))))
    A("")
    A("## Recommendation")
    A("")
    A("Option A keeps each level in its own record, so a reader who wants to re-check one level downloads only that level.")
    A("The level-6 first pass dominates (about %s); everything else together is about %s." % (
        gb(sum(int(r["size_bytes"]) for r in certs if folder_of(r["path"]) == "P04/certs6")),
        gb(sum(int(r["size_bytes"]) for r in certs if folder_of(r["path"]) != "P04/certs6"))))
    A("Whichever option is used, put the hash lists (`certificates_hashes/`) and this plan into every record, and")
    A("link the records from the repository README.")
    A("")
    A("AI assistance: this plan was generated by a script written by Claude (Anthropic). Nothing has been uploaded.")
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(out_dir, "certificates_plan.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    return tot_n, tot_s, levels

# ------------------------------------------------------------------ texts
MIT = """MIT License

Copyright (c) 2026 Vasileios Bakeas

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

CCBY = """# License for data and text: CC BY 4.0

Copyright (c) 2026 Vasileios Bakeas

All data and text in this repository -- the pattern lists, the survivor-label files, the logs,
the summaries, the reports, the manifest, the certificates, the paper (`paper/`), README.md and
the other documentation -- are licensed under the **Creative Commons Attribution 4.0 International
License (CC BY 4.0)**.

You are free to share (copy and redistribute the material in any medium or format) and to adapt
(remix, transform, and build upon the material) for any purpose, even commercially, under the
following term: you must give appropriate credit, provide a link to the license, and indicate if
changes were made.

The full legal code is at https://creativecommons.org/licenses/by/4.0/legalcode
(summary: https://creativecommons.org/licenses/by/4.0/).

The source code (`*.py`) is licensed separately under the MIT License (file `LICENSE`).
The paper of Szöllősi and Östergård and the other cited works are not part of this repository.
"""

def readme_text(counts_table, n_files, size_bytes, cm_in, date, kill_bytes, cm_bytes):
    return """# erdos132-six-distance-sets

Code, pattern lists, logs and verification data for

> V. Bakeas, *Planar six-distance sets: a computer-assisted replication of the Szöllősi–Östergård
> classification* (December 2026), `paper/erdos132_six_distance_replication.pdf`.

**Status: unrefereed. The work was done with substantial help from AI models (see below). No professional
mathematician has checked the arguments or the code yet. Corrections are very welcome.**

## What this is

Szöllősi and Östergård (Electron. J. Combin. 27(1) (2020) #P1.23, Theorem 16) proved by computer that a
planar 6-distance set has at most 13 points, and that the regular 13-gon, the regular 12-gon with its
centre and a regular hexagram with its centre are the only 13-point examples. We could not find a public release of their code.
This repository contains an independent replication: all candidate distance patterns with at most six
distances on 4 ... 14 points are generated level by level; a pattern is removed only with an exact
Nullstellensatz certificate (527,992 certificates, re-checked by two separately written checkers); and the
three 13-point systems that remain are solved exactly.

## The result (computer-assisted, relative to assumptions H1-H10)

**Theorem.** (i) Every set of points in R^2 with at most 6 distinct distances has at most 13 points.
(ii) Every 13-point set in R^2 with at most 6 distinct distances has exactly 6 distances and is similar to
the regular 13-gon, the regular 12-gon with its centre, or the regular hexagram with its centre.
(iii) Each of these sets realises exactly one of the three surviving 13-point patterns, and every complex
solution of that pattern's system gives the same set up to similarity.

The assumptions (Section 7 of the paper) are, in short: **H1** the checkers are sound (two separately
written checkers accept all certificates and agree on all tamper tests; no human review); **H2** the
polynomial system is a necessary condition for a planar set; **H3** the generators are complete (written
proofs, two generators, an independent search, equal counts with Szöllősi–Östergård); **H4** the
bookkeeping (hash chain, manifest); **H5** the base level 4; **H6** the "at most 6 colours" convention;
**H7** degenerate cases; **H8** all decisions are exact; **H9** the computations for the three 13-point
sets; **H10** classical facts (Cauchy interlacing, reconstruction from distances, Galois theory of
cyclotomic fields).

## Counts per level (ours = Szöllősi–Östergård, Table 9)

%s

## Layout

| folder | contents |
|---|---|
| `paper/` | the paper (LaTeX source and PDF) |
| `P03/` ... `P07/` | the scripts (`p0*.py`), pattern lists with hash sidecars, survivor labels, logs, summaries and stage reports, in the same sub-folders as on the author's PC |
| `P07/manifest/` | `manifest.tsv`: every file of the computation (10,345 files, 58.69 GB) with size, SHA-256 and role; `manifest_summary.md` |
| `P07/t1/` | the three leaf certificates of the 13-point systems |
| `P08/` | the P08 scripts (`p08_variants.py`, `p08_make_archive.py`), the Task A log and the P08 report |
| `orchestrator_checks/` | the separate check scripts written by the orchestrating AI instance |
| `certificates_plan.md`, `certificates_hashes/` | the certificate bundles that are archived separately, with their hashes |
| `SHA256SUMS.txt` | SHA-256 of every file in this repository |

Not in this repository: the kill-certificate bundles (%s, mostly level 6)%s, run data (per-task
results, journals, chunk files) and every file above 100 MB. They are listed with their SHA-256 in
`P07/manifest/manifest.tsv`; the certificates are archived separately (see `certificates_plan.md`).

## How to reproduce

Python 3.12 (Anaconda), python-flint 0.9.0, sympy 1.14.0, mpmath 1.3.0, numpy, psutil. Every script is
run from its own stage folder, reads its inputs through relative paths (for example `..\\P03\\C6.txt.gz`),
checks their hashes, writes a log next to itself and ends with `RESULT: PASS` or `RESULT: FAIL <reason>`.
Times are for the author's PC (Windows 10, 8 threads, 16 GB RAM).

| stage | what | main commands | time |
|---|---|---|---|
| P03 | levels 4, 5; generation of C6 | `python p03_n5_certified.py`, `python p03_gen6.py` (see `P03/README_P03.txt`) | minutes |
| P04 | level 6, first pass | `python p04_rank6.py --pilot`, `python p04_rank6.py --go`, `python p04_verify6.py` | about 19.7 h |
| P05 | level-6 recertification, C7 | `python p05_recertify.py --go`, `python p05_verify_recert.py`, `python p05_gen.py --input recert6\\L6_v2.txt --out gen7 --controls controls7.txt` | hours |
| P06 | second level-6 recertification, level 7 | `python p06_recertify.py --level 6 --go`, `python p06_rank7.py --go`, `python p06_recertify.py --level 7 --go` | about 15 min (level 7) |
| P06b | levels 8-14 | `python p06b_gen.py --level 8`, `python p06b_rankn.py --level 8 --go`, `python p06b_recertify.py --level 8 --go`, `python p06b_chain.py --auto --from 9` | minutes per level |
| P07 | leaves, second checker, CM path, manifest | `python p07_t1_solve.py`, `python p07_leaves_check.py`, `python p07_check2.py --go`, `python p07_cm.py --go`, `python p07_manifest.py` | 19.7 min, 187 s, 48.9 min, 41.1 min |
| P08 | variant systems of the 13-gon; this folder | `python p08_variants.py`, `python p08_make_archive.py` | minutes |

The exact commands and options of each stage are in its `README_P0x.txt`. Re-checking certificates needs
the certificate archives unpacked into the same folders (see `certificates_plan.md`).

## Use of AI

The work was carried out with substantial help from AI models (Claude, Anthropic). An orchestrator instance
(Claude Opus 5.5) planned the stages, reviewed every report and wrote its own check scripts; worker
instances of Claude wrote all the code, the derivations and the drafts. The author planned and directed
the work, ran all computations on his PC, and checked the results and the references. The second checker
and the Cayley-Menger checker were written without reusing the first checker's code (measured by a
similarity tool), but by the same family of models. No professional mathematician has checked the
arguments or the code yet.

## Licences

* Code (`*.py`): MIT License, file `LICENSE`.
* Data and text (pattern lists, labels, logs, summaries, reports, manifest, certificates, the paper, this
  README): Creative Commons Attribution 4.0 International (CC BY 4.0), file `LICENSE-DATA.md`.

## Citation

See `CITATION.cff`. Repository: %s (archived on Zenodo).

## Credits

Szöllősi and Östergård (the method, Prop. 12 / eq. (5), Theorem 11, Theorem 16, Table 9); Erdős and
Fishburn; Wei; Shinohara; Read and Kaski–Östergård (orderly generation); Buchberger, Gebauer–Möller and
Becker–Weispfenning (Groebner bases); Cayley-Menger and Schoenberg; FLINT / python-flint and SymPy.
See the paper for the full references.

This release: %d files, %s, built on %s.
""" % (counts_table, gb(kill_bytes),
       ("" if cm_in else ", the Cayley-Menger certificates (%s)" % gb(cm_bytes)),
       REPO_URL, n_files, gb(size_bytes) if size_bytes >= 1e9 else mb(size_bytes), date)

COUNTS_TABLE = """| n | candidates C_n | SzÖ #CGM | certified kills | kept L_n | SzÖ "up to (5)" |
|---|---|---|---|---|---|
| 4 | 25 | 25 | 1 | 24 | 24 |
| 5 | 1,193 | 1,193 | 271 | 922 | 922 |
| 6 | 537,230 | 537,230 | 517,001 | 20,229 | 20,229 |
| 7 | 14,732 | 14,732 | 10,065 | 4,667 | 4,667 |
| 8 | 1,565 | 1,565 | 0 | 1,565 | 1,565 |
| 9 | 635 | 635 | 0 | 635 | - |
| 10 | 228 | 228 | 0 | 228 | - |
| 11 | 62 | 62 | 0 | 62 | - |
| 12 | 15 | 15 | 0 | 15 | - |
| 13 | 3 | 3 | 0 | 3 | - |
| 14 | 0 | 0 | - | - | - |"""

def citation_cff(date):
    return """cff-version: 1.2.0
message: "If you use this software or data, please cite it as below."
title: "erdos132-six-distance-sets: code, pattern lists, logs and certificates for a computer-assisted replication of the planar six-distance classification"
type: software
authors:
  - family-names: Bakeas
    given-names: Vasileios
    affiliation: "Department of Mechanical Engineering, University of Thessaly, Volos, Greece"
    orcid: "https://orcid.org/0009-0002-9714-9372"
version: "1.0.0"
date-released: "%s"
repository-code: "%s"
license:
  - MIT
  - CC-BY-4.0
keywords:
  - few-distance sets
  - planar six-distance sets
  - Erdős problem 132
  - Groebner bases
  - Nullstellensatz certificates
  - computer-assisted proof
abstract: "Independent computer-assisted replication of Theorem 16 of Szöllősi and Östergård (2020): every planar set with at most 6 distances has at most 13 points, and the 13-point ones are the regular 13-gon, the regular 12-gon with its centre and the regular hexagram with its centre, up to similarity. Unrefereed; made with substantial help from AI models (Claude, Anthropic)."
# doi: add after the Zenodo upload
""" % (date, REPO_URL)

# ------------------------------------------------------------------ main
def main():
    global LOGF
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT, help="the 'Erdos 132' folder (default: the parent of P08)")
    ap.add_argument("--manifest", default=None, help="default: <root>/P07/manifest/manifest.tsv")
    ap.add_argument("--out", default=None, help="default: <root>/release")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--part-gb", type=float, default=10.0)
    ap.add_argument("--date", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--test-tree", action="store_true", help=argparse.SUPPRESS)   # sandbox test on a mock tree
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    out = os.path.abspath(args.out or os.path.join(root, "release"))
    man = os.path.abspath(args.manifest or os.path.join(root, "P07", "manifest", "manifest.tsv"))
    os.makedirs(out, exist_ok=True)
    LOGF = open(os.path.join(out, "p08_make_archive.log"), "w", encoding="utf-8")
    T0 = time.time()
    log("p08_make_archive.py  started %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    log("  Python %s on %s" % (sys.version.split()[0], platform.platform()))
    log("  script content SHA-256 %s" % hash_file(os.path.abspath(__file__), "content")[1])
    log("  root %s" % root)
    log("  output %s" % out)
    log("  AI-generated (Claude, Anthropic); reads P03 ... P08, writes only into the output folder.")
    # never write inside the project folders
    for top in ("P03", "P04", "P05", "P06", "P06b", "P07", "P08"):
        if os.path.normcase(out).startswith(os.path.normcase(os.path.join(root, top)) + os.sep):
            check(False, "the output folder must not be inside %s" % top)
            return finish(T0, out)
    # ---------------- manifest
    log("")
    log("MANIFEST %s" % man)
    if not check(os.path.isfile(man), "manifest.tsv exists"):
        return finish(T0, out)
    mk, mh = hash_file(man, "content")
    if args.test_tree:
        log("  TEST MODE (mock tree): the accepted hashes of the two manifest files are replaced by those on disk")
        KNOWN["P07/manifest/manifest.tsv"] = mh
        ms = os.path.join(root, "P07", "manifest", "manifest_summary.md")
        if os.path.isfile(ms):
            KNOWN["P07/manifest/manifest_summary.md"] = hash_file(ms, "content")[1]
        for p_ in FIXED_P07:
            pass
    check(mh == KNOWN["P07/manifest/manifest.tsv"],
          "manifest.tsv content SHA-256 %s = the accepted value 3ad27d14...f0fe" % mh)
    with open(man, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    check(len(rows) > 0 and set(rows[0].keys()) >= {"path", "size_bytes", "sha256", "hash_kind", "role"},
          "manifest.tsv has %d rows and the columns path, size_bytes, sha256, hash_kind, role" % len(rows))
    log("  %d files, %s" % (len(rows), gb(sum(int(r["size_bytes"]) for r in rows))))
    inc, certs, skipped, cm_total, cm_in = select(rows)
    log("")
    log("SELECTION (rules of the P08 prompt)")
    log("  to copy from the manifest: %d files, %s" % (len(inc), mb(sum(int(r["size_bytes"]) for r in inc))))
    log("  certificate files kept out (archived separately): %d files, %s" % (len(certs), gb(sum(int(r["size_bytes"]) for r in certs))))
    log("  Cayley-Menger certificates: %s -> %s" % (gb(cm_total), "included (below 1 GB)" if cm_in else "kept out (not below 1 GB)"))
    for k, (n, s) in sorted(skipped.items()):
        log("  not copied (%s): %d files, %s" % (k, n, gb(s) if s >= 1e8 else mb(s)))
    big = [r for r in inc if int(r["size_bytes"]) > MAX_FILE]
    check(not big, "no selected file is above 100 MB")
    check(all(not is_kill_cert(r["path"], r["role"]) or re.match(r"^P07/cm(_pilot)?/certs/", r["path"]) for r in inc),
          "no kill-certificate bundle is selected")
    for p, h in FIXED_P07.items():
        rr = [r for r in rows if r["path"] == p]
        check(len(rr) == 1 and rr[0]["sha256"] == h, "%s in the manifest is the fixed version (content %s...)" % (p, h[:12]))
    # ---------------- plan
    log("")
    log("CERTIFICATE PLAN")
    n_c, s_c, levels = write_plan(certs, out, args.part_gb, mh)
    log("  %s: %d files, %s in %d folders; hash lists in %s" % (os.path.join(out, "certificates_plan.md"), n_c, gb(s_c),
        len(set(folder_of(r["path"]) for r in certs)), os.path.join(out, "certificates_hashes")))
    for lab in sorted(levels):
        log("    %-45s %6d files  %s" % (lab, len(levels[lab]), gb(sum(int(r["size_bytes"]) for r in levels[lab]))))
    if args.plan_only:
        log("")
        log("--plan-only: nothing copied")
        return finish(T0, out, plan_only=True)
    # ---------------- copy + verify
    repo = os.path.join(out, REPO_NAME)
    os.makedirs(repo, exist_ok=True)
    log("")
    log("COPY AND VERIFY into %s" % repo)
    sums = []          # (relpath in repo, kind, sha, source of the check)
    bad = 0; missing = 0; t = time.time()
    for i, r in enumerate(sorted(inc, key=lambda r: r["path"])):
        src = os.path.join(root, *r["path"].split("/"))
        dst = os.path.join(repo, *r["path"].split("/"))
        if not os.path.isfile(src):
            missing += 1
            log("  MISSING %s" % r["path"]); continue
        if os.path.getsize(src) != int(r["size_bytes"]):
            bad += 1
            log("  SIZE MISMATCH %s: %d on disk, %s in the manifest" % (r["path"], os.path.getsize(src), r["size_bytes"])); continue
        k, h = hash_file(src, r["hash_kind"])
        if h != r["sha256"]:
            bad += 1
            log("  HASH MISMATCH %s (%s): %s on disk, %s in the manifest" % (r["path"], k, h, r["sha256"])); continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not (os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(src) and hash_file(dst, r["hash_kind"])[1] == h):
            shutil.copyfile(src, dst)
        k2, h2 = hash_file(dst, r["hash_kind"])
        if h2 != h:
            bad += 1
            log("  COPY MISMATCH %s" % r["path"]); continue
        sums.append((r["path"], k2, h2, "manifest"))
        if (i + 1) % 500 == 0:
            log("  ... %d / %d (%.0f s)" % (i + 1, len(inc), time.time() - t))
    check(missing == 0, "every selected file exists on this PC (%d missing)" % missing)
    check(bad == 0, "every copied file has the size and hash listed in manifest.tsv, before and after copying (%d bad)" % bad)
    # ---------------- files that are not in the manifest
    log("")
    log("FILES NOT IN THE MANIFEST")
    pkg = {}
    pkg_file = os.path.join(HERE, "SHA256SUMS.txt")
    if check(os.path.isfile(pkg_file), "P08\\SHA256SUMS.txt (hashes of the P08 package files) exists"):
        for line in open(pkg_file, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"): continue
            parts = line.split(None, 2)
            if len(parts) == 3:
                pkg[parts[2].replace("\\", "/")] = (parts[1], parts[0])     # path -> (kind, sha)
    extra = []
    for rel, kh in sorted(KNOWN.items()):
        extra.append((rel, os.path.join(root, *rel.split("/")), rel, ("content", kh), "accepted by the orchestrator"))
    mlog = "P07/manifest/p07_manifest.log"
    extra.append((mlog, os.path.join(root, *mlog.split("/")), mlog, None, "new"))
    # package files of P08 (verified against P08\SHA256SUMS.txt)
    for prel, (kind, sha) in sorted(pkg.items()):
        src = os.path.join(HERE, *prel.split("/"))
        if prel.startswith("orchestrator_checks/"):
            dst = prel
        elif prel.startswith("paper/"):
            dst = prel
        else:
            dst = "P08/" + prel
        if prel.startswith("paper/") and not prel.endswith((".tex", ".pdf", ".bib")):
            continue
        extra.append((dst, src, "P08/" + prel, (kind, sha), "P08 package"))
    # files made by P08 on this PC
    for prel in ("variant_test/p08_variants.log", "variant_test/p08_variants_results.json"):
        src = os.path.join(HERE, *prel.split("/"))
        extra.append(("P08/" + prel, src, "P08/" + prel, None, "new"))
    for dst_rel, src, label, expect, origin in extra:
        if not os.path.isfile(src):
            if origin == "new":
                log("  (not present, skipped: %s)" % label)
                continue
            check(False, "%s exists" % label); continue
        if expect is not None:
            k, h = hash_file(src, expect[0])
            if not check(h == expect[1], "%s: %s hash = expected (%s, %s...)" % (label, k, origin, expect[1][:12])):
                continue
        dst = os.path.join(repo, *dst_rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        k2, h2 = hash_file(dst)
        if expect is not None and expect[0] == k2:
            check(h2 == expect[1], "%s copied unchanged" % dst_rel)
        sums.append((dst_rel, k2, h2, origin))
    # ---------------- generated files
    log("")
    log("GENERATED FILES")
    kill_bytes = sum(int(r["size_bytes"]) for r in certs if not re.match(r"^P07/cm(_pilot)?/certs/", r["path"]))
    gen = {"README.md": readme_text(COUNTS_TABLE, 0, 0, cm_in, args.date, kill_bytes, cm_total), "LICENSE": MIT, "LICENSE-DATA.md": CCBY,
           "CITATION.cff": citation_cff(args.date)}
    for name, txt in gen.items():
        with open(os.path.join(repo, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
    # plan + hash lists into the repo too
    shutil.copyfile(os.path.join(out, "certificates_plan.md"), os.path.join(repo, "certificates_plan.md"))
    hsrc = os.path.join(out, "certificates_hashes"); hdst = os.path.join(repo, "certificates_hashes")
    os.makedirs(hdst, exist_ok=True)
    for f in sorted(os.listdir(hsrc)):
        shutil.copyfile(os.path.join(hsrc, f), os.path.join(hdst, f))
    # README with the final numbers (files and size before SHA256SUMS)
    def repo_files():
        out_ = []
        for dp, dn, fn in os.walk(repo):
            dn.sort()
            for f in sorted(fn):
                out_.append(os.path.join(dp, f))
        return out_
    files = repo_files()
    size = sum(os.path.getsize(f) for f in files)
    with open(os.path.join(repo, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(readme_text(COUNTS_TABLE, len(files) + 1, size, cm_in, args.date, kill_bytes, cm_total))
    # SHA256SUMS.txt over everything
    files = [f for f in repo_files() if os.path.basename(f) != "SHA256SUMS.txt"]
    origin = {p: o for p, k, h, o in sums}
    lines = ["# SHA-256 of every file in this repository (except this file).",
             "# columns: sha256  kind  path   (kind: content = SHA-256 with CRLF -> LF; raw = SHA-256 of the bytes)",
             "# origin of the check, per file, is in the last column: manifest = verified against P07/manifest/manifest.tsv,",
             "# P08 package / accepted by the orchestrator = verified against those hashes, new/generated = made by P08 on this PC."]
    for fpath in files:
        rel = os.path.relpath(fpath, repo).replace(os.sep, "/")
        k, h = hash_file(fpath)
        lines.append("%s  %s  %s  [%s]" % (h, k, rel, origin.get(rel, "generated")))
    with open(os.path.join(repo, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    # ---------------- final checks
    log("")
    log("FINAL CHECKS")
    allf = repo_files()
    total = sum(os.path.getsize(f) for f in allf)
    check(all(os.path.getsize(f) <= MAX_FILE for f in allf), "no file in the repository folder is above 100 MB")
    names = [os.path.relpath(f, repo).replace(os.sep, "/") for f in allf]
    cmrx = r"^P07/cm(_pilot)?/certs/"
    check(not any(re.search(r"(^|/)certs[^/]*/", n) and not (cm_in and re.match(cmrx, n)) for n in names),
          "no certs* folder in the repository%s" % (" (except the Cayley-Menger certificates, below 1 GB)" if cm_in else ""))
    check(not any(n.endswith(".jsonl.gz") and "certs" in n.lower() and not (cm_in and re.match(cmrx, n)) for n in names),
          "no kill-certificate .jsonl.gz file in the repository")
    for need in ("README.md", "LICENSE", "LICENSE-DATA.md", "CITATION.cff", "SHA256SUMS.txt", "certificates_plan.md",
                 "P07/manifest/manifest.tsv", "P07/manifest/manifest_summary.md",
                 "P07/t1/leaf_R13.json", "P07/t1/leaf_H13.json", "P07/t1/leaf_R12_plus_centre.json",
                 "P07/p07_check2.py", "P07/p07_util.py", "P03/p03_cert_check.py"):
        check(need in names, "%s is in the repository" % need)
    check(any(n.startswith("paper/") and n.endswith(".pdf") for n in names) and any(n.startswith("paper/") and n.endswith(".tex") for n in names),
          "the paper (.tex and .pdf) is in the repository")
    check(any(n.startswith("orchestrator_checks/") for n in names), "the orchestrator's check scripts are in the repository")
    log("")
    log("repository folder: %s" % repo)
    log("  %d files, %s (%d bytes)" % (len(allf), mb(total), total))
    rel_total = 0
    for dp, dn, fn in os.walk(out):
        for f in fn:
            rel_total += os.path.getsize(os.path.join(dp, f))
    log("release folder (repository + plan + hash lists + log): %s" % mb(rel_total))
    return finish(T0, out)

def finish(T0, out, plan_only=False):
    log("")
    log("Total runtime %.1f s" % (time.time() - T0))
    log("RESULT: PASS" if not FAILS else "RESULT: FAIL %s" % FAILS[0])
    return 0 if not FAILS else 1
TEST_TREE = False

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("RESULT: FAIL exception %r" % (e,))
        sys.exit(1)
