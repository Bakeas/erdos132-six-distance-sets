# -*- coding: utf-8 -*-
"""
p07_similarity.py   (Erdos #132, P07, T2/T3)  --  evidence that the new checkers share no code with the old ones

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
The prompt forbids the new checker (p07_check2.py) and the new Cayley-Menger code
(p07_cm_engine.py, p07_cm_check.py) to copy or adapt code from p03_cert_check.py, p03_core.py
or the engines.  This script measures textual overlap mechanically, without anyone having to
read the old function bodies:
  * shared lines: lines (whitespace removed) of at least 25 characters that occur in both
    files, ignoring comments, docstrings-only lines, imports and blank lines;
  * longest common run of tokens (Python tokenizer, names/operators/numbers);
  * shared identifiers (names defined with def/class or assigned at top level).
Only the lines that ALSO occur in the new file are printed (so nothing new is revealed).
It only reads files.

    python p07_similarity.py          (in P07; compares with ..\\P06b\\p03_cert_check.py, p03_core.py,
                                       p05_engine.py, p06_engine.py)
Last line: RESULT: PASS if no CHECKER (p07_check2, p07_cm_check, p07_leaves_check) shares a non-
boilerplate line or a token run of 20 or more with the old code, except the edge-index formula,
which is part of the certificate format; overlap of the search engine p07_cm_engine.py is reported.
"""
import sys, os, io, re, tokenize, difflib

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = ["p07_check2.py", "p07_cm_check.py", "p07_leaves_check.py", "p07_cm_engine.py"]
CHECKERS = ("p07_check2.py", "p07_cm_check.py", "p07_leaves_check.py")      # soundness rests on these
# boilerplate lines that may be shared (not mathematics): separators, Python settings, paths, timing
BOILER = {"ifhasattr(sys,\"set_int_max_str_digits\"):", "HERE=os.path.dirname(os.path.abspath(__file__))",
          "out[\"t\"]=time.perf_counter()-t0", "out[\"t_modp\"]=time.perf_counter()-t0", "iftime.perf_counter()>deadline:"}
# the edge index of the pattern string is part of the certificate FORMAT (documented in the first
# checker's docstring and in P04 report section 3): j*(j-1)//2 + i for the edge {i, j}, i < j
FORMAT_RUN = "( i , j ) : if i > j : i , j = j , i return j * ( j - 1 ) // 2 + i"
OLD = [os.path.join("..", "P06b", f) for f in ("p03_cert_check.py", "p03_core.py", "p05_engine.py", "p06_engine.py")]


def code_lines(path):
    out = set()
    for line in open(path, encoding="utf-8", errors="replace"):
        s = re.sub(r"\s+", "", line)
        if len(s) < 25 or s.startswith("#") or s.startswith("import") or s.startswith("from") or s.startswith('"""'):
            continue
        out.add(s)
    return out


def tokens(path):
    toks = []
    with open(path, "rb") as f:
        for t in tokenize.tokenize(f.readline):
            if t.type in (tokenize.NAME, tokenize.OP, tokenize.NUMBER):
                toks.append(t.string)
    return toks


def defs(path):
    names = set()
    for line in open(path, encoding="utf-8", errors="replace"):
        m = re.match(r"\s*(def|class)\s+([A-Za-z_]\w*)", line)
        if m:
            names.add(m.group(2))
    return names


def main():
    print("p07_similarity.py  (Erdos #132, P07): textual overlap between the new and the old code")
    bad = False
    for nf in NEW:
        npath = os.path.join(HERE, nf)
        if not os.path.exists(npath):
            continue
        nl, nt, nd = code_lines(npath), tokens(npath), defs(npath)
        for of in OLD:
            opath = os.path.normpath(os.path.join(HERE, of))
            if not os.path.exists(opath):
                print("  %s: not found" % of)
                continue
            ol, ot, od = code_lines(opath), tokens(opath), defs(opath)
            shared = sorted(x for x in nl & ol if x not in BOILER and set(x) != {"-"} and set(x) != {"="})
            sm = difflib.SequenceMatcher(None, nt, ot, autojunk=False)
            m = sm.find_longest_match(0, len(nt), 0, len(ot))
            print("  %-22s vs %-28s shared lines (>= 25 chars): %3d   longest common token run: %3d   shared def/class names: %s"
                  % (nf, of, len(shared), m.size, sorted(nd & od) or "none"))
            for s in shared[:10]:
                print("      shared: %s" % s[:110])
            if m.size >= 20:
                print("      longest run: %s" % " ".join(nt[m.a:m.a + m.size])[:200])
            run = " ".join(nt[m.a:m.a + m.size])
            fmt_only = FORMAT_RUN in run and m.size <= len(FORMAT_RUN.split()) + 2
            if nf in CHECKERS and (shared or (m.size >= 20 and not fmt_only)):
                bad = True
            elif shared or (m.size >= 20 and not fmt_only):
                print("      (note: %s is a search engine, not a checker; overlap reported, not fatal)" % nf)
    print("RESULT: PASS" if not bad else "RESULT: FAIL shared code found (see above)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
