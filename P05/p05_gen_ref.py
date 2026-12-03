# -*- coding: utf-8 -*-
"""
p05_gen_ref.py   (Erdos #132, worker prompt P05, task T1(e))  --  slow, independent reference generator

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
It computes the same thing as p05_gen.py, by the plainest possible method, so
that the two can be compared:

    C_n(L) = { canonical n-point patterns v with <= 6 colours :
               every (n-1)-point sub-pattern of v is in L }

* pure Python, no numpy, no relabelling table; it shares NO code with
  p05_gen.py (only the file format is the same);
* a canonical form is computed by brute force: try all k! orders of the
  points, rename colours by first appearance, take the smallest vector;
* "v is canonical" is tested the same way (all n! orders);
* exact pruning while the new column is filled: after m entries the
  sub-pattern on {0..m-1, new} must be (up to relabelling) a sub-pattern of a
  member of L.  (If v is in C_n(L), that set lies inside v - j for any later
  point j, and v - j is in L.)  The sub-pattern lists are computed by brute
  force too.  --nopru switches this off (the pure definition, slower).
It also builds controls7.txt: the canonical forms (brute force) of all
7-point subsets of the exact planar control sets of p03_core.control_sets()
(same seed as P03).

Commands (sandbox / optional; slow):
    python p05_gen_ref.py --input LIST --out FILE            C_n(LIST)
    python p05_gen_ref.py --controls7 controls7.txt          build the level-7 controls
    python p05_gen_ref.py --check-children PARENTS --input LIST --gen-output CN.txt.gz [--nopru]
                    completeness: for each parent in PARENTS, the brute-force children
                    must all be in the generator's output (and the output's children of
                    that parent must be exactly them)
    python p05_gen_ref.py --check-sound SAMPLE --input LIST   soundness of sampled output patterns
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, gzip, hashlib, itertools, argparse, random

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------------------
# file reading / writing (the only thing shared in spirit with p05_gen.py: the format)
# ---------------------------------------------------------------------------

def read_patterns(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        txt = f.read().decode("ascii").replace("\r\n", "\n")
    return [s.split()[0] for s in txt.split("\n") if s.strip() and not s.startswith("#")]


def list_hash(lines):
    return hashlib.sha256("".join(s + "\n" for s in lines).encode("ascii")).hexdigest()


def write_patterns(path, lines):
    raw = "".join(s + "\n" for s in lines).encode("ascii")
    with open(path + ".tmp", "wb") as f:
        f.write(gzip.compress(raw, 9, mtime=0) if path.endswith(".gz") else raw)
    os.replace(path + ".tmp", path)
    h = hashlib.sha256(raw).hexdigest()
    with open(path + ".content.sha256", "w", encoding="ascii", newline="\n") as f:
        f.write("%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n" % (h, os.path.basename(path)))
    return h


# ---------------------------------------------------------------------------
# brute-force pattern code (own implementation)
# ---------------------------------------------------------------------------

def pos(i, j):
    """Index of edge {i, j} in the vector (0,1),(0,2),(1,2),(0,3),(1,3),(2,3),..."""
    a, b = (i, j) if i < j else (j, i)
    return b * (b - 1) // 2 + a


def npts(length):
    k = 1
    while k * (k - 1) // 2 < length:
        k += 1
    return k


def first_appearance(seq):
    names = {}
    return tuple(names.setdefault(c, len(names)) for c in seq)


_ORDERS = {}


def orders(k):
    """For each order (o_0, ..., o_{k-1}) of k points: the list of vector positions
    read in the new edge order (new point a = old point o_a)."""
    if k not in _ORDERS:
        pairs = [(a, b) for b in range(1, k) for a in range(b)]
        _ORDERS[k] = [tuple(pos(o[a], o[b]) for (a, b) in pairs) for o in itertools.permutations(range(k))]
    return _ORDERS[k]


def canon(vec):
    """Brute-force canonical form: smallest first-appearance vector over all k! orders."""
    k = npts(len(vec))
    best = None
    for ix in orders(k):
        w = first_appearance([vec[t] for t in ix])
        if best is None or w < best:
            best = w
    return best


def is_canonical(vec):
    vec = tuple(vec)
    if first_appearance(vec) != vec:
        return False
    k = npts(len(vec))
    for ix in orders(k):
        if first_appearance([vec[t] for t in ix]) < vec:
            return False
    return True


def sub(vec, pts):
    """The sub-pattern on the points pts (in this order), as a raw vector."""
    k = len(pts)
    return tuple(vec[pos(pts[a], pts[b])] for b in range(1, k) for a in range(b))


def digits(s):
    return tuple(int(c) for c in s)


def text(v):
    return "".join(str(c) for c in v)


class Ref:
    """C_n(L) by brute force."""

    def __init__(self, L, prune=True):
        self.L = sorted(set(L))
        self.Lset = set(digits(s) for s in self.L)
        self.m = npts(len(self.L[0]))              # points of the members
        self.n = self.m + 1
        self.memo = {}
        self.prune = prune
        self.shadow = {}
        if prune:
            # S_s = canonical forms of all s-point sub-patterns of the members, s = 3..m-1
            for s in range(3, self.m):
                S = set()
                for x in self.L:
                    v = digits(x)
                    for pts in itertools.combinations(range(self.m), s):
                        S.add(self.cf(sub(v, pts)))
                self.shadow[s] = S

    def cf(self, raw):
        key = first_appearance(raw)
        c = self.memo.get(key)
        if c is None:
            c = canon(key)
            self.memo[key] = c
        return c

    def children(self, ps):
        p = digits(ps)
        m, n = self.m, self.n
        k = max(p) + 1
        out = []

        def rec(col, kk):
            t = len(col)
            if t >= 2:
                s = t + 1                          # points of the sub-pattern {0..t-1, new}
                if 3 <= s <= m and (self.prune or s == m):
                    w = sub(p, list(range(t))) + tuple(col)
                    c = self.cf(w)
                    if s == m:
                        if c not in self.Lset:
                            return
                    elif c not in self.shadow[s]:
                        return
            if t == m:
                v = p + tuple(col)
                for j in range(n):
                    if self.cf(sub(v, [i for i in range(n) if i != j])) not in self.Lset:
                        return
                if is_canonical(v):
                    out.append(text(v))
                return
            for c in range(min(kk + 1, 6)):
                rec(col + [c], max(kk, c + 1))

        rec([], k)
        return sorted(out)

    def all_children(self, progress=True):
        res = []
        t0 = time.time()
        for i, ps in enumerate(self.L):
            res.extend(self.children(ps))
            if progress and (i + 1) % max(1, len(self.L) // 10) == 0:
                print("    %d / %d parents, %d children, %.0f s" % (i + 1, len(self.L), len(res), time.time() - t0))
                sys.stdout.flush()
        return sorted(res)


# ---------------------------------------------------------------------------
# level-7 controls (brute force, from the exact planar sets of p03_core.control_sets)
# ---------------------------------------------------------------------------

def controls_n(n, seed=20261126):
    sys.path.insert(0, HERE)
    import p03_core                                   # only for the exact point sets (same seed as P03)
    sets = p03_core.control_sets(seed=seed)
    out = {}
    for name, pts, key, nd in sets:
        seen = set()
        for S in itertools.combinations(pts, n):
            vals = [key(S[a], S[b]) for b in range(1, n) for a in range(b)]
            raw = first_appearance(vals)
            if raw in seen:
                continue
            seen.add(raw)
            if max(raw) + 1 > 6:
                continue
            c = text(canon(raw))
            out.setdefault(c, name)
    return out


def main():
    ap = argparse.ArgumentParser(description="slow independent reference generator (P05 T1(e))")
    ap.add_argument("--input")
    ap.add_argument("--out")
    ap.add_argument("--nopru", action="store_true", help="no pruning (the pure definition)")
    ap.add_argument("--controls7", default=None, help="write the level-7 control list to this file")
    ap.add_argument("--check-children", default=None, help="file of parents to check completely")
    ap.add_argument("--check-sound", default=None, help="file of sampled output patterns to check")
    ap.add_argument("--gen-output", default=None)
    a = ap.parse_args()
    t0 = time.time()
    print("p05_gen_ref.py  (P05 T1(e); pure Python, brute force)  started %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python %s" % sys.version.split()[0])
    with open(os.path.abspath(__file__), "rb") as f:
        print("this script: content SHA-256 %s" % hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest())
    fails = []
    if a.controls7:
        c7 = controls_n(7)
        lst = sorted(c7)
        h = write_patterns(a.controls7, lst)
        print("controls7: %d distinct canonical 7-point patterns from the control sets; content SHA-256 %s" % (len(lst), h))
        bysrc = {}
        for c, nm in c7.items():
            bysrc[nm] = bysrc.get(nm, 0) + 1
        for nm in sorted(bysrc):
            print("   %-45s %d" % (nm, bysrc[nm]))
    if a.input and a.out:
        L = read_patterns(a.input)
        R = Ref(L, prune=not a.nopru)
        print("input %s: %d patterns of %d points; pruning %s" % (a.input, len(R.L), R.m, "on" if R.prune else "OFF"))
        res = R.all_children()
        h = write_patterns(a.out, res)
        print("C_%d(L): %d patterns; pattern-list content SHA-256 %s" % (R.n, len(res), h))
    if a.check_children:
        L = read_patterns(a.input)
        R = Ref(L, prune=not a.nopru)
        G = read_patterns(a.gen_output)
        byp = {}
        for v in G:
            byp.setdefault(v[:len(R.L[0])], []).append(v)
        P = read_patterns(a.check_children)
        tot = 0
        for ps in P:
            ref = R.children(ps)
            got = sorted(byp.get(ps, []))
            tot += len(ref)
            ok = ref == got
            print("  parent %s: brute force %d children, generator %d -> %s" % (ps, len(ref), len(got), "same" if ok else "DIFFERENT"))
            if not ok:
                fails.append("children of %s differ" % ps)
        print("completeness check: %d parents, %d children compared" % (len(P), tot))
    if a.check_sound:
        L = read_patterns(a.input)
        Ls = set(digits(s) for s in L)
        m = npts(len(L[0]))
        S = read_patterns(a.check_sound)
        bad = 0
        memo = {}
        for vs in S:
            v = digits(vs)
            n = npts(len(v))
            ok = is_canonical(v) and max(v) < 6
            for j in range(n):
                w = first_appearance(sub(v, [i for i in range(n) if i != j]))
                if w not in memo:
                    memo[w] = canon(w)
                ok = ok and memo[w] in Ls
            if not ok:
                bad += 1
                print("  NOT SOUND: %s" % vs)
        print("soundness check: %d sampled output patterns, %d not canonical or not hereditary" % (len(S), bad))
        if bad:
            fails.append("%d unsound outputs" % bad)
    print("total %.0f s" % (time.time() - t0))
    print("RESULT: PASS" if not fails else "RESULT: FAIL " + "; ".join(fails[:3]))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
