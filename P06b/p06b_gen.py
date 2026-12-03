# -*- coding: utf-8 -*-
"""
p06b_gen.py   (Erdos #132, worker prompt P06b, task T3)  --  level n from L_{n-1}, for any n (used for n >= 9)

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
Input: a list L of canonical (n-1)-point colour patterns (the verified, recertified list of
the level below).  Output: C_n(L) = every canonical n-point pattern with at most 6 colours
ALL of whose (n-1)-point sub-patterns are in L (heredity, SzO Lemma 7), in exactly the
format of p05_gen.py (three '#' header lines, sorted, LF, gzip with mtime 0, a
.content.sha256 sidecar, perparent<n>.tsv).

  --level 8   runs the UNCHANGED ..\\P05\\p05_gen.py (numpy tables; it works up to n = 8)
              after checking its content hash, as P06 did for level 7.
  --level 9.. uses this file's own generator (plain Python, no numpy), because p05_gen.py's
              64-bit keys are too short for n >= 9 (P05 report, 5(h), option 2).

How the own generator works (exact; the proofs are in P06b_report.md, T3):
  * Canonical form = the smallest first-appearance vector over all orders of the points.
    The vector is ordered column by column, so the first C(k-1,2) entries of the canonical
    form of a k-point pattern w are the smallest canonical form of its (k-1)-point
    sub-patterns.  So canon(w) and the list of ALL point orders that give it are computed
    from canon(w - i) and their orders, i = 0..k-1 (the rule of canon6_via_table5 in
    p03_core.py, applied recursively, with memoisation instead of a stored table).
  * Every child v of a parent p (v = p + a new last point) has v - (n-2) in L.  The first
    n-2 points of v carry the canonical prefix r of p, so the new point's colours towards
    points 0..n-3 must be an "extension column" of r that turns r into a member of L.  These
    columns are collected once from every member q of L and every point i of q (with all
    orders of q - i that give r).  Colours that do not occur in r are matched to the colours
    of p that are not in r, or to new colours, in every possible way.  The colour of the
    last edge (point n-2 to the new point) is tried in every possible way.
  * Every candidate is then checked exactly: all its n sub-patterns of n-1 points must be in
    L (a quick invariant first, then the canonical form), and it must be canonical.

Commands (Anaconda Prompt, env c7, in the P06b folder):
    python p06b_gen.py --level 8          C8 from ..\\P06\\recert7\\L7_v2.txt with ..\\P05\\p05_gen.py, into gen8\\
    python p06b_gen.py --level 9          C9 from recert8\\L8_v2.txt with the own generator, into gen9\\
    python p06b_gen.py --level 9 --status progress (read-only)
Options: --workers N (default 7).  Resumable: the same command continues after an interruption.
Every level checks that all patterns of controls<n>.txt are in the output (FATAL if not).
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, collections, pickle, hashlib, subprocess, itertools
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
from p06b_util import Fatal

NCOL = 6                    # at most 6 colours (distances)
CHUNK = 25                  # parents per task
MEMO_MAX = 600000           # canonical-form memo entries per size before that size's memo is cleared


# ---------------------------------------------------------------------------
# 1. canonical forms (recursive, memoised)
# ---------------------------------------------------------------------------

def eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def rename(seq):
    m = {}
    return tuple(m.setdefault(c, len(m)) for c in seq)


def sub_vec(w, pts):
    """Pattern induced on the points pts (in this order), renamed by first appearance."""
    k = len(pts)
    return rename([w[eidx(pts[a], pts[b])] for b in range(1, k) for a in range(b)])


class Canon:
    """canon(w) for a first-appearance vector w of k points: (canonical vector, list of ALL
    point orders o of w with rename(w relabelled by o) == canonical vector)."""

    def __init__(self):
        self.memo = collections.defaultdict(dict)
        self.calls = 0

    def co(self, w, k, store=True):
        if k <= 3:
            return self._brute(w, k)
        d = self.memo[k]
        r = d.get(w)
        if r is not None:
            return r
        self.calls += 1
        best_pre, cands = None, []
        for i in range(k):
            others = tuple(a for a in range(k) if a != i)
            cs, ords = self.co(sub_vec(w, others), k - 1)
            if best_pre is None or cs < best_pre:
                best_pre, cands = cs, [(others, ords, i)]
            elif cs == best_pre:
                cands.append((others, ords, i))
        best, ach = None, []
        for others, ords, i in cands:
            for o in ords:
                order = tuple(others[x] for x in o) + (i,)
                v = sub_vec(w, order)
                if best is None or v < best:
                    best, ach = v, [order]
                elif v == best:
                    ach.append(order)
        r = (best, tuple(ach))
        if store:
            if len(d) >= MEMO_MAX:
                d.clear()
            d[w] = r
        return r

    @staticmethod
    def _brute(w, k):
        best, ach = None, []
        for o in itertools.permutations(range(k)):
            v = sub_vec(w, o)
            if best is None or v < best:
                best, ach = v, [o]
            elif v == best:
                ach.append(o)
        return best, tuple(ach)


def signature(w, k):
    """An invariant of the pattern up to point order and colour names (quick filter only):
    the sorted colour multiplicities of the whole pattern and, for every point, the sorted
    multiplicities of the colours of its edges (sorted over the points)."""
    tot = [0] * NCOL
    for c in w:
        tot[c] += 1
    per = []
    for x in range(k):
        cnt = [0] * NCOL
        for e in _INC[k][x]:
            cnt[w[e]] += 1
        per.append(tuple(sorted(c for c in cnt if c)))
    return (tuple(sorted(c for c in tot if c)), tuple(sorted(per)))


def _sig_minus(v, n, j, cnt, tot):
    """signature(v - j) computed from the colour counts of v (no renaming needed: it is an invariant)."""
    t = list(tot)
    inc = _INC[n]
    for e in inc[j]:
        t[v[e]] -= 1
    per = []
    for x in range(n):
        if x == j:
            continue
        c = list(cnt[x])
        c[v[eidx(x, j)]] -= 1
        per.append(tuple(sorted(a for a in c if a)))
    return (tuple(sorted(a for a in t if a)), tuple(sorted(per)))


class _Inc(dict):
    """_INC[k][x] = positions of the edges at point x in a k-point vector."""
    def __missing__(self, k):
        v = [[eidx(x, y) for y in range(k) if y != x] for x in range(k)]
        self[k] = v
        return v


_INC = _Inc()


def text(v):
    return "".join(str(c) for c in v)


# ---------------------------------------------------------------------------
# 2. the generator
# ---------------------------------------------------------------------------

def build_ext(L, m, CN):
    """EXT[r] = set of columns (in the colour names of the canonical (m-1)-point pattern r;
    colours not in r get the names max(r)+1, ... by first appearance in the column) such that
    r + that column is a member of L up to relabelling.  Built from every member q and every
    point i of q, with ALL orders of q - i that give r."""
    ext = collections.defaultdict(set)
    for qs in L:
        q = tuple(int(c) for c in qs)
        for i in range(m):
            others = tuple(a for a in range(m) if a != i)
            cs, ords = CN.co(sub_vec(q, others), m - 1)
            for o in ords:
                pts = [others[x] for x in o]
                cmap = {}
                for b in range(1, m - 1):
                    for a in range(b):
                        cmap.setdefault(q[eidx(pts[a], pts[b])], len(cmap))
                nxt = max(cs) + 1 if cs else 0
                if m - 1 == 1:
                    nxt = 0
                col = []
                for a in range(m - 1):
                    c = q[eidx(pts[a], i)]
                    if c not in cmap:
                        cmap[c] = nxt
                        nxt += 1
                    col.append(cmap[c])
                ext[cs].add(tuple(col))
    return ext


def children(ps, n, Lset, sigs, ext, CN, stats):
    """All canonical children v = p + column with every (n-1)-point sub-pattern in L."""
    p = tuple(int(c) for c in ps)
    m = n - 1                       # points of p
    r = p[:comb(m - 1, 2)]          # prefix of p = the pattern on its first m-1 points (canonical)
    kp = max(p) + 1 if p else 1
    kr = max(r) + 1 if r else 1
    if m - 1 == 1:
        kr = 1
    pnot = list(range(kr, kp))      # colours of p that do not occur in r
    out = []
    seen = set()
    for e in ext.get(r, ()):
        enew = sorted({c for c in e if c >= kr})      # EXT's own names for colours not in r
        # injective maps of these names into (colours of p not in r) + new colours
        for choice in _maps(len(enew), pnot):
            mp = {}
            for a, c in enumerate(enew):
                mp[c] = choice[a]
            # new colours ("N") are numbered by first appearance in the column
            col, nxt = [], kp
            nmap = {}
            ok = True
            for c in e:
                if c < kr:
                    col.append(c)
                else:
                    t = mp[c]
                    if t == "N":
                        if c not in nmap:
                            nmap[c] = nxt
                            nxt += 1
                        col.append(nmap[c])
                    else:
                        col.append(t)
            if nxt > NCOL:
                continue
            for last in range(0, min(nxt + 1, NCOL)):
                v = p + tuple(col) + (last,)
                if v in seen:
                    continue
                seen.add(v)
                stats["candidates"] += 1
                if _check(v, n, p, Lset, sigs, CN, stats):
                    out.append(text(v))
    return sorted(out)


def _maps(k, pnot):
    """All assignments of k distinct EXT-new colours to distinct colours of pnot or to 'N' (new)."""
    res = []
    def rec(i, used, cur):
        if i == k:
            res.append(tuple(cur))
            return
        for c in pnot:
            if c not in used:
                used.add(c); cur.append(c)
                rec(i + 1, used, cur)
                cur.pop(); used.discard(c)
        cur.append("N")
        rec(i + 1, used, cur)
        cur.pop()
    rec(0, set(), [])
    return res


def _check(v, n, p, Lset, sigs, CN, stats):
    m = n - 1
    inc = _INC[n]
    tot = [0] * NCOL
    for c in v:
        tot[c] += 1
    cnt = []
    for x in range(n):
        c = [0] * NCOL
        for e in inc[x]:
            c[v[e]] += 1
        cnt.append(c)
    # quick invariant test first (j = n-2 is in L by construction, j = n-1 is p itself)
    for j in range(n - 2):
        if _sig_minus(v, n, j, cnt, tot) not in sigs:
            stats["rejected_signature"] += 1
            return False
    cands = [(tuple(range(m)), None, n - 1)]
    for j in range(n - 1):
        others = tuple(a for a in range(n) if a != j)
        cs, ords = CN.co(sub_vec(v, others), m)
        if cs < p:
            stats["rejected_not_canonical"] += 1
            return False
        if text(cs) not in Lset:
            stats["rejected_heredity"] += 1
            return False
        if cs == p:
            cands.append((others, ords, j))
    # canonicity: among all orders whose first n-1 points give p, none may give a smaller vector
    _, aut = CN.co(p, m)
    for others, ords, j in cands:
        for o in (aut if ords is None else ords):
            order = tuple(others[x] for x in o) + (j,)
            if sub_vec(v, order) < v:
                stats["rejected_not_canonical"] += 1
                return False
    stats["children"] += 1
    return True


# ---------------------------------------------------------------------------
# 3. workers and the run
# ---------------------------------------------------------------------------

_W = {}


def _init(state_path):
    U.set_low_priority()
    with open(state_path, "rb") as f:
        st = pickle.load(f)
    _W.update(st)
    _W["CN"] = Canon()


def _task(args):
    idx, parents, outp = args
    t0 = time.time()
    stats = collections.Counter()
    res, per = [], []
    for ps in parents:
        ch = children(ps, _W["n"], _W["Lset"], _W["sigs"], _W["ext"], _W["CN"], stats)
        res.extend(ch)
        per.append(len(ch))
    raw = "".join(s + "\n" for s in sorted(res)).encode("ascii")
    obj = {"idx": idx, "per_parent": per, "stats": dict(stats), "content_sha256": hashlib.sha256(raw).hexdigest(),
           "children": sorted(res), "t": time.time() - t0}
    U.atomic_write_bytes(outp, json.dumps(obj, separators=(",", ":")).encode("ascii"))
    return idx, len(res), time.time() - t0


def run_own(a, n, inp, out, chk, ctrl):
    m = n - 1
    L = U.read_list(inp)
    hin = U.content_hash(inp)
    print("  input: %s  (%d patterns of %d points; content SHA-256 %s)" % (inp, len(L), m, hin))
    if not chk.check(all(len(x) == comb(m, 2) for x in L) and len(set(L)) == len(L) and L == sorted(L),
                     "input: sorted, distinct, %d entries each" % comb(m, 2)):
        raise Fatal("input list malformed")
    CN = Canon()
    t0 = time.time()
    bad = [x for x in L if text(CN.co(tuple(int(c) for c in x), m)[0]) != x]
    if not chk.check(not bad, "every input pattern is canonical (own recursive canonical form; %.0f s)" % (time.time() - t0)):
        raise Fatal("input contains non-canonical patterns: %s" % bad[:3])
    os.makedirs(out, exist_ok=True)
    cd = os.path.join(out, "chunks")
    os.makedirs(cd, exist_ok=True)
    stp = os.path.join(out, "state.pickle")
    meta = os.path.join(out, "state.json")
    if os.path.exists(meta) and json.load(open(meta)).get("input_content_sha256") != hin:
        raise Fatal("%s holds a run on another input; use another folder" % out)
    t0 = time.time()
    if not (os.path.exists(stp) and os.path.exists(meta)):
        ext = build_ext(L, m, CN)
        sigs = {signature(tuple(int(c) for c in x), m) for x in L}
        st = {"n": n, "Lset": set(L), "sigs": sigs, "ext": dict(ext)}
        raw = pickle.dumps(st, protocol=4)
        U.atomic_write_bytes(stp, raw)
        U.atomic_write_json(meta, {"input_content_sha256": hin, "n": n, "state_sha256": hashlib.sha256(raw).hexdigest(),
                                   "ext_keys": len(ext), "ext_columns": sum(len(v) for v in ext.values())})
    M = json.load(open(meta))
    if not chk.check(U.file_hash(stp) == M["state_sha256"], "extension table state.pickle unchanged since it was built (%d prefixes, %d columns; %.0f s)"
                     % (M["ext_keys"], M["ext_columns"], time.time() - t0)):
        raise Fatal("state.pickle changed")
    chunks = [(i // CHUNK, L[i:i + CHUNK]) for i in range(0, len(L), CHUNK)]
    todo = [(i, ps, os.path.join(cd, "c%05d.json" % i)) for i, ps in chunks if not os.path.exists(os.path.join(cd, "c%05d.json" % i))]
    print("  %d chunks of up to %d parents; already done: %d" % (len(chunks), CHUNK, len(chunks) - len(todo)))
    sys.stdout.flush()
    t1 = time.time()
    if todo:
        import multiprocessing as mp
        W = max(1, min(a.workers, len(todo)))
        last = time.time()
        nd = 0
        with mp.get_context("spawn").Pool(W, initializer=_init, initargs=(stp,)) as pool:
            for idx, nc, tt in pool.imap_unordered(_task, todo):
                nd += 1
                if time.time() - last > 60:
                    last = time.time()
                    print("  [%s gen] %d / %d chunks done this session" % (time.strftime("%H:%M"), nd, len(todo)))
                    sys.stdout.flush()
    print("  generation: %s wall this session (%d workers)" % (U.fmt_h(time.time() - t1), max(1, min(a.workers, len(todo))) if todo else 0))
    allc, per, stats = [], [], collections.Counter()
    for i, ps in chunks:
        obj = json.load(open(os.path.join(cd, "c%05d.json" % i)))
        raw = "".join(s + "\n" for s in obj["children"]).encode("ascii")
        if hashlib.sha256(raw).hexdigest() != obj["content_sha256"] or len(obj["per_parent"]) != len(ps):
            raise Fatal("chunk %d is damaged; delete it and run again" % i)
        allc.extend(obj["children"])
        per.extend(obj["per_parent"])
        stats.update(obj["stats"])
    allc.sort()
    return L, allc, per, stats, hin


def write_output(n, L, allc, per, stats, inp, out, chk, tag):
    m = n - 1
    chk.check(len(per) == len(L), "per-parent counts for all %d parents" % len(L))
    chk.check(sum(per) == len(allc), "sum of per-parent counts = %d children" % len(allc))
    chk.check(allc == sorted(allc) and len(set(allc)) == len(allc), "the children are sorted and distinct")
    chk.check(all(len(x) == comb(n, 2) for x in allc), "every child has %d entries" % comb(n, 2))
    name = "C%d" % n
    outp = os.path.join(out, name + ".txt.gz")
    stem = os.path.splitext(os.path.basename(inp))[0]
    hdr = ["# %s: %d-point CGMs (<= 6 colours) all of whose %d-point sub-patterns are in %s (%s)" % (name, n, m, stem, tag),
           "# %s SHA-256: %s" % (os.path.basename(inp), U.content_hash(inp)),
           "# count: %d" % len(allc)]
    U.write_list(outp, hdr + allc)
    print("  %s: %d patterns   %s" % (os.path.basename(outp), len(allc), U.hash_line(outp)))
    print("  (pattern lines only, without the 3 header lines: content SHA-256 %s)" % U.list_hash(allc))
    bycol = collections.Counter(int(max(x)) + 1 for x in allc)
    print("  by number of colours: %s" % dict(sorted(bycol.items())))
    print("  statistics: %s" % dict(sorted(stats.items())))
    pp = os.path.join(out, "perparent%d.tsv" % n)
    U.atomic_write_bytes(pp, ("parent\tchildren\n" + "".join("%s\t%d\n" % (x, y) for x, y in zip(L, per))).encode("ascii"))
    dist = collections.Counter(per)
    print("  per-parent child counts: %d parents with 0 children; max %d; full table in %s (%s)"
          % (dist.get(0, 0), max(per) if per else 0, os.path.basename(pp), U.hash_line(pp)))
    return outp


def summarise(n, out, outp, inp, chk, ctrl, t_total, extra=None):
    allc = U.read_list(outp)
    hc = U.content_hash(outp)
    hl = U.list_hash(allc)
    if ctrl:
        cl = U.read_list(ctrl)
        s = set(allc)
        miss = [c for c in cl if c not in s]
        if not chk.check(not miss, "every control pattern of %s (%d) is in the output (%d missing)" % (os.path.basename(ctrl), len(cl), len(miss))):
            raise Fatal("controls missing from C%d -- the generator lost a REAL planar pattern; stop and report (%s)" % (n, miss[:3]))
    bycol = collections.Counter(int(max(x)) + 1 for x in allc)
    print("\n  RESULT (numbers only)")
    print("  |L_%d| = %d;  |C%d| = %d   (SzO Table 9, #CGM at n = %d: %s)" % (n - 1, len(U.read_list(inp)), n, len(allc), n,
                                                                            U.SZO_C.get(n, "-")))
    res = {"level": n, "input": inp, "input_content_sha256": U.content_hash(inp), "n_input": len(U.read_list(inp)),
           "n_C": len(allc), "C_content_sha256": hc, "C_lines_sha256": hl, "by_colours": {str(k): v for k, v in bycol.items()},
           "controls": os.path.basename(ctrl) if ctrl else None, "wall_s": t_total, "szo_C": U.SZO_C.get(n)}
    if extra:
        res.update(extra)
    U.atomic_write_json(os.path.join(out, "gen%d_summary.json" % n), res)
    return res


def run_p05(a, n, inp, out, chk, ctrl):
    """Level <= 8: the unchanged ..\\P05\\p05_gen.py (content hashes checked first), as a separate program."""
    for name, want in U.P05_FILES.items():
        p = os.path.join(U.P05, name)
        h = U.content_hash(p) if os.path.exists(p) else None
        if not chk.check(h == want, "..\\P05\\%s is the unchanged P05 file (%s)" % (name, (h or "missing")[:16] + "...")):
            raise Fatal("..\\P05\\%s is missing or changed" % name)
    cmd = [sys.executable, os.path.join(U.P05, "p05_gen.py"), "--input", inp, "--out", out, "--workers", str(a.workers),
           "--ram-gb", str(a.ram_gb)]
    if ctrl:
        cmd += ["--controls", ctrl]
    print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
    sys.stdout.flush()
    t0 = time.time()
    r = subprocess.run(cmd)
    print("  p05_gen.py finished in %s with exit code %d" % (U.fmt_h(time.time() - t0), r.returncode))
    if not chk.check(r.returncode == 0, "p05_gen.py ended with RESULT: PASS (its own log: p05_gen.log in %s)" % out):
        raise Fatal("p05_gen.py failed")
    return os.path.join(out, "C%d.txt.gz" % n)


def main():
    ap = argparse.ArgumentParser(description="P06b T3: C_n from L_{n-1}")
    ap.add_argument("--level", type=int, required=True)
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--engine", choices=("auto", "own", "p05"), default="auto", help=argparse.SUPPRESS)
    ap.add_argument("--input", default=None, help=argparse.SUPPRESS)       # tests: any list (then --out is required)
    ap.add_argument("--out", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--controls", default=None, help=argparse.SUPPRESS)    # tests: another control file ('none' = no check)
    ap.add_argument("--tag", default="P06b T3", help=argparse.SUPPRESS)
    a = ap.parse_args()
    n = a.level
    test = a.input is not None
    out = os.path.abspath(a.out) if a.out else U.gen_dir(n)
    if n == 7 and not test:
        print("RESULT: FAIL level 7 is generated by P06 (use --input/--out for tests)")
        return 2
    if a.status:
        cd = os.path.join(out, "chunks")
        nd = len([f for f in os.listdir(cd) if f.endswith(".json")]) if os.path.isdir(cd) else 0
        print("p06b_gen.py --level %d --status: %s; %d chunk files done; finished: %s" % (n, out, nd,
              os.path.exists(os.path.join(out, "gen%d_summary.json" % n))))
        print("RESULT: PASS (status report only)")
        return 0
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, "p06b_gen.log"))
    U.env_record("p06b_gen.py --level %d  (Erdos #132, worker prompt P06b, task T3)" % n, with_packages=False)
    U.set_low_priority()
    chk = U.Checks()
    code = 1
    t0 = time.time()
    try:
        bad = U.check_copies()
        if bad:
            raise Fatal("not the unchanged copies: %s" % bad)
        if test:
            inp = os.path.abspath(a.input)
            print("  TEST MODE: input %s, output %s" % (inp, out))
        else:
            prev = U.prev_list(n, chk)
            inp = prev["path"]
            print("  L_%d = %s (%d patterns)  [%s]" % (n - 1, inp, prev["n"], prev["source"]))
        if a.controls == "none":
            ctrl = None
        elif a.controls:
            ctrl = os.path.abspath(a.controls)
        else:
            ctrl, _ = U.load_controls(n, chk) if n in U.CONTROLS_SHA else (None, None)
        engine = a.engine if a.engine != "auto" else ("p05" if n <= 8 else "own")
        print("  generator: %s" % ("the unchanged ..\\P05\\p05_gen.py" if engine == "p05" else "this file's own generator (plain Python)"))
        with U.KeepAwake():
            if engine == "p05":
                outp = run_p05(a, n, inp, out, chk, ctrl)
                extra = {"engine": "p05_gen.py"}
            else:
                L, allc, per, stats, hin = run_own(a, n, inp, out, chk, ctrl)
                outp = write_output(n, L, allc, per, stats, inp, out, chk, a.tag)
                extra = {"engine": "p06b_gen.py", "stats": dict(stats)}
            res = summarise(n, out, outp, inp, chk, ctrl, time.time() - t0, extra)
        print("  total wall time %s" % U.fmt_h(time.time() - t0))
        code = 0 if not chk.fails else 1
    except Fatal as e:
        chk.check(False, str(e))
    except KeyboardInterrupt:
        print("\nInterrupted. Run the same command again to continue.")
        print("RESULT: FAIL interrupted")
        return 130
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
