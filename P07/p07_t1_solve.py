# -*- coding: utf-8 -*-
"""
p07_t1_solve.py   (Erdos #132, worker prompt P07, task T1)  --  the 13-point leaves, solved exactly

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
The chain of P03-P06b ended with exactly three 13-point colour patterns (the list L13).
For each of them this script finds ALL complex solutions of its equation system and
decides which of them are real planar point sets:

  system (SzO Prop. 12 / eq. (5), d = 2): base point 12; the 12 x 12 matrix
      C[i][j] = d(i,12) + d(j,12) - d(i,j),  C[i][i] = 2 d(i,12),
  where d(i,j) is the squared distance of the colour of the edge {i,j}; colour 0 is set
  to 1 and colours 1..5 are the unknowns x1..x5; all 3 x 3 minors of C vanish; and the
  Rabinowitsch polynomial 1 + u * prod x_i (x_i - 1) * prod_{i<j} (x_i - x_j) vanishes.

Steps for each pattern (every decision is exact; python-flint and sympy only compute):
  (a) Groebner bases with python-flint: lex (u > x1 > ... > x5) of the full system,
      a second elimination order (u > x5 > ... > x1), and degrevlex + lex of the minors
      alone (ideal I0).  Second engine: sympy recomputes the degrevlex basis of a seeded
      subset of the minors.  Membership certificates: every element of the degrevlex
      basis G0 of I0 is written as an explicit combination of minors (linear algebra
      over Q), so the checker can verify G0 is inside I0 by multiplying out.
  (b) The eliminant is factored; each irreducible factor f gives the solutions
      x = h(t), f(t) = 0.  Real roots are isolated with rational intervals; every sign
      (positive squared distances, a positive definite 2 x 2 principal block of C) is
      decided by exact rational interval arithmetic at an isolated root.  Rank <= 2 is
      exact (all minors vanish modulo f).
  (c) The known 13-point set (regular 13-gon, regular 12-gon + centre, hexagram +
      centre) is written down exactly in its number field L; a labelling of its points
      that gives the pattern is found; its squared distances x^M (normalised so that
      colour 0 = 1) are shown EXACTLY to satisfy the triangular system.  Since f is
      irreducible, every root of f is the image of x^M under some embedding of L, and
      every embedding maps the known set onto itself (cyclotomic Galois action).  So
      every solution is the known set, up to similarity.
  (d) One certificate file per leaf (t1\\leaf_<name>.json); p07_leaves_check.py
      re-verifies (a)-(c) from it with its own code (standard library + sympy).

Inputs (read only): ..\\P06b\\recert13\\L13_v2.txt, accepted only through
p06b_util.prev_list(14) (engine-free re-check PASS, FULL level-13 run, pass 3 PASS), and
..\\P06b\\controls13.txt (content hash fb0a3f12...bb17 as in the prompt; full value
from its sidecar).  If L13 differs from controls13, the actual list is solved and the
difference is reported (not fatal).

Commands (Anaconda Prompt, env c7, in the P07 folder):
    python p07_t1_solve.py                 everything (about 5-10 minutes)
    python p07_t1_solve.py --no-sympy      without the sympy second engine (about 2 minutes)
    python p07_t1_solve.py --leaves FILE   (sandbox testing only) solve the patterns in FILE
Last line: RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, itertools, random
from fractions import Fraction
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import p07_util as U

SEED = 20261201
CODE = ("p07_t1_solve.py", "p07_util.py")


# ============================================================================ patterns
def eidx(i, j):
    """Position of the edge {i, j} in a pattern string (colex order: all edges of the first
    k-1 points come before the edges of point k)."""
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def npoints(p):
    n = 2
    while comb(n, 2) < len(p):
        n += 1
    if comb(n, 2) != len(p):
        raise U.Fatal("pattern length %d is not a binomial C(n,2)" % len(p))
    return n


def ncolours(p):
    k = max(int(c) for c in p) + 1
    if sorted(set(p)) != [str(c) for c in range(k)]:
        raise U.Fatal("pattern %s does not use the colours 0..k-1" % p)
    return k


# ============================================================================ flint systems
def flint_ctx(names, order):
    import flint
    return flint.fmpz_mpoly_ctx.get(tuple(names), order)


def build_minors(p, ctx, var_of_colour):
    """All 3 x 3 minors det C[R,S], R <= S (triples of 0..n-2, in lexicographic order of
    triples), exactly as polynomials of ctx; zero minors dropped.  var_of_colour[c] is the
    ctx polynomial of colour c (colour 0 -> 1)."""
    n = npoints(p)
    b = n - 1
    d = lambda i, j: var_of_colour[int(p[eidx(i, j)])]
    C = [[(2 * d(i, b) if i == j else d(i, b) + d(j, b) - d(i, j)) for j in range(b)] for i in range(b)]
    trip = list(itertools.combinations(range(b), 3))
    out = []
    for a in range(len(trip)):
        for c in range(a, len(trip)):
            R, S = trip[a], trip[c]
            M = [[C[r][s] for s in S] for r in R]
            det = (M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1])
                   - M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0])
                   + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]))
            if det != 0:
                out.append((R, S, det))
    return out, C


def rab_product(ctx, xs):
    """Q = prod x_i (x_i - 1) * prod_{i<j} (x_i - x_j)  (the Rabinowitsch product)."""
    Q = ctx.from_dict({(0,) * ctx.nvars(): 1})
    for x in xs:
        Q *= x * (x - 1)
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            Q *= (xs[i] - xs[j])
    return Q


def dedup(polys):
    seen, out = set(), []
    for q in polys:
        c, pr = q.primitive()
        if pr.leading_coefficient() < 0:
            pr = -pr
        key = str(pr)
        if key not in seen:
            seen.add(key)
            out.append(pr)
    return out


def gb(polys, ctx):
    import flint
    return list(flint.fmpz_mpoly_vec(polys, ctx).buchberger_naive().autoreduction())


def poly_json(q):
    """{'e1,e2,..': 'int'} with exponent tuples as comma strings (sorted for determinism)."""
    return {",".join(map(str, e)): str(int(c)) for e, c in sorted(q.to_dict().items())}


# ============================================================================ univariate helpers (Fractions)
def up_trim(a):
    a = list(a)
    while a and a[-1] == 0:
        a.pop()
    return a


def up_mul(a, b):
    if not a or not b:
        return []
    r = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                r[i + j] += x * y
    return up_trim(r)


def up_add(a, b):
    n = max(len(a), len(b))
    return up_trim([(a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0) for i in range(n)])


def up_sub(a, b):
    return up_add(a, [-x for x in b])


def up_divmod(a, m):
    a = [Fraction(x) for x in up_trim(a)]
    m = up_trim(m)
    q = [Fraction(0)] * max(0, len(a) - len(m) + 1)
    while len(a) >= len(m) and a:
        c = a[-1] / m[-1]
        s = len(a) - len(m)
        q[s] = c
        for i, y in enumerate(m):
            a[s + i] -= c * y
        a = up_trim(a)
    return up_trim(q), a


def up_mod(a, m):
    return up_divmod(a, m)[1]


def up_inv(a, m):
    """Inverse of a modulo m (m irreducible or gcd 1), extended Euclid over Q."""
    r0, r1 = up_trim(m), up_mod(a, m)
    s0, s1 = [], [Fraction(1)]
    while r1:
        q, r = up_divmod(r0, r1)
        r0, r1 = r1, r
        s0, s1 = s1, up_sub(s0, up_mul(q, s1))
    if len(r0) != 1:
        raise ValueError("not invertible")
    return up_mod([x / r0[0] for x in s0], m)


def up_eval(a, x):
    r = Fraction(0)
    for c in reversed(a):
        r = r * x + c
    return r


def up_str(a, v="t"):
    if not a:
        return "0"
    s = []
    for i in range(len(a) - 1, -1, -1):
        c = a[i]
        if c:
            s.append("%s%s" % (("+" if c > 0 and s else "") + str(c), ("*%s^%d" % (v, i) if i > 1 else ("*%s" % v if i == 1 else ""))))
    return " ".join(s)


def fpoly_to_up(fp):
    """flint fmpz_poly / fmpq_poly -> list of Fractions."""
    return up_trim([Fraction(str(c)) for c in fp.coeffs()])


# ============================================================================ exact signs at real roots
def sturm_count(f, a, b):
    """Number of distinct real roots of f in (a, b] (exact Sturm sequence)."""
    seq = [f, up_trim([i * f[i] for i in range(1, len(f))])]
    while seq[-1] and len(seq[-1]) > 1:
        r = up_mod(seq[-2], seq[-1])
        if not r:
            break
        seq.append([-x for x in r])

    def var(x):
        s = [up_eval(q, x) for q in seq if q]
        s = [v for v in s if v != 0]
        return sum(1 for i in range(len(s) - 1) if (s[i] > 0) != (s[i + 1] > 0))
    return var(a) - var(b)


def isolate(f):
    """Disjoint rational isolating intervals (a, b] for the real roots of the squarefree f."""
    B = 1 + max(abs(c / f[-1]) for c in f[:-1])        # Cauchy bound
    B = Fraction(int(B) + 1)
    out = []
    stack = [(-B, B)]
    while stack:
        a, b = stack.pop()
        k = sturm_count(f, a, b)
        if k == 0:
            continue
        if k == 1:
            out.append((a, b))
            continue
        m = (a + b) / 2
        stack.append((a, m))
        stack.append((m, b))
    return sorted(out)


def refine(f, a, b):
    """Halve an isolating interval (a, b] of f (exact)."""
    m = (a + b) / 2
    if up_eval(f, m) == 0:
        return (m - (b - a) / 1024, m) if sturm_count(f, m - (b - a) / 1024, m) == 1 else (m, m)
    return (a, m) if sturm_count(f, a, m) == 1 else (m, b)


def ival_eval(g, a, b):
    """Rational interval [lo, hi] containing g(x) for all x in [a, b] (Horner, exact)."""
    lo = hi = Fraction(0)
    for c in reversed(g):
        cands = [lo * a, lo * b, hi * a, hi * b]
        lo, hi = min(cands) + c, max(cands) + c
    return lo, hi


def sign_at_root(g, f, a, b, maxit=400):
    """Exact sign of g(theta) where theta is the unique root of f in (a, b].  g mod f must be
    nonzero and f irreducible (then g(theta) != 0); the interval is refined until the
    interval value of g excludes 0."""
    g = up_mod(g, f)
    if not g:
        return 0, (a, b)
    for _ in range(maxit):
        lo, hi = ival_eval(g, a, b)
        if lo > 0:
            return 1, (a, b)
        if hi < 0:
            return -1, (a, b)
        a, b = refine(f, a, b)
    raise RuntimeError("sign not decided")


# ============================================================================ the number field L of the model
class Field(object):
    """L = Q[y]/(psi), psi monic irreducible (deg 1 allowed: L = Q)."""

    def __init__(self, psi):
        self.psi = [Fraction(c) for c in psi]

    def red(self, a):
        return tuple(up_mod(a, self.psi))

    def mul(self, a, b):
        return self.red(up_mul(list(a), list(b)))

    def add(self, a, b):
        return self.red(up_add(list(a), list(b)))

    def sub(self, a, b):
        return self.red(up_sub(list(a), list(b)))

    def inv(self, a):
        return tuple(up_inv(list(a), self.psi))

    def const(self, c):
        return self.red([Fraction(c)])

    def evalpoly(self, coeffs, a):
        """coeffs (Fractions, low->high) evaluated at a in L."""
        r = ()
        for c in reversed(coeffs):
            r = self.add(self.mul(r, a), self.const(c))
        return r


def cheb_c(m, F):
    """c_j = zeta^j + zeta^-j (j = 0..m-1) as elements of L = Q(c), c = c_1 = y."""
    c = [None] * m
    c[0] = F.const(2)
    c[1] = F.red([Fraction(0), Fraction(1)])
    for j in range(1, m - 1):
        c[j + 1] = F.sub(F.mul(c[1], c[j]), c[j - 1])
    return c


def model_distances(model):
    """Returns (Field, list of points, dist(a, b) in L)."""
    import sympy
    if model["type"] == "cyclotomic":
        m = model["m"]
        y = sympy.Symbol("y")
        psi = sympy.Poly(sympy.minimal_polynomial(2 * sympy.cos(2 * sympy.pi / m), y), y)
        psi = [Fraction(str(c)) for c in reversed(psi.all_coeffs())]
        F = Field(psi)
        c = cheb_c(m, F)
        pts = list(range(m)) + (["O"] if model.get("centre") else [])

        def dist(a, b):
            if a == "O" or b == "O":
                return F.const(1)
            return F.sub(F.const(2), c[(a - b) % m])
        return F, pts, dist, psi
    if model["type"] == "eisenstein":
        F = Field([Fraction(0), Fraction(1)])
        pts = [tuple(q) for q in model["points"]]

        def dist(a, b):
            da, db = a[0] - b[0], a[1] - b[1]
            return F.const(da * da + da * db + db * db)
        return F, pts, dist, [Fraction(0), Fraction(1)]
    raise ValueError(model["type"])


MODELS = {
    "R13": {"type": "cyclotomic", "m": 13, "centre": False,
            "name": "regular convex 13-gon (vertices zeta^k, zeta = exp(2 pi i/13))"},
    "R12+centre": {"type": "cyclotomic", "m": 12, "centre": True,
                   "name": "regular convex 12-gon (vertices zeta^k, zeta = exp(2 pi i/12)) with its centre 0"},
    "H13": {"type": "eisenstein",
            "points": [[0, 0], [1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1],
                       [1, 1], [-1, 2], [-2, 1], [-1, -1], [1, -2], [2, -1]],
            "name": "regular hexagram with its centre: triangular-lattice points a + b*omega (omega = exp(i pi/3)); "
                    "centre, the 6 inner hexagon vertices (norm 1) and the 6 tips (norm 3); "
                    "the two big triangles {(1,1),(-2,1),(1,-2)} and {(-1,2),(-1,-1),(2,-1)} have side 3"},
}


def find_labelling(p, model):
    """A bijection pi: pattern points -> model points such that two edges have the same colour
    iff they have the same model distance.  Backtracking; returns (pi, colour->distance) or None."""
    F, pts, dist, psi = model_distances(model)
    n = npoints(p)
    if len(pts) != n:
        return None
    D = {}
    for a in range(len(pts)):
        for b in range(len(pts)):
            if a != b:
                D[(a, b)] = dist(pts[a], pts[b])
    assign = [None] * n
    used = [False] * n
    c2v, v2c = {}, {}

    def ok(i, a):
        added = []
        for j in range(i):
            c = p[eidx(i, j)]
            v = D[(a, assign[j])]
            if c in c2v:
                if c2v[c] != v:
                    break
            elif v in v2c:
                break
            else:
                c2v[c] = v
                v2c[v] = c
                added.append(c)
        else:
            return True, added
        for c in added:
            del v2c[c2v[c]]
            del c2v[c]
        return False, []

    def rec(i):
        if i == n:
            return True
        for a in range(len(pts)):
            if used[a]:
                continue
            good, added = ok(i, a)
            if not good:
                continue
            assign[i] = a
            used[a] = True
            if rec(i + 1):
                return True
            used[a] = False
            assign[i] = None
            for c in added:
                del v2c[c2v[c]]
                del c2v[c]
        return False
    if not rec(0):
        return None
    return list(assign), {c: c2v[c] for c in c2v}, F, psi


# ============================================================================ membership certificates (Macaulay)
def membership_certificates(G0, minors_RS, ctx, log):
    """For every g in G0 find rational polynomials c_k (k over a seeded subset of minors) with
    sum_k c_k * minor_k = g, by linear algebra on a Macaulay matrix (mod p to choose columns,
    then exactly over Q with fmpq_mat).  Returns a list (per g) of [(R, S, {exp: Fraction})]."""
    import flint
    nv = ctx.nvars()
    sub = list(minors_RS)
    gdeg = max(g.total_degree() for g in G0)

    def monos(maxdeg):
        out = []
        for d in range(maxdeg + 1):
            for c in itertools.combinations_with_replacement(range(nv), d):
                e = [0] * nv
                for v in c:
                    e[v] += 1
                out.append(tuple(e))
        return out
    P = (1 << 61) - 1
    for D in range(max(4, gdeg + 1), 12):
        rows = monos(D)
        ridx = {e: i for i, e in enumerate(rows)}
        cols, spec = [], []
        for k, (R, S, mk) in enumerate(sub):
            for mu in monos(D - mk.total_degree()):
                q = ctx.from_dict({mu: 1}) * mk
                cols.append(q.to_dict())
                spec.append((k, mu))
        ncol = len(cols)
        M = flint.nmod_mat(len(rows), ncol + len(G0), P)
        for j, dct in enumerate(cols):
            for e, c in dct.items():
                M[ridx[e], j] = int(c) % P
        for gi, g in enumerate(G0):
            for e, c in g.to_dict().items():
                M[ridx[e], ncol + gi] = int(c) % P
        R_, rank = M.rref()
        piv, r = [], 0
        for j in range(ncol + len(G0)):
            if r < rank and int(R_[r, j]) != 0:
                piv.append(j)
                r += 1
        if any(j >= ncol for j in piv):
            log("    Macaulay degree %d (%d rows, %d columns): not every basis element is in the span mod p" % (D, len(rows), ncol))
            continue
        log("    Macaulay degree %d (%d rows, %d columns, rank %d mod p): all %d basis elements in the span mod p"
            % (D, len(rows), ncol, rank, len(G0)))
        # exact solve on the pivot columns
        A = flint.fmpq_mat(len(rows), len(piv) + len(G0))
        for jj, j in enumerate(piv):
            for e, c in cols[j].items():
                A[ridx[e], jj] = int(c)
        for gi, g in enumerate(G0):
            for e, c in g.to_dict().items():
                A[ridx[e], len(piv) + gi] = int(c)
        Rq, rk = A.rref()
        if rk != len(piv):
            log("    exact rank %d differs from %d: try the next degree" % (rk, len(piv)))
            continue
        certs = []
        good = True
        for gi in range(len(G0)):
            sol = {}
            for rr in range(rk):
                v = Fraction(str(Rq[rr, len(piv) + gi]))
                if v:
                    k, mu = spec[piv[rr]]
                    sol.setdefault(k, {})[mu] = v
            # exact verification with flint (fmpq_mpoly)
            qctx = flint.fmpq_mpoly_ctx.get(ctx.names(), "degrevlex")
            tot = qctx.from_dict({})
            for k, cf in sol.items():
                cpoly = qctx.from_dict({e: flint.fmpq(v.numerator, v.denominator) for e, v in cf.items()})
                tot += cpoly * qctx.from_dict({e: int(c) for e, c in sub[k][2].to_dict().items()})
            gq = qctx.from_dict({e: int(c) for e, c in G0[gi].to_dict().items()})
            if tot != gq:
                good = False
                break
            certs.append([(list(sub[k][0]), list(sub[k][1]), cf) for k, cf in sorted(sol.items())])
        if good:
            return certs, D
        log("    exact verification failed at degree %d (unexpected): next degree" % D)
    raise RuntimeError("no membership certificate up to degree 11")


# ============================================================================ main per leaf
def solve_leaf(p, use_sympy, log, chk):
    import flint, sympy
    n = npoints(p)
    k = ncolours(p)
    xs_names = ["x%d" % c for c in range(1, k)]
    res = {"pattern": p, "n": n, "colours": k, "variables": xs_names, "normalisation": "colour 0 = 1",
           "base_point": n - 1}
    t0 = time.time()

    # ---------------- (a1) the full system, lex u > x1 > ... > x5
    ctxL = flint_ctx(["u"] + xs_names, "lex")
    g = ctxL.gens()
    one = ctxL.from_dict({(0,) * ctxL.nvars(): 1})
    voc = [one] + list(g[1:])
    minors, _ = build_minors(p, ctxL, voc)
    Qp = rab_product(ctxL, list(g[1:]))
    rab = 1 + g[0] * Qp
    log("  %d nonzero 3x3 minors (of %d pairs of triples); Rabinowitsch polynomial 1 + u*Q, Q of degree %d"
        % (len(minors), comb(comb(n - 1, 3), 2) + comb(n - 1, 3), Qp.total_degree()))
    res["n_minors_nonzero"] = len(minors)
    sysL = dedup([m for _, _, m in minors])
    res["n_minors_distinct"] = len(sysL)
    t = time.time()
    T_rab = gb(sysL + [rab], ctxL)
    log("  (a1) flint lex GB of the FULL system (u > %s): %d elements, %.1f s" % (" > ".join(xs_names), len(T_rab), time.time() - t))
    for q in T_rab:
        log("        %s" % str(q)[:160])
    res["lex_full_u_x1_x5"] = [str(q) for q in T_rab]

    # ---------------- (a2) second elimination order u > x5 > ... > x1
    names2 = ["u"] + list(reversed(xs_names))
    ctx2 = flint_ctx(names2, "lex")
    g2 = ctx2.gens()
    one2 = ctx2.from_dict({(0,) * ctx2.nvars(): 1})
    voc2 = [one2] + [g2[names2.index(nm)] for nm in xs_names]
    minors2, _ = build_minors(p, ctx2, voc2)
    rab2 = 1 + g2[0] * rab_product(ctx2, [g2[names2.index(nm)] for nm in xs_names])
    t = time.time()
    T_rab2 = gb(dedup([m for _, _, m in minors2]) + [rab2], ctx2)
    log("  (a2) flint lex GB of the FULL system, second order (u > %s): %d elements, %.1f s"
        % (" > ".join(reversed(xs_names)), len(T_rab2), time.time() - t))
    for q in T_rab2:
        log("        %s" % str(q)[:160])
    res["lex_full_u_x5_x1"] = [str(q) for q in T_rab2]

    # ---------------- (a3) the minors alone (ideal I0), degrevlex and lex, x1 > ... > x5
    ctxD = flint_ctx(xs_names, "degrevlex")
    gD = ctxD.gens()
    oneD = ctxD.from_dict({(0,) * ctxD.nvars(): 1})
    minorsD, _ = build_minors(p, ctxD, [oneD] + list(gD))
    t = time.time()
    G0 = gb(dedup([m for _, _, m in minorsD]), ctxD)
    log("  (a3) flint degrevlex GB of the minors alone (I0): %d elements, %.1f s" % (len(G0), time.time() - t))
    for q in G0:
        log("        %s" % str(q)[:160])
    ctxX = flint_ctx(xs_names, "lex")
    gX = ctxX.gens()
    oneX = ctxX.from_dict({(0,) * ctxX.nvars(): 1})
    minorsX, _ = build_minors(p, ctxX, [oneX] + list(gX))
    t = time.time()
    T0 = gb(dedup([m for _, _, m in minorsX]), ctxX)
    log("  (a3) flint lex GB of the minors alone (I0): %d elements, %.1f s" % (len(T0), time.time() - t))
    for q in T0:
        log("        %s" % str(q)[:160])

    # shape position of T0: f(x_last) and c_i x_i - h_i(x_last)
    last = len(xs_names) - 1
    f0, lin = None, {}
    for q in T0:
        dct = q.to_dict()
        vars_used = set(i for e in dct for i in range(len(e)) if e[i])
        if vars_used <= {last}:
            f0 = q
        else:
            others = vars_used - {last}
            if len(others) == 1:
                i = others.pop()
                if all(e[i] <= 1 for e in dct) and all(sum(e[j] for j in range(len(e)) if j not in (i, last)) == 0 for e in dct):
                    lead = [c for e, c in dct.items() if e[i] == 1]
                    if len(lead) == 1 and all(e[last] == 0 for e, c in dct.items() if e[i] == 1):
                        lin[i] = q
    shape = f0 is not None and len(lin) == len(xs_names) - 1
    chk.check(shape, "lex basis of I0 is in shape position: f(%s) = 0 and %s = h_i(%s)" % (xs_names[last], ", ".join(xs_names[:last]), xs_names[last]))
    if not shape:
        raise U.Fatal("not in shape position; this script handles only that case")
    f0d = {e[last]: int(c) for e, c in f0.to_dict().items()}
    f0u = up_trim([Fraction(f0d.get(i, 0)) for i in range(max(f0d) + 1)])
    h = {}
    for i, q in lin.items():
        dct = q.to_dict()
        ci = [int(c) for e, c in dct.items() if e[i] == 1][0]
        rest = {}
        for e, c in dct.items():
            if e[i] == 0:
                rest[e[last]] = rest.get(e[last], 0) + int(c)
        h[i] = up_trim([Fraction(-rest.get(d, 0), ci) for d in range(max(rest) + 1 if rest else 1)])
    h[last] = [Fraction(0), Fraction(1)]

    # ---------------- a seeded subset J of distinct minors that already generates I0 (checked with flint)
    seen, distinct = set(), []
    for R, S, m in minorsD:
        c, pr = m.primitive()
        if pr.leading_coefficient() < 0:
            pr = -pr
        if str(pr) not in seen:
            seen.add(str(pr))
            distinct.append((R, S, m))
    rng = random.Random(SEED)
    rng.shuffle(distinct)
    J = None
    for msz in (60, 100, 150, 200, 300, 500, 800, 1200, len(distinct)):
        Jt = distinct[:msz]
        if sorted(str(q) for q in gb(dedup([m for _, _, m in Jt]), ctxD)) == sorted(str(q) for q in G0):
            J = Jt
            break
    log("  a seeded subset J of %d distinct minors (of %d distinct) already generates I0 (flint: same reduced basis)" % (len(J), len(distinct)))
    res["subset_J"] = [[list(R), list(S)] for R, S, _ in J]

    # ---------------- (a4) sympy: second engine on the subset J
    if use_sympy:
        syms = sympy.symbols(" ".join(xs_names))
        loc = {str(s): s for s in syms}
        polys = [sympy.sympify(str(m).replace("^", "**"), locals=loc) for _, _, m in J]
        t = time.time()
        Gs = sympy.groebner(polys, *syms, order="grevlex")
        ts = time.time() - t
        mine = sorted(str(sympy.Poly(sympy.sympify(str(q).replace("^", "**"), locals=loc), *syms).monic().as_expr()) for q in G0)
        theirs = sorted(str(sympy.Poly(e, *syms).monic().as_expr()) for e in Gs.exprs)
        chk.check(mine == theirs, "(a4) sympy (different engine) on the %d minors of J gives the same reduced degrevlex basis as flint (%.0f s)"
                  % (len(J), ts))
        Ls = Gs.fglm("lex")
        mineL = sorted(str(sympy.Poly(sympy.sympify(str(q).replace("^", "**"), locals=loc), *syms).monic().as_expr()) for q in T0)
        theirsL = sorted(str(sympy.Poly(e, *syms).monic().as_expr()) for e in Ls.exprs)
        chk.check(mineL == theirsL, "(a4) sympy FGLM to lex gives the same lex basis as flint")
        res["sympy_engine_checked"] = True          # (timings only in the log: the file must be reproducible)

    # ---------------- (a5) membership certificates for G0
    t = time.time()
    certs, Dm = membership_certificates(G0, J, ctxD, log)
    log("  (a5) membership certificates for all %d elements of G0 (Macaulay degree %d, the %d minors of J), %.1f s"
        % (len(G0), Dm, len(J), time.time() - t))
    res["G0_degrevlex"] = [poly_json(q) for q in G0]
    res["G0_text"] = [str(q) for q in G0]
    res["membership"] = [[{"R": R, "S": S, "c": {",".join(map(str, e)): str(v) for e, v in sorted(cf.items())}}
                          for R, S, cf in cert] for cert in certs]
    res["T0_lex"] = [poly_json(q) for q in T0]
    res["T0_text"] = [str(q) for q in T0]

    # standard monomials of G0 = number of solutions (with multiplicity)
    lms = []
    for q in G0:
        e = max(q.to_dict(), key=lambda e: (sum(e), tuple(-x for x in reversed(e))))
        lms.append(e)
    # count monomials not divisible by any lm (bounded by the pure powers)
    pure = {}
    for e in lms:
        nz = [i for i in range(len(e)) if e[i]]
        if len(nz) == 1:
            pure[nz[0]] = min(pure.get(nz[0], 99), e[nz[0]])
    zero_dim = len(pure) == len(xs_names)
    chk.check(zero_dim, "I0 is zero-dimensional (every variable has a pure power among the leading monomials of G0)")
    nstd = 0
    for e in itertools.product(*[range(pure[i]) for i in range(len(xs_names))]):
        if not any(all(e[i] >= l[i] for i in range(len(e))) for l in lms):
            nstd += 1
    log("  dim_Q Q[x]/I0 = %d (standard monomials of G0)" % nstd)
    res["dim_quotient_I0"] = nstd

    # ---------------- (b) factor the eliminant, generic solutions, Rabinowitsch
    ff = flint.fmpz_poly([int(c) for c in [f0d.get(i, 0) for i in range(max(f0d) + 1)]])
    cont, facs = ff.factor()
    fsy = sympy.Poly(list(reversed([f0d.get(i, 0) for i in range(max(f0d) + 1)])), sympy.Symbol("t"))
    _, facs_sy = sympy.factor_list(fsy)
    chk.check(sorted(str(fp) for fp, m in facs) == sorted(str(flint.fmpz_poly([int(c) for c in reversed(q.all_coeffs())])) for q, m in facs_sy)
              and sorted(m for _, m in facs) == sorted(m for _, m in facs_sy),
              "eliminant factorisation: flint and sympy agree (%d irreducible factor(s))" % len(facs))
    sqfree = all(m == 1 for _, m in facs)
    chk.check(sqfree and sum(fp.degree() for fp, _ in facs) == nstd,
              "eliminant squarefree and sum of factor degrees = dim Q[x]/I0 = %d: I0 is radical with %d distinct complex zeros" % (nstd, nstd))
    comps = []
    for fp, m in sorted(facs, key=lambda z: (z[0].degree(), str(z[0]))):
        f = fpoly_to_up(fp)
        f = [c / f[-1] for c in f]
        hx = {i: up_mod(h[i], f) for i in h}
        # values of the colours: colour 0 -> 1, colour c -> x_c
        val = [[Fraction(1)]] + [hx[i] for i in range(len(xs_names))]
        # Rabinowitsch product modulo f
        Q = [Fraction(1)]
        for i in range(len(xs_names)):
            Q = up_mod(up_mul(Q, up_mul(val[i + 1], up_sub(val[i + 1], [Fraction(1)]))), f)
        for i in range(len(xs_names)):
            for j in range(i + 1, len(xs_names)):
                Q = up_mod(up_mul(Q, up_sub(val[i + 1], val[j + 1])), f)
        comp = {"f": [str(c) for c in f], "f_text": up_str(f, xs_names[last]), "degree": len(f) - 1,
                "h": {xs_names[i]: [str(c) for c in hx[i]] for i in range(len(xs_names))},
                "Q_is_zero": not Q}
        if Q:
            uu = up_mod([-c for c in up_inv(Q, f)], f)
            comp["u"] = [str(c) for c in uu]
        comps.append(comp)
        log("  component f = %s : %s" % (comp["f_text"], "Rabinowitsch product is 0 here -> NOT a solution of the full system (degenerate)" if not Q
                                          else "Rabinowitsch product nonzero -> %d solution(s) of the full system" % (len(f) - 1)))
    res["components"] = comps
    nsol = sum(c["degree"] for c in comps if not c["Q_is_zero"])
    res["n_complex_solutions_full_system"] = nsol
    # consistency with the flint lex basis of the full system: its x-part must have exactly these zeros
    ok = True
    for comp in comps:
        if comp["Q_is_zero"]:
            continue
        f = [Fraction(c) for c in comp["f"]]
        for q in T_rab:
            # substitute u = comp u, x_i = h_i, reduce mod f
            acc = []
            for e, c in q.to_dict().items():
                term = [Fraction(int(c))]
                for v, pw in enumerate(e):
                    base = [Fraction(x) for x in (comp["u"] if v == 0 else comp["h"][xs_names[v - 1]])]
                    for _ in range(pw):
                        term = up_mod(up_mul(term, base), f)
                acc = up_add(acc, term)
            if up_mod(acc, f):
                ok = False
    chk.check(ok, "every element of the flint lex basis of the FULL system vanishes at the generic solution of every component (exact, mod f)")
    # count solutions from T_rab directly: shape in x5 with u linear
    fR = [q for q in T_rab if all(sum(e[:-1]) == 0 for e in q.to_dict())]
    fRdeg = max(e[-1] for e in fR[0].to_dict()) if fR else -1
    chk.check(fRdeg == nsol, "the full system's lex basis has an eliminant of degree %d = number of non-degenerate solutions" % fRdeg)
    log("  ==> the full system (with the Rabinowitsch polynomial) has exactly %d complex solution(s) [%.1f s so far]" % (nsol, time.time() - t0))

    # ---------------- (b) admissibility at the real roots
    adm = []
    b = n - 1
    for ci, comp in enumerate(comps):
        if comp["Q_is_zero"]:
            continue
        f = [Fraction(c) for c in comp["f"]]
        val = [[Fraction(1)]] + [[Fraction(x) for x in comp["h"][nm]] for nm in xs_names]
        ivs = isolate(f) if len(f) > 2 else [(-f[0] / f[1] - 1, -f[0] / f[1])]
        nreal = len(ivs)
        comp["n_real_roots"] = nreal
        log("  component %s: %d of %d roots real (exact Sturm count)" % (comp["f_text"], nreal, comp["degree"]))
        for (a, bb) in ivs:
            rec = {"component": ci, "interval": [str(a), str(bb)]}
            signs = []
            for c in range(k):
                s, _ = sign_at_root(val[c], f, a, bb)
                signs.append(s)
            rec["squared_distance_signs"] = signs
            # C entries as univariate polys
            def dv(i, j):
                return val[int(p[eidx(i, j)])]
            def Cij(i, j):
                if i == j:
                    return up_add(dv(i, b), dv(i, b))
                return up_sub(up_add(dv(i, b), dv(j, b)), dv(i, j))
            pair = None
            for i in range(b):
                for j in range(i + 1, b):
                    s1, _ = sign_at_root(Cij(i, i), f, a, bb)
                    det2 = up_sub(up_mul(Cij(i, i), Cij(j, j)), up_mul(Cij(i, j), Cij(i, j)))
                    if not up_mod(det2, f):
                        continue
                    s2, _ = sign_at_root(det2, f, a, bb)
                    if s1 > 0 and s2 > 0:
                        pair = (i, j)
                        break
                if pair:
                    break
            rec["pd_block"] = list(pair) if pair else None
            rec["admissible"] = all(s > 0 for s in signs) and pair is not None
            adm.append(rec)
            log("    root in (%s, %s]  ~ %.12g : squared distances %s; 2x2 block %s positive definite -> %s"
                % (a, bb, float((a + bb) / 2), "all > 0" if all(s > 0 for s in signs) else str(signs),
                   pair, "ADMISSIBLE (real planar)" if rec["admissible"] else "not admissible"))
    res["real_roots"] = adm
    res["n_admissible"] = sum(1 for r in adm if r["admissible"])
    # rank <= 2: every minor vanishes at the generic solution (exact)
    for comp in comps:
        if comp["Q_is_zero"]:
            continue
        f = [Fraction(c) for c in comp["f"]]
        val = [[Fraction(1)]] + [[Fraction(x) for x in comp["h"][nm]] for nm in xs_names]
        bad = 0
        for R, S, m in minorsD:
            acc = []
            for e, c in m.to_dict().items():
                term = [Fraction(int(c))]
                for v, pw in enumerate(e):
                    for _ in range(pw):
                        term = up_mod(up_mul(term, val[v + 1]), f)
                acc = up_add(acc, term)
            if up_mod(acc, f):
                bad += 1
        chk.check(bad == 0, "all %d nonzero minors vanish at the generic solution of %s (exact): rank C <= 2" % (len(minorsD), comp["f_text"]))

    # ---------------- (c) the model, its labelling, x^M in L
    found = None
    for name, model in MODELS.items():
        r = find_labelling(p, model)
        if r is not None:
            found = (name, model, r)
            break
    if found is None:
        chk.check(False, "the pattern matches one of the three known 13-point sets")
        res["model"] = None
        return res
    name, model, (pi, c2v, F, psi) = found
    log("  (c) the pattern is realised by the %s; labelling (pattern point -> model point): %s" % (name, pi))
    xM = []
    inv0 = F.inv(c2v["0"])
    for c in range(1, k):
        xM.append(F.mul(c2v[str(c)], inv0))
    # check the triangular system at x^M (exact in L)
    good = True
    for comp in comps:
        pass
    f0q = [Fraction(c) for c in f0u]
    r0 = F.evalpoly(f0q, xM[last])
    lin_ok = all(F.sub(xM[i], F.evalpoly(h[i], xM[last])) == () for i in range(len(xs_names)))
    # which component contains x^M ?
    comp_of = None
    for ci, comp in enumerate(comps):
        if F.evalpoly([Fraction(c) for c in comp["f"]], xM[last]) == ():
            comp_of = ci
    chk.check(r0 == () and lin_ok and comp_of is not None and not comps[comp_of]["Q_is_zero"],
              "x^M (the model's squared distances, colour 0 = 1) satisfies the triangular system exactly in L = Q[y]/(psi); "
              "it lies on component %s" % (comps[comp_of]["f_text"] if comp_of is not None else "?"))
    res["model"] = {"name": name, "description": model["name"], "spec": {kk: vv for kk, vv in model.items() if kk != "name"},
                    "psi": [str(c) for c in psi], "labelling": pi,
                    "xM": {xs_names[i]: [str(c) for c in xM[i]] for i in range(len(xs_names))},
                    "component": comp_of}
    # every admissible solution lies on that component, and it has as many roots as L has embeddings onto it
    adm_comps = sorted(set(r["component"] for r in adm if r["admissible"]))
    chk.check(adm_comps == [comp_of], "all admissible solutions lie on the component of x^M")
    nonadm = [r for r in adm if not r["admissible"]]
    chk.check(not nonadm and all(comps[ci].get("n_real_roots") == comps[ci]["degree"] for ci in adm_comps),
              "every solution of the full system is real and admissible")
    return res


# ============================================================================ SzO comparison
SZO = {
    "R12+centre": "u = 1, v = 3, w = 4, x = 2 +- sqrt(3), y = 2, z = 4 - x  (two solutions, permutation equivalent)",
    "H13": "u = 1, (v, w, x, y, z) = (3, 4, 7, 9, 12)  (one solution)",
    "R13": "u = 1; after discarding complex solutions with v^2 - v + 1 = 0: v^6 - 11v^5 + 45v^4 - 84v^3 + 70v^2 - 21v + 1 = 0 "
           "(minimal polynomial of sin^2(pi/13)/sin^2(6pi/13)); w = v^2 - 2v + 1, x = v^3 - 4v^2 + 4v, "
           "y = v^4 - 6v^3 + 11v^2 - 6v + 1, z = v^5 - 8v^4 + 22v^3 - 24v^2 + 9v",
}


def szo_param(name):
    """SzO p. 16 solutions as (field polynomial S over Q in v, tuple (u,v,w,x,y,z) of polys in v)."""
    F1 = lambda *c: [Fraction(x) for x in c]
    if name == "R12+centre":
        S = F1(1, -4, 1)                                     # x^2 - 4x + 1, parameter = their x
        return S, [F1(1), F1(3), F1(4), F1(0, 1), F1(2), F1(4, -1)]
    if name == "H13":
        return F1(0, 1), [F1(1), F1(3), F1(4), F1(7), F1(9), F1(12)]
    if name == "R13":
        S = F1(1, -21, 70, -84, 45, -11, 1)
        return S, [F1(1), F1(0, 1), F1(1, -2, 1), F1(0, 4, -4, 1), F1(1, -6, 11, -6, 1), F1(0, 9, -24, 22, -8, 1)]
    raise ValueError(name)


def compare_szo(res, log, chk):
    name = res["model"]["name"]
    xs = res["variables"]
    k = res["colours"]
    S, tup = szo_param(name)
    F = Field(S)
    tupL = [F.red(q) for q in tup]
    comp = res["components"][res["model"]["component"]]
    f = [Fraction(c) for c in comp["f"]]
    h = {i: [Fraction(c) for c in comp["h"][xs[i]]] for i in range(len(xs))}
    letters = "uvwxyz"
    hits = []
    for perm in itertools.permutations(range(6)):         # perm[c] = their letter index of our colour c
        inv0 = F.inv(tupL[perm[0]])
        ours = [F.mul(tupL[perm[c]], inv0) for c in range(1, k)]
        last = len(xs) - 1
        if F.evalpoly(f, ours[last]) != ():
            continue
        if all(F.sub(ours[i], F.evalpoly(h[i], ours[last])) == () for i in range(len(xs))):
            hits.append(perm)
    ok = bool(hits)
    if ok:
        perm = hits[0]
        mp = ", ".join("colour %d <-> %s" % (c, letters[perm[c]]) for c in range(k))
    else:
        mp = "none"
    chk.check(ok, "SzO p. 16 (%s): their parametrised solutions, renormalised, satisfy OUR triangular system "
                  "exactly (variable map: %s); with equal counts the two solution sets coincide" % (name, mp))
    out = {"szo_text": SZO[name], "variable_map": mp, "n_maps": len(hits)}
    if name == "R13":
        # their sextic is the minimal polynomial of sin^2(pi/13)/sin^2(6pi/13)?
        Fm, pts, dist, psi = model_distances(MODELS["R13"])
        c = cheb_c(13, Fm)
        r = Fm.mul(Fm.sub(Fm.const(2), c[1]), Fm.inv(Fm.sub(Fm.const(2), c[6])))
        Sv = [Fraction(1), Fraction(-21), Fraction(70), Fraction(-84), Fraction(45), Fraction(-11), Fraction(1)]
        import sympy
        v = sympy.Symbol("v")
        Sp = sympy.Poly(v**6 - 11*v**5 + 45*v**4 - 84*v**3 + 70*v**2 - 21*v + 1, v)
        irr = Sp.is_irreducible
        z = Fm.evalpoly(list(reversed([Fraction(int(x)) for x in Sp.all_coeffs()])), r)
        chk.check(irr and z == (), "SzO's sextic is irreducible and vanishes at sin^2(pi/13)/sin^2(6pi/13) "
                                   "= (2 - c1)/(2 - c6) exactly: it is that number's minimal polynomial")
        rev = list(reversed([Fraction(int(x)) for x in Sp.all_coeffs()]))
        ourf = [Fraction(c) for c in comp["f"]]
        chk.check(list(reversed(rev)) == ourf or [c for c in reversed(rev)] == ourf or rev[::-1] == ourf or rev == list(reversed(ourf)),
                  "our eliminant (in %s) is the reciprocal polynomial of SzO's sextic (coefficients reversed): the six values of %s "
                  "are exactly the reciprocals 1/v of their six values of v (as sets)" % (xs[-1], xs[-1]))
        # v^2 - v + 1 : not a factor of anything we have
        q = [Fraction(1), Fraction(-1), Fraction(1)]
        divides = any(not up_mod([Fraction(x) for x in cc["f"]], q) or not up_mod(q, [Fraction(x) for x in cc["f"]]) for cc in res["components"])
        chk.check(not divides, "no solution of OUR system satisfies v^2 - v + 1 = 0 (it has only the %d real solutions above, "
                               "with and without the Rabinowitsch polynomial)" % res["n_complex_solutions_full_system"])
        out["szo_sextic_reversed_equals_ours"] = True
    return out


# ============================================================================ extra analysis: other normalisations
def other_normalisations(p, log):
    """Minors alone (no Rabinowitsch), with colour j set to 1 instead of colour 0.  A solution
    where some OTHER colour is 0 is degenerate (two points coincide) and is invisible in our
    normalisation (colour 0 = 1) when that colour is 0.  Reported only (analysis)."""
    import flint
    k = ncolours(p)
    out = {}
    for j in range(k):
        names = ["y%d" % c for c in range(k) if c != j]
        ctx = flint_ctx(names, "degrevlex")
        g = ctx.gens()
        one = ctx.from_dict({(0,) * ctx.nvars(): 1})
        voc, it = [], iter(g)
        for c in range(k):
            voc.append(one if c == j else next(it))
        mins, _ = build_minors(p, ctx, voc)
        t = time.time()
        G = gb(dedup([m for _, _, m in mins]), ctx)
        lms = [max(q.to_dict(), key=lambda e: (sum(e), tuple(-x for x in reversed(e)))) for q in G]
        pure = set()
        for e in lms:
            nz = [i for i in range(len(e)) if e[i]]
            if len(nz) == 1:
                pure.add(nz[0])
        zd = len(pure) == len(names)
        info = {"normalised_colour": j, "zero_dimensional": zd}
        if zd:
            ctxl = flint_ctx(names, "lex")
            gl = ctxl.gens()
            onel = ctxl.from_dict({(0,) * ctxl.nvars(): 1})
            vl, it = [], iter(gl)
            for c in range(k):
                vl.append(onel if c == j else next(it))
            minsl, _ = build_minors(p, ctxl, vl)
            T = gb(dedup([m for _, _, m in minsl]), ctxl)
            info["lex"] = [str(q) for q in T]
            uni = [q for q in T if len(set(i for e in q.to_dict() for i in range(len(e)) if e[i])) == 1]
            fac = []
            for q in uni:
                dct = q.to_dict()
                v = [i for e in dct for i in range(len(e)) if e[i]][0]
                fp = flint.fmpz_poly([int(dct.get(tuple(d if i == v else 0 for i in range(len(names))), 0)) for d in range(max(e[v] for e in dct) + 1)])
                fac.append({"variable": names[v], "factors": [str(a) for a, m in fp.factor()[1]]})
            info["eliminant_factors"] = fac
        out[j] = info
        log("    colour %d := 1, minors only: %s; %s" % (j, "zero-dimensional" if zd else "NOT zero-dimensional",
                                                       info.get("eliminant_factors", "")))
    return out


# ============================================================================ main
def read_leaves(args, chk, log):
    if args.leaves:
        L = U.read_list(args.leaves)
        log("  SANDBOX TEST INPUT: %s (%d patterns), content SHA-256 %s" % (args.leaves, len(L), U.content_hash(args.leaves)))
        return L, {"path": args.leaves, "sha": U.content_hash(args.leaves), "source": "test input (--leaves)"}
    p06b = U.p("..", "P06b")
    if p06b not in sys.path:
        sys.path.insert(0, p06b)
    import p06b_util as B

    class _C(object):
        def check(self, c, w):
            return chk.check(c, w)
    prev = B.prev_list(14, _C())          # L13 with all of P06b's rules (raises on failure)
    L = U.read_list(prev["path"])
    log("  L13 = %s (%d patterns, content SHA-256 %s); %s" % (os.path.relpath(prev["path"], HERE), len(L), prev["sha"], prev["source"]))
    return L, prev


def main():
    ap = argparse.ArgumentParser(description="P07 T1: the 13-point leaves, solved exactly")
    ap.add_argument("--no-sympy", action="store_true")
    ap.add_argument("--leaves", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()
    out = args.out or U.p("t1")
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, "p07_t1_solve.log"))
    U.env_record("p07_t1_solve.py  (Erdos #132, P07 T1: the 13-point leaves)", CODE)
    U.set_low_priority()
    chk = U.Checks()
    log = lambda s: (print(s), sys.stdout.flush())
    T = time.time()
    try:
        L, prev = read_leaves(args, chk, log)
        cpath = U.p("..", "P06b", "controls13.txt")
        ch = U.content_hash(cpath)
        chk.check(U.short_ok("controls13", ch) and U.sidecar(cpath) == ch,
                  "controls13.txt content hash %s = fb0a3f12...bb17 (prompt) = its sidecar" % ch)
        C13 = U.read_list(cpath)
        same = sorted(L) == sorted(C13)
        if not same:
            log("  NOTE (finding): L13 differs from controls13: only in L13 %s; only in controls13 %s"
                % (sorted(set(L) - set(C13)), sorted(set(C13) - set(L))))
        chk.check(True, "L13 %s controls13 (R13, R12 + centre, hexagram + centre)" % ("EQUALS" if same else "DIFFERS FROM"))
        summary = {"leaves_source": prev.get("source"), "L13_content_sha256": prev.get("sha"), "L13_equals_controls13": same,
                   "leaves": []}
        awake = U.KeepAwake()
        awake.__enter__()
        for p in L:
            log("\n" + "-" * 100 + "\nLEAF %s" % p)
            res = solve_leaf(p, not args.no_sympy, log, chk)
            if res.get("model"):
                res["szo"] = compare_szo(res, log, chk)
                if res["model"]["name"] == "R13":
                    log("  analysis: the minors alone (no Rabinowitsch polynomial), each colour in turn normalised to 1 (looking for SzO's v^2 - v + 1 = 0)")
                    res["analysis_other_normalisations"] = other_normalisations(p, log)
                nm = res["model"]["name"].replace("+", "_plus_")
            else:
                nm = p
            res["format"] = "p07-leaf-1"
            res["made_by"] = "p07_t1_solve.py (Claude, Anthropic; AI-generated)"
            path = os.path.join(out, "leaf_%s.json" % nm)
            U.atomic_write_json(path, res)
            h = U.content_hash(path)
            log("  certificate written: %s (content SHA-256 %s)" % (os.path.relpath(path, HERE), h))
            summary["leaves"].append({"pattern": p, "name": res.get("model", {}) and res["model"]["name"], "file": os.path.basename(path),
                                      "content_sha256": h, "n_complex_solutions": res["n_complex_solutions_full_system"],
                                      "n_admissible": res["n_admissible"]})
        awake.__exit__(None, None, None)
        U.atomic_write_json(os.path.join(out, "t1_summary.json"), summary)
        log("\nSUMMARY")
        for s in summary["leaves"]:
            log("  %-12s %s  complex solutions %d, admissible %d, all similar to the %s" % (s["name"], s["pattern"], s["n_complex_solutions"], s["n_admissible"], s["name"]))
        log("Total runtime %s" % U.fmt_h(time.time() - T))
    except U.Fatal as e:
        print("FATAL: %s" % e)
        return U.finish(chk, str(e))
    return U.finish(chk)


if __name__ == "__main__":
    sys.exit(main())
