# -*- coding: utf-8 -*-
"""
p06b_gen_validate.py   (Erdos #132, worker prompt P06b, task T3)  --  validation of p06b_gen.py

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.
These are the sandbox validation runs of the own generator (Bakeas does not need to run them;
the logs are in reference_logs\\).  Each mode writes its log next to its output.

  --vs-p05 LIST --level n --out DIR    run p06b_gen.py (own generator) on LIST and compare the pattern
                                       lines with a reference C_n file (--ref FILE, made by p05_gen.py)
                                       or a reference pattern-lines hash (--ref-lines HASH)
  --vs-ref LIST --level n --out DIR    the same against ..\\P05\\p05_gen_ref.py (pure-Python brute force,
                                       no code shared with either generator), run as a separate program
  --samples CN_FILE --list LIST        seeded soundness and completeness samples of a finished C_n:
                                       soundness: sampled outputs are canonical and all their (n-1)-point
                                       sub-patterns are in LIST (canonical forms by the exact search of
                                       p06b_verifyn.py, own code); completeness: for sampled parents, ALL
                                       children are enumerated by an independent search (every new column,
                                       pruned only by the necessary condition that the pattern on the points
                                       already seen plus the new point is a sub-pattern of some member of
                                       LIST, then the full definition) and compared with the generator's.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, random, hashlib, subprocess, itertools, collections
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
import p06b_verifyn as V             # its standard-library canonical-form search (own code, not the generator's)


def lines_hash(lst):
    return hashlib.sha256("".join(s + "\n" for s in lst).encode("ascii")).hexdigest()


def run_gen(level, inp, out, workers, controls="none"):
    cmd = [sys.executable, os.path.join(HERE, "p06b_gen.py"), "--level", str(level), "--input", inp, "--out", out,
           "--engine", "own", "--workers", str(workers), "--controls", controls]
    print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
    sys.stdout.flush()
    t0 = time.time()
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    return r.returncode, time.time() - t0


# ---------------------------------------------------------------------------
# independent enumeration for the completeness samples
# ---------------------------------------------------------------------------

def sub_canon(v, pts, memo):
    n = len(pts)
    w = V._first_app([v[V._eidx(pts[a], pts[b])] for b in range(1, n) for a in range(b)])
    c = memo.get(w)
    if c is None:
        c = V.canon_search(w, n)
        memo[w] = c
    return c


def shadow_sets(L, m):
    """S[t] = canonical forms of all t-point sub-patterns of members of L (t = 2..m)."""
    S = collections.defaultdict(set)
    memo = {}
    for s in L:
        v = tuple(int(c) for c in s)
        for t in range(2, m + 1):
            for pts in itertools.combinations(range(m), t):
                S[t].add(sub_canon(v, pts, memo))
    return S, memo


def children_independent(ps, n, Lset, S, memo):
    """All canonical v = p + column (<= 6 colours, new colours in first-appearance order) with every
    (n-1)-point sub-pattern in L.  Pruning: after the column's first t entries, the pattern on
    points 0..t-1 and the new point must be in S[t+1] (necessary: it lies in v - j for j >= t)."""
    p = tuple(int(c) for c in ps)
    m = n - 1
    kp = max(p) + 1
    out = []
    def rec(col, k):
        t = len(col)
        if t >= 1:
            v = p + tuple(col)
            pts = list(range(t)) + [m]
            # the pattern on points 0..t-1 + new; build it from p and col directly
            w = []
            for b in range(1, t + 1):
                for a in range(b):
                    if b < t:
                        w.append(p[V._eidx(a, b)])
                    else:
                        w.append(col[a])
            if t + 1 <= m:
                w = V._first_app(w)
                c = memo.get(w)
                if c is None:
                    c = V.canon_search(w, t + 1)
                    memo[w] = c
                if c not in S[t + 1]:
                    return
        if t == m:
            v = p + tuple(col)
            if V.canon_search(v, n) != v:
                return
            for j in range(n):
                if "".join(str(c) for c in sub_canon(v, [a for a in range(n) if a != j], memo)) not in Lset:
                    return
            out.append("".join(str(c) for c in v))
            return
        for c in range(min(k + 1, 6)):
            rec(col + [c], max(k, c + 1))
    rec([], kp)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vs-p05", default=None)
    ap.add_argument("--vs-ref", default=None)
    ap.add_argument("--samples", default=None)
    ap.add_argument("--list", default=None)
    ap.add_argument("--level", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--ref-lines", default=None)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--n-sound", type=int, default=200)
    ap.add_argument("--n-parents", type=int, default=20, help="0 = all parents")
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    logp = a.log or os.path.join(os.path.abspath(a.out or "."), "p06b_gen_validate.log")
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    U.start_log(logp)
    U.env_record("p06b_gen_validate.py  (Erdos #132, P06b T3: validation of the own generator)", with_packages=False)
    chk = U.Checks()
    t0 = time.time()
    if a.vs_p05 or a.vs_ref:
        inp = os.path.abspath(a.vs_p05 or a.vs_ref)
        out = os.path.abspath(a.out)
        L = U.read_list(inp)
        print("\ninput %s: %d patterns (pattern lines %s)" % (inp, len(L), lines_hash(L)))
        rc, tg = run_gen(a.level, inp, os.path.join(out, "own"), a.workers)
        chk.check(rc == 0, "p06b_gen.py (own generator) finished with RESULT: PASS in %s" % U.fmt_h(tg))
        own = U.read_list(os.path.join(out, "own", "C%d.txt.gz" % a.level))
        ho = lines_hash(own)
        print("  own generator: %d patterns, pattern lines %s" % (len(own), ho))
        if a.vs_p05:
            if a.ref:
                ref = U.read_list(a.ref)
                hr = lines_hash(ref)
                print("  p05_gen.py reference %s: %d patterns, pattern lines %s" % (a.ref, len(ref), hr))
            else:
                hr = a.ref_lines
                print("  p05_gen.py reference pattern lines (from its log): %s" % hr)
            chk.check(ho == hr, "level %d: the own generator's pattern list is IDENTICAL to p05_gen.py's (%d patterns)" % (a.level, len(own)))
        else:
            refp = os.path.join(U.P05, "p05_gen_ref.py")
            cmd = [sys.executable, refp, "--input", inp, "--out", os.path.join(out, "ref.txt")]
            print("  running the brute-force reference: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
            sys.stdout.flush()
            tr = time.time()
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            ref = U.read_list(os.path.join(out, "ref.txt"))
            print("  p05_gen_ref.py: %d patterns, pattern lines %s (%s, exit %d)" % (len(ref), lines_hash(ref), U.fmt_h(time.time() - tr), r.returncode))
            chk.check(r.returncode == 0 and ref == own, "level %d: own generator = brute-force reference (%d patterns)" % (a.level, len(own)))
    if a.samples:
        cn = U.read_list(a.samples)
        L = U.read_list(a.list)
        n = U.npoints(len(cn[0])) if cn else U.npoints(len(L[0])) + 1
        m = n - 1
        Lset = set(L)
        rng = random.Random(a.seed)
        print("\nSAMPLES for C%d (%d patterns) from %s (%d patterns), seed %d" % (n, len(cn), a.list, len(L), a.seed))
        # soundness
        tt = time.time()
        sm = sorted(rng.sample(cn, min(a.n_sound, len(cn))))
        memo = {}
        bad = []
        for s in sm:
            v = tuple(int(c) for c in s)
            if V.canon_search(v, n) != v:
                bad.append((s, "not canonical"))
                continue
            for j in range(n):
                if "".join(str(c) for c in sub_canon(v, [x for x in range(n) if x != j], memo)) not in Lset:
                    bad.append((s, "sub-pattern %d not in the list" % j))
                    break
        chk.check(not bad, "soundness: %d seeded outputs are canonical and all their %d-point sub-patterns are in the list (%.0f s) %s"
                  % (len(sm), m, time.time() - tt, bad[:2]))
        # completeness
        tt = time.time()
        S, memo2 = shadow_sets(L, m)
        print("  sub-pattern sets of the list: %s (%.0f s)" % ({t: len(x) for t, x in sorted(S.items())}, time.time() - tt))
        bypar = collections.defaultdict(list)
        for s in cn:
            bypar[s[:comb(m, 2)]].append(s)
        withc = sorted(p for p in L if p in bypar)
        anyp = sorted(L)
        if a.n_parents <= 0 or a.n_parents >= len(L):
            pick = sorted(L)
            print("  completeness: ALL %d parents (a full independent second generation of C%d)" % (len(L), n))
        else:
            pick = sorted(set(rng.sample(withc, min(a.n_parents // 2, len(withc))) + rng.sample(anyp, min(a.n_parents - a.n_parents // 2, len(anyp)))))
        tot, diff = 0, []
        tt = time.time()
        for ps in pick:
            mine = children_independent(ps, n, Lset, S, memo2)
            gen = sorted(bypar.get(ps, []))
            tot += len(mine)
            if mine != gen:
                diff.append((ps, len(mine), len(gen)))
        chk.check(not diff, "completeness: %d %sparents (%d with children in C%d): the independent search "
                  "finds exactly the generator's %d children (%.0f s) %s" % (len(pick), "" if len(pick) == len(L) else "seeded ",
                                                                            sum(1 for p in pick if p in bypar), n, tot, time.time() - tt, diff[:3]))
        if len(pick) == len(L):
            chk.check(tot == len(cn), "the independent search over all parents finds %d children = |C%d| = %d" % (tot, n, len(cn)))
    print("\nTotal runtime: %s" % U.fmt_h(time.time() - t0))
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
