#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
p08_variants.py  --  P08 Task A: the R13 system and some natural variants of it.

WHAT THIS SCRIPT DOES (plain words)
-----------------------------------
Szollosi and Ostergard (SzO, EJC 27(1) 2020 #P1.23, p. 16) write that for the 13-gon pattern
they "discarded the meaningless complex solutions satisfying v^2 - v + 1 = 0".  Our own system
for that pattern (P07, T1) has exactly 6 complex solutions and none of them has v^2 - v + 1 = 0.
This script asks a bounded question: do some *other natural formulations* of the same pattern
have such solutions?  It builds the following polynomial systems for the R13 pattern (13 points,
6 colours; colour 0 := 1, colour c := x_c; v = x1 as in SzO) and computes their complex
solution sets exactly:

  ref    our full system: all 3x3 minors of the 12x12 matrix C (base point 12)  [= P07 T1]
  (i)    principal 3x3 minors of C only
  (ii)   principal minors of C of orders 3 and 4
  (iii)  Cayley-Menger determinants of the 4-point subsets that contain the base point
  (iv)   Cayley-Menger determinants of all 4-point subsets
  (v-r)  circle formulation, squared-distance form: all 13 points on one circle  <=>
         rank(r*J - D) <= 2 (D = squared-distance matrix, J = all-ones, r = 2 R^2 / colour-0 distance)
  (v-a)  circle formulation, SzO section 3 form: 13 x 13 Gram matrix with unit diagonal and
         off-diagonal entries a_0..a_5 (inner products), rank <= 2 (SzO Prop. 8, d = 2)
  (v-lit) the same unit-diagonal matrix read literally with "u = 1 and the identity map":
         off-diagonal entries 1, x1, ..., x5
  (vi)   our full system with base point 0 and with base point 6 (sanity check: must give 6)

For each system: a degree-reverse-lexicographic Groebner basis (python-flint, exact integers),
the dimension, the number of standard monomials (= the number of solutions counted with
multiplicity, when the dimension is 0), the eliminant in v (the generator of I cap Q[v], by exact
linear algebra on normal forms, our own Fraction code) and its factorisation, the test
"I + <v^2 - v + 1> = <1> ?" (no solution has v^2 - v + 1 = 0 exactly when this holds), and the
effect of the Rabinowitsch polynomial (we test every factor x_i, x_i - 1, x_i - x_j separately:
if I + <factor> = <1> for all of them, the Rabinowitsch polynomial removes nothing).

SECOND CHECK (independent code path): (1) pure Python (Fractions, no flint, no sympy) evaluates
every generator of every system at the regular 13-gon written exactly in Q(c), c = 2cos(2 pi/13);
if all vanish, the 6 Galois conjugates are 6 distinct solutions (lower bound 6). (2) sympy
(pure-Python Groebner bases, a different implementation from flint) computes a Groebner basis of a
seeded subset of the generators; a zero-dimensional subset ideal with 6 standard monomials is an
upper bound of 6 points for the full variant.  Together: exactly the 6 points of the 13-gon orbit.

Exact arithmetic only.  Floating point is used only for timings.
Last line: RESULT: PASS  or  RESULT: FAIL <reason>.

Usage (Anaconda Prompt):
    conda activate c7
    cd /d "C:\\Users\\bakea\\Desktop\\big money problems\\Erdos 132\\P08\\variant_test"
    python p08_variants.py
Runtime: about 5-10 minutes on the PC (sandbox: see the log).  RAM < 1 GB.

AI-generated (Claude, Anthropic) for the Erdos #132 project, P08.  Not reviewed by a human.
"""
import sys, os, time, json, hashlib, itertools, platform, random, argparse, math
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
R13 = "001102120321304231405324150534251504435251403453524130254534231201554433221100"
CONTROLS13_SHA = "fb0a3f12f5be59500b60503c9102eb9c8ec92bb7b6faa996b672311add04bb17"
# SzO p. 16 sextic for v (ascending coefficients): v^6 - 11v^5 + 45v^4 - 84v^3 + 70v^2 - 21v + 1
SZO_SEXTIC = [1, -21, 70, -84, 45, -11, 1]
N = 13

LOGF = None
def log(*a):
    s = " ".join(str(x) for x in a)
    print(s); sys.stdout.flush()
    if LOGF:
        LOGF.write(s + "\n"); LOGF.flush()

class Checks:
    def __init__(self): self.fails = []; self.n = 0
    def check(self, ok, what):
        self.n += 1
        log("  [%s] %s" % ("OK  " if ok else "FAIL", what))
        if not ok: self.fails.append(what)
CHK = Checks()

def content_sha256(path):
    data = open(path, "rb").read().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()

# ------------------------------------------------------------------ pattern helpers
def eidx(i, j):
    if i > j: i, j = j, i
    return j * (j - 1) // 2 + i
def colour(i, j):
    return int(R13[eidx(i, j)])

# ------------------------------------------------------------------ flint path
def det_generic(M):
    """Laplace expansion along the first row (matrices up to 5 x 5); works for flint polys."""
    k = len(M)
    if k == 1: return M[0][0]
    if k == 2: return M[0][0] * M[1][1] - M[0][1] * M[1][0]
    s = None
    for c in range(k):
        minor = [row[:c] + row[c + 1:] for row in M[1:]]
        t = M[0][c] * det_generic(minor)
        if c % 2: t = -t
        s = t if s is None else s + t
    return s

def dedup(polys):
    """distinct nonzero polynomials up to sign"""
    D = {}
    for q in polys:
        if q.is_zero(): continue
        if q.leading_coefficient() < 0: q = -q
        D[str(q)] = q
    return [D[k] for k in sorted(D)]

def build_system(kind, names, base=12, ring=None, keep=None):
    """Return the list of generators (as objects of `ring`, a callable building constants and
    variables).  `ring` is an adapter so the same builder serves flint and sympy and pure Python."""
    one, var = ring["one"], ring["var"]
    zero = one * 0
    if kind in ("v_a",):
        val = [var("a%d" % c) for c in range(6)]
    else:
        val = [one] + [var("x%d" % c) for c in range(1, 6)]
    d = lambda i, j: val[colour(i, j)]
    polys = []
    if kind in ("full", "p3", "p34"):
        idx = [i for i in range(N) if i != base]
        C = [[(2 * d(i, base) if i == j else d(i, base) + d(j, base) - d(i, j)) for j in idx] for i in idx]
        T = list(itertools.combinations(range(N - 1), 3))
        if kind == "full":
            k = 0
            for a, R in enumerate(T):
                for S in T[a:]:
                    if keep is None or keep(k):
                        polys.append(det_generic([[C[r][s] for s in S] for r in R]))
                    k += 1
        else:
            polys = [det_generic([[C[r][s] for s in R] for r in R]) for R in T]
            if kind == "p34":
                polys += [det_generic([[C[r][s] for s in R] for r in R])
                          for R in itertools.combinations(range(N - 1), 4)]
    elif kind in ("cm_base", "cm_all"):
        for S in itertools.combinations(range(N), 4):
            if kind == "cm_base" and base not in S: continue
            M = [[zero] + [one] * 4] + [[one] + [(d(a, b) if a != b else zero) for b in S] for a in S]
            polys.append(det_generic(M))
    elif kind in ("v_r", "v_a", "v_lit"):
        if kind == "v_r":
            r = var("r")
            H = [[(r if i == j else r - d(i, j)) for j in range(N)] for i in range(N)]
        else:   # unit diagonal
            H = [[(one if i == j else d(i, j)) for j in range(N)] for i in range(N)]
        T = list(itertools.combinations(range(N), 3))
        k = 0
        for a, R in enumerate(T):
            for S in T[a:]:
                if keep is None or keep(k):
                    polys.append(det_generic([[H[r_][s] for s in S] for r_ in R]))
                k += 1
    else:
        raise ValueError(kind)
    return polys

def flint_ring(names, order):
    import flint
    ctx = flint.fmpz_mpoly_ctx.get(tuple(names), order)
    g = dict(zip(names, ctx.gens()))
    one = ctx.from_dict({(0,) * len(names): 1})
    return {"ctx": ctx, "one": one, "var": lambda nm: g[nm]}

def flint_gb(polys, ctx):
    import flint
    return list(flint.fmpz_mpoly_vec(polys, ctx).buchberger_naive().autoreduction())

def drl_key(e):
    return (sum(e), tuple(-x for x in reversed(e)))

def lead_monoms(G):
    return [max((tuple(e) for e in q.monoms()), key=drl_key) for q in G]

def is_unit(G):
    return len(G) == 1 and G[0].is_constant() and not G[0].is_zero()

def krull_dim(L, nv):
    """dimension of the ideal from its leading monomials: largest set S of variables such that
    no leading monomial involves only variables of S"""
    for k in range(nv, -1, -1):
        for S in itertools.combinations(range(nv), k):
            Ss = set(S)
            if not any(all(e[i] == 0 for i in range(nv) if i not in Ss) for e in L):
                return k
    return 0

def std_monomials(L, nv):
    bounds = [None] * nv
    for e in L:
        nz = [i for i in range(nv) if e[i]]
        if len(nz) == 1:
            bounds[nz[0]] = e[nz[0]] if bounds[nz[0]] is None else min(bounds[nz[0]], e[nz[0]])
    if any(b is None for b in bounds): return None
    out = []
    for m in itertools.product(*[range(b) for b in bounds]):
        if not any(all(m[i] >= e[i] for i in range(nv)) for e in L): out.append(m)
    return out

# ---- our own normal forms over Q (Fractions) for the eliminant
def to_fdict(q):
    return {tuple(e): Fraction(int(c)) for e, c in q.to_dict().items()}
def flead(dct):
    return max(dct, key=drl_key)
def normal_form(f, G):
    G = [(flead(g), g) for g in G]
    f = dict(f); r = {}
    while f:
        m = flead(f); c = f.pop(m)
        for lm, g in G:
            if all(x <= y for x, y in zip(lm, m)):
                q = tuple(x - y for x, y in zip(m, lm)); fac = c / g[lm]
                for e, cg in g.items():
                    if e == lm: continue
                    ee = tuple(x + y for x, y in zip(e, q))
                    v = f.get(ee, 0) - fac * cg
                    if v: f[ee] = v
                    else: f.pop(ee, None)
                break
        else:
            r[m] = c
    return r
def dmul(a, b):
    r = {}
    for e1, c1 in a.items():
        for e2, c2 in b.items():
            e = tuple(x + y for x, y in zip(e1, e2)); v = r.get(e, 0) + c1 * c2
            if v: r[e] = v
            else: r.pop(e, None)
    return r
def eliminant(G, nv, var, maxdeg=100):
    """monic generator of I cap Q[x_var] (I zero-dimensional, G its degrevlex GB), ascending."""
    Gd = [to_fdict(q) for q in G]
    one = {(0,) * nv: Fraction(1)}
    xv = {tuple(1 if i == var else 0 for i in range(nv)): Fraction(1)}
    cur = normal_form(one, Gd); rows = []
    for k in range(maxdeg + 1):
        row = dict(cur); comb = {k: Fraction(1)}
        for piv, prow, pcomb in rows:
            if piv in row:
                f = row[piv] / prow[piv]
                for e, c in prow.items():
                    v = row.get(e, 0) - f * c
                    if v: row[e] = v
                    else: row.pop(e, None)
                for j, c in pcomb.items():
                    v = comb.get(j, 0) - f * c
                    if v: comb[j] = v
                    else: comb.pop(j, None)
        if not row:
            lc = comb[k]
            return [comb.get(j, Fraction(0)) / lc for j in range(k + 1)]
        rows.append((flead(row), row, comb))
        cur = normal_form(dmul(cur, xv), Gd)
    return None

def int_poly(coeffs):
    den = 1
    for c in coeffs: den = den * c.denominator // math.gcd(den, c.denominator)
    return [int(c * den) for c in coeffs]

def poly_text(asc, v="v"):
    terms = []
    for k in range(len(asc) - 1, -1, -1):
        c = asc[k]
        if c == 0: continue
        mon = "" if k == 0 else (v if k == 1 else "%s^%d" % (v, k))
        if mon and abs(c) == 1: s = ("-" if c < 0 else "+") + mon
        else: s = ("-" if c < 0 else "+") + str(abs(c)) + mon
        terms.append(s)
    t = " ".join(terms) if terms else "0"
    return t[1:] if t.startswith("+") else t

def factor_text(asc, v="v"):
    import flint
    fp = flint.fmpz_poly(asc)
    c, facs = fp.factor()
    parts = []
    for f, m in facs:
        a = [int(x) for x in f.coeffs()]
        parts.append(("(%s)" % poly_text(a, v)) + ("^%d" % m if m > 1 else ""))
    return (("%s * " % c) if c != 1 else "") + " * ".join(parts), [([int(x) for x in f.coeffs()], m) for f, m in facs]

# ------------------------------------------------------------------ pure-Python second path
class QcField:
    """Q(c), c = 2cos(2 pi/13), as Q[y]/(psi), psi = y^6 + y^5 - 5y^4 - 4y^3 + 6y^2 + 3y - 1.
    Elements: lists of 6 Fractions (ascending)."""
    PSI = [Fraction(x) for x in (-1, 3, 6, -4, -5, 1, 1)]
    def __init__(self): self.d = 6
    def red(self, a):
        a = list(a) + [Fraction(0)] * max(0, 6 - len(a))
        for k in range(len(a) - 1, 5, -1):
            c = a[k]
            if c:
                for j in range(7): a[k - 6 + j] -= c * self.PSI[j]
        return a[:6]
    def add(self, a, b): return [x + y for x, y in zip(a, b)]
    def sub(self, a, b): return [x - y for x, y in zip(a, b)]
    def mul(self, a, b):
        r = [Fraction(0)] * 11
        for i, x in enumerate(a):
            if x:
                for j, y in enumerate(b):
                    if y: r[i + j] += x * y
        return self.red(r)
    def const(self, q): return [Fraction(q)] + [Fraction(0)] * 5
    def is_zero(self, a): return all(x == 0 for x in a)
    def inv(self, a):
        # extended Euclid in Q[y] with psi
        def trim(p):
            p = list(p)
            while p and p[-1] == 0: p.pop()
            return p
        def pdivmod(u, w):
            u = trim(u); w = trim(w); q = [Fraction(0)] * max(1, len(u) - len(w) + 1)
            while len(u) >= len(w) and u:
                f = u[-1] / w[-1]; s = len(u) - len(w); q[s] = f
                for i, c in enumerate(w): u[s + i] -= f * c
                u = trim(u)
            return q, u
        def pmul(u, w):
            if not u or not w: return []
            r = [Fraction(0)] * (len(u) + len(w) - 1)
            for i, x in enumerate(u):
                for j, y in enumerate(w): r[i + j] += x * y
            return r
        def psub(u, w):
            n = max(len(u), len(w)); u = list(u) + [Fraction(0)] * (n - len(u)); w = list(w) + [Fraction(0)] * (n - len(w))
            return trim([x - y for x, y in zip(u, w)])
        r0, r1 = trim(self.PSI), trim(a); s0, s1 = [], [Fraction(1)]
        while r1:
            q, r = pdivmod(r0, r1)
            r0, r1 = r1, r
            s0, s1 = s1, psub(s0, pmul(q, s1))
        assert len(r0) == 1, "not invertible"
        return self.red([x / r0[0] for x in s0])

def cheb(F, m):
    """c_k = 2cos(2 pi k/m) in F, k = 0..m, from c_0 = 2, c_1 = y, c_{k+1} = c_1 c_k - c_{k-1}"""
    c = [F.const(2), [Fraction(0), Fraction(1)] + [Fraction(0)] * 4]
    for k in range(1, m):
        c.append(F.sub(F.mul(c[1], c[k]), c[k - 1]))
    return c

def r13_model(F):
    """Find the labelling of the 13-gon vertices that gives the pattern (pure Python search),
    return steps[c] = number of polygon steps of colour c."""
    # pattern point i -> vertex L[i]; try L[i] = (a*i + b) mod 13 is not general; do a backtracking
    # search with the constraint: colour(i,j) determines step(L[i]-L[j]) consistently.
    steps_of = {}
    def stp(a, b):
        k = (a - b) % N
        return min(k, N - k)
    L = [None] * N
    used = [False] * N
    cmap = {}
    def rec(i):
        if i == N: return True
        for v in range(N):
            if used[v]: continue
            ok = True; added = []
            for j in range(i):
                c = colour(i, j); s = stp(v, L[j])
                if c in cmap:
                    if cmap[c] != s: ok = False; break
                else:
                    if s in cmap.values(): ok = False; break
                    cmap[c] = s; added.append(c)
            if ok:
                L[i] = v; used[v] = True
                if rec(i + 1): return True
                used[v] = False; L[i] = None
            for c in added: cmap.pop(c, None)
        return False
    L[0] = 0; used[0] = True
    assert rec(1), "no labelling found"
    return L, dict(cmap)

def pure_ring(F):
    """adapter: elements of F, variables are fixed field elements (evaluation)"""
    return F

def eval_system_at_model(kind, F, point, base=12):
    """evaluate every generator at the exact model point (dict name -> F element); return the
    number of generators and the number that do not vanish."""
    one = F.const(1); zero = F.const(0)
    class E:
        __slots__ = ("v",)
        def __init__(self, v): self.v = v
        def __add__(s, o): return E(F.add(s.v, o.v if isinstance(o, E) else F.const(o)))
        __radd__ = __add__
        def __sub__(s, o): return E(F.sub(s.v, o.v if isinstance(o, E) else F.const(o)))
        def __rsub__(s, o): return E(F.sub(o.v if isinstance(o, E) else F.const(o), s.v))
        def __mul__(s, o): return E(F.mul(s.v, o.v if isinstance(o, E) else F.const(o)))
        __rmul__ = __mul__
        def __neg__(s): return E(F.sub(zero, s.v))
    ring = {"one": E(one), "var": lambda nm: E(point[nm])}
    polys = build_system(kind, None, base=base, ring=ring)
    bad = sum(1 for q in polys if not F.is_zero(q.v))
    return len(polys), bad

# ------------------------------------------------------------------ sympy second path
TOTALS = {"full": 24310, "v_r": 41041, "v_a": 41041, "v_lit": 41041}
def sympy_subset_bound(kind, names, base, seed, size, log_t):
    """sympy builds (itself) a seeded sample of `size` positions of the generator list (all of it
    for the small kinds) and computes a grevlex Groebner basis of the distinct nonzero ones."""
    import sympy
    syms = sympy.symbols(" ".join(names))
    if not isinstance(syms, (list, tuple)): syms = (syms,)
    g = dict(zip(names, syms))
    ring = {"one": sympy.Integer(1), "var": lambda nm: g[nm]}
    keep = None
    if kind in TOTALS:
        pos = set(random.Random(seed).sample(range(TOTALS[kind]), size))
        keep = lambda k: k in pos
    polys = build_system(kind, names, base=base, ring=ring, keep=keep)
    polys = [sympy.expand(q) for q in polys]
    D = {}
    for q in polys:
        if q == 0: continue
        D[sympy.srepr(q)] = q
    allp = [D[k] for k in sorted(D)]
    sub = allp
    t = time.time()
    G = sympy.groebner(sub, *syms, order="grevlex")
    zd = G.is_zero_dimensional
    nstd = None
    if zd:
        L = [sympy.Poly(q, *syms).monoms(order="grevlex")[0] for q in G.exprs]
        S = std_monomials(L, len(names))
        nstd = len(S) if S is not None else None
    return len(allp), len(sub), zd, nstd, time.time() - t

# ------------------------------------------------------------------ one variant
def analyse(label, kind, names, vname, base=12, rab_factors=None, extra_tests=None):
    import flint
    log("")
    log("=" * 100)
    log("VARIANT %s  (kind %s, variables %s, base point %d)" % (label, kind, ",".join(names), base))
    res = {"label": label, "kind": kind, "variables": names, "base_point": base}
    R = flint_ring(names, "degrevlex"); ctx = R["ctx"]
    t = time.time()
    polys = dedup(build_system(kind, names, base=base, ring=R))
    res["generators_distinct"] = len(polys)
    log("  generators (distinct, nonzero, up to sign): %d  (built in %.1f s)" % (len(polys), time.time() - t))
    t = time.time(); G = flint_gb(polys, ctx); tg = time.time() - t
    nv = len(names)
    if is_unit(G):
        log("  Groebner basis = {1}: NO complex solution at all (%.1f s)" % tg)
        res.update({"unit": True, "dim": -1})
        return res
    L = lead_monoms(G); dm = krull_dim(L, nv)
    S = std_monomials(L, nv) if dm == 0 else None
    res.update({"unit": False, "gb_size": len(G), "dim": dm, "n_std": len(S) if S is not None else None,
                "gb_seconds": round(tg, 1)})
    log("  flint degrevlex Groebner basis: %d elements (%.1f s); dimension %d; standard monomials %s"
        % (len(G), tg, dm, len(S) if S is not None else "-"))
    for q in G[:20]:
        log("      %s" % str(q)[:150])
    vi = names.index(vname)
    gv = R["var"](vname)
    # v^2 - v + 1 test
    t = time.time(); G2 = flint_gb(G + [gv * gv - gv + 1], ctx)   # <G> = I, so this is I + <v^2 - v + 1>
    u2 = is_unit(G2)
    res["v2v1_unit"] = u2
    log("  I + <%s^2 - %s + 1> = <1> ?  %s  (%.1f s)" % (vname, vname, "YES: no solution has v^2 - v + 1 = 0" if u2
        else "NO: some solution has v^2 - v + 1 = 0 (%d GB elements)" % len(G2), time.time() - t))
    for nm, poly_builder in (extra_tests or []):
        # the extra test lives in the ring with one more variable t (for a condition "q != 0" written as t*q - 1)
        Rt = flint_ring(names + ["t"], "degrevlex")
        lift = [Rt["ctx"].from_dict({tuple(e) + (0,): c for e, c in q.to_dict().items()}) for q in G]
        t = time.time(); G3 = flint_gb(lift + poly_builder(Rt), Rt["ctx"])
        ok3 = is_unit(G3)
        res.setdefault("extra_tests", {})[nm] = ok3
        log("  extra test: I + <%s> = <1> ?  %s  (%.1f s)" % (nm, "YES" if ok3 else "NO (%d GB elements)" % len(G3), time.time() - t))
    # eliminant
    if dm == 0:
        t = time.time()
        el = eliminant(G, nv, vi)
        eli = int_poly(el)
        ftxt, facs = factor_text(eli, vname)
        res["eliminant_v"] = eli
        res["eliminant_v_text"] = poly_text(eli, vname)
        res["eliminant_v_factors"] = ftxt
        sqf = all(m == 1 for _, m in facs)
        res["eliminant_squarefree"] = sqf
        log("  eliminant in %s (generator of I cap Q[%s]; own normal-form linear algebra, %.1f s):" % (vname, vname, time.time() - t))
        log("      %s" % poly_text(eli, vname))
        log("      factorisation over Z: %s" % ftxt)
        rad = sqf and len(eli) - 1 == len(S)
        res["radical_shape"] = rad
        if rad:
            log("  the eliminant is squarefree of degree %d = number of standard monomials: I is radical and" % (len(eli) - 1))
            log("  has exactly %d complex solutions, separated by %s" % (len(eli) - 1, vname))
        div = any(f == [1, -1, 1] for f, m in facs)
        res["v2v1_divides_eliminant"] = div
        CHK.check(div == (not u2), "%s: v^2 - v + 1 divides the eliminant <=> I + <v^2 - v + 1> is not <1> (two tests agree)" % label)
        # eliminants of the other variables (for the literal variant: where are the points?)
        if not rad:
            for j, nm in enumerate(names):
                if j == vi: continue
                ej = int_poly(eliminant(G, nv, j))
                log("      eliminant in %s: %s" % (nm, factor_text(ej, nm)[0]))
                res.setdefault("eliminants_other", {})[nm] = factor_text(ej, nm)[0]
    # Rabinowitsch factors
    if rab_factors:
        vanish = []
        t = time.time()
        for fname, fb in rab_factors:
            Gf = flint_gb(G + [fb(R)], ctx)
            if not is_unit(Gf): vanish.append(fname)
        res["rab_factors_vanishing_somewhere"] = vanish
        if not vanish:
            log("  Rabinowitsch: I + <F> = <1> for every factor F (%d factors, %.1f s): the Rabinowitsch polynomial"
                " removes nothing; with and without it the solution set is the same" % (len(rab_factors), time.time() - t))
        else:
            log("  Rabinowitsch: these factors vanish at some solution: %s (%.1f s)" % (vanish, time.time() - t))
            # full system with the Rabinowitsch polynomial: add u
            namesu = names + ["u"]
            Ru = flint_ring(namesu, "degrevlex")
            pu = dedup(build_system(kind, namesu, base=base, ring=Ru))
            Q = None
            for fname, fb in rab_factors:
                Q = fb(Ru) if Q is None else Q * fb(Ru)
            t = time.time(); Gu = flint_gb(pu + [1 + Ru["var"]("u") * Q], Ru["ctx"])
            if is_unit(Gu):
                log("  WITH the Rabinowitsch polynomial: Groebner basis = {1}: no admissible solution (%.1f s)" % (time.time() - t))
                res["with_rabinowitsch"] = "no solution"
            else:
                Lu = lead_monoms(Gu); du = krull_dim(Lu, len(namesu)); Su = std_monomials(Lu, len(namesu)) if du == 0 else None
                log("  WITH the Rabinowitsch polynomial: dimension %d, standard monomials %s (%.1f s)" % (du, len(Su) if Su else "-", time.time() - t))
                res["with_rabinowitsch"] = {"dim": du, "n_std": len(Su) if Su else None}
    return res

# ------------------------------------------------------------------ main
def main():
    global LOGF
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=HERE)
    ap.add_argument("--no-sympy", action="store_true", help="skip the sympy part of the second check")
    ap.add_argument("--controls13", default=os.path.join(HERE, "..", "..", "P06b", "controls13.txt"))
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    LOGF = open(os.path.join(args.out_dir, "p08_variants.log"), "w", encoding="utf-8")
    T0 = time.time()
    import flint, sympy
    log("p08_variants.py  (P08 Task A)  started %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    log("  Python %s on %s" % (sys.version.split()[0], platform.platform()))
    log("  python-flint %s, sympy %s" % (flint.__version__, sympy.__version__))
    log("  script content SHA-256 %s" % content_sha256(os.path.abspath(__file__)))
    log("  AI-generated (Claude, Anthropic); exact arithmetic only; not reviewed by a human.")
    log("")
    log("R13 pattern (13 points, 78 edges): %s" % R13)
    CHK.check(len(R13) == 78 and set(R13) == set("012345"), "the R13 pattern has 78 edges and exactly the 6 colours 0..5")
    if os.path.exists(args.controls13):
        h = content_sha256(args.controls13)
        lines = [l.strip() for l in open(args.controls13) if l.strip() and not l.startswith("#")]
        CHK.check(h == CONTROLS13_SHA and R13 in lines,
                  "the pattern is a line of %s (content SHA-256 %s = controls13 = L13)" % (os.path.relpath(args.controls13, HERE), h))
    else:
        log("  (controls13.txt not found at %s: the embedded pattern is used; it is the R13 line of P06b\\controls13.txt)" % args.controls13)

    X = ["x1", "x2", "x3", "x4", "x5"]
    def xf(i): return lambda R: R["var"]("x%d" % i)
    def xm1(i): return lambda R: R["var"]("x%d" % i) - 1
    def xx(i, j): return lambda R: R["var"]("x%d" % i) - R["var"]("x%d" % j)
    RAB_X = [("x%d" % i, xf(i)) for i in range(1, 6)] + [("x%d-1" % i, xm1(i)) for i in range(1, 6)] + \
            [("x%d-x%d" % (i, j), xx(i, j)) for i in range(1, 6) for j in range(i + 1, 6)]
    RAB_R = RAB_X + [("r", lambda R: R["var"]("r"))]
    def am1(i): return lambda R: R["var"]("a%d" % i) - 1
    def aa(i, j): return lambda R: R["var"]("a%d" % i) - R["var"]("a%d" % j)
    RAB_A = [("a%d-1" % i, am1(i)) for i in range(6)] + [("a%d-a%d" % (i, j), aa(i, j)) for i in range(6) for j in range(i + 1, 6)]
    # v for the inner-product form: v = (1 - a1)/(1 - a0); v^2 - v + 1 = 0 <=> (1-a1)^2 - (1-a1)(1-a0) + (1-a0)^2 = 0, a0 != 1
    def mapped_v2v1(R):
        a0, a1, t = R["var"]("a0"), R["var"]("a1"), R["var"]("t")
        return [(1 - a1) * (1 - a1) - (1 - a1) * (1 - a0) + (1 - a0) * (1 - a0), t * (1 - a0) - 1]

    results = []
    results.append(analyse("ref (our full system, base 12)", "full", X, "x1", 12, RAB_X))
    results.append(analyse("(i) principal 3x3 minors", "p3", X, "x1", 12, RAB_X))
    results.append(analyse("(ii) principal minors of orders 3 and 4", "p34", X, "x1", 12, RAB_X))
    results.append(analyse("(iii) CM determinants, 4-subsets with the base point", "cm_base", X, "x1", 12, RAB_X))
    results.append(analyse("(iv) CM determinants, all 4-subsets", "cm_all", X, "x1", 12, RAB_X))
    results.append(analyse("(v-r) circle, rank(rJ - D) <= 2", "v_r", X + ["r"], "x1", 12, RAB_R))
    results.append(analyse("(v-a) circle, unit-diagonal Gram matrix in inner products a0..a5", "v_a",
                           ["a0", "a1", "a2", "a3", "a4", "a5"], "a1", 12, RAB_A,
                           extra_tests=[("(1-a1)^2 - (1-a1)(1-a0) + (1-a0)^2, t(1-a0) - 1  [v^2 - v + 1 = 0 for v = (1-a1)/(1-a0), a0 != 1]", mapped_v2v1)]))
    results.append(analyse("(v-lit) unit-diagonal matrix with entries 1, x1..x5 (literal reading)", "v_lit", X, "x1", 12, RAB_X))
    results.append(analyse("(vi) our full system, base point 0", "full", X, "x1", 0, RAB_X))
    results.append(analyse("(vi) our full system, base point 6", "full", X, "x1", 6, RAB_X))

    # ---------------- consistency of (iii) with (i): CM(S + base) = -det C_S?  (identity check, flint)
    log("")
    log("IDENTITY CHECK (iii) vs (i): for every 3-subset S of the non-base points, CM(S + {base}) and the principal minor det C_S")
    R = flint_ring(X, "degrevlex")
    one = R["one"]; val = [one] + [R["var"]("x%d" % c) for c in range(1, 6)]
    d = lambda i, j: val[colour(i, j)]
    idx = [i for i in range(N) if i != 12]
    C = [[(2 * d(i, 12) if i == j else d(i, 12) + d(j, 12) - d(i, j)) for j in idx] for i in idx]
    ratios = set()
    for S in itertools.combinations(range(N - 1), 3):
        pm = det_generic([[C[r][s] for s in S] for r in S])
        pts = [idx[s] for s in S] + [12]
        M = [[one * 0] + [one] * 4] + [[one] + [(d(a, b) if a != b else one * 0) for b in pts] for a in pts]
        cm = det_generic(M)
        # find rational c with cm = c * pm
        if pm.is_zero():
            ratios.add("0" if cm.is_zero() else "bad")
            continue
        for k in (1, -1, 2, -2, 4, -4, 8, -8):
            if (cm * 1 - pm * k).is_zero() or (cm * 2 - pm * k).is_zero():
                ratios.add(str(k) if (cm - pm * k).is_zero() else "%d/2" % k); break
        else:
            ratios.add("other")
    log("  ratio CM / det C_S over all 220 subsets: %s" % sorted(ratios))
    CHK.check(len(ratios - {"0"}) == 1 and "other" not in ratios and "bad" not in ratios,
              "(iii) and (i) generate the same ideal: each CM determinant is a fixed nonzero constant times the principal minor")

    # ---------------- second check, pure Python: the 13-gon in Q(c)
    log("")
    log("SECOND CHECK 1 (pure Python, Fractions; no flint, no sympy): the regular 13-gon written exactly in Q(c), c = 2cos(2pi/13)")
    F = QcField()
    c = cheb(F, 13)
    # psi really is the minimal polynomial: y^6 psi(y + 1/y) = Phi_13(y) (check by expanding with integers)
    def polymul(a, b):
        r = [0] * (len(a) + len(b) - 1)
        for i, x in enumerate(a):
            for j, y in enumerate(b): r[i + j] += x * y
        return r
    psi = [-1, 3, 6, -4, -5, 1, 1]
    acc = [0] * 13
    yp1 = [1, 0, 1]   # y^2 + 1 = y*(y + 1/y)
    for k, ck in enumerate(psi):
        term = [ck]
        for _ in range(k): term = polymul(term, yp1)
        term = [0] * (6 - k) + term  # times y^(6-k)
        for i, x in enumerate(term): acc[i] += x
    CHK.check(acc == [1] * 13, "y^6 psi(y + 1/y) = 1 + y + ... + y^12 = Phi_13(y): psi is the minimal polynomial of c (degree 6 = phi(13)/2)")
    L, steps = r13_model(F)
    log("  labelling pattern point -> vertex: %s; colour -> polygon steps: %s" % (L, dict(sorted(steps.items()))))
    CHK.check(sorted(steps.values()) == [1, 2, 3, 4, 5, 6], "every colour is one chord length of the 13-gon (steps 1..6)")
    dsq = {cc: F.sub(F.const(2), c[s]) for cc, s in steps.items()}       # squared chord on the unit circle
    inv0 = F.inv(dsq[0])
    xpt = {"x%d" % cc: F.mul(dsq[cc], inv0) for cc in range(1, 6)}
    xpt["r"] = F.mul(F.const(2), inv0)                                     # r = 2R^2/d_0 with R = 1
    apt = {"a%d" % cc: F.sub(F.const(1), F.mul(F.const(Fraction(1, 2)), dsq[cc])) for cc in range(6)}  # inner products
    # SzO's v: its sextic vanishes at x1, and the other SzO formulas give x2..x5
    v = xpt["x1"]
    def fpoly(asc, z):
        r = F.const(0); pw = F.const(1)
        for a in asc:
            r = F.add(r, F.mul(F.const(a), pw)); pw = F.mul(pw, z)
        return r
    CHK.check(F.is_zero(fpoly(SZO_SEXTIC, v)), "SzO's sextic v^6 - 11v^5 + 45v^4 - 84v^3 + 70v^2 - 21v + 1 vanishes at v = x1 of the 13-gon")
    szo_rest = {"x2": [1, -2, 1], "x3": [0, 4, -4, 1], "x4": [1, -6, 11, -6, 1], "x5": [0, 9, -24, 22, -8, 1]}
    CHK.check(all(F.sub(fpoly(szo_rest[k], v), xpt[k]) == [0] * 6 for k in szo_rest),
              "SzO's formulas w, x, y, z (p. 16) give x2..x5 of the 13-gon: the identity variable map is right")
    CHK.check(not F.is_zero(fpoly([1, -1, 1], v)), "v^2 - v + 1 is not zero at v = x1 of the 13-gon (its minimal polynomial is the sextic)")
    distinct = len(set(tuple(F.add(c[k], F.const(2))) for k in range(1, 7))) == 6
    lowers = {}
    for res in results:
        kind = res["kind"]; base = res["base_point"]
        pt = apt if kind == "v_a" else xpt
        if kind == "v_lit":
            continue
        ng, bad = eval_system_at_model(kind, F, pt, base=base)
        lowers[res["label"]] = (bad == 0)
        CHK.check(bad == 0, "%s: all %d generators vanish exactly at the 13-gon point (so at its 6 Galois conjugates)" % (res["label"], ng))
    # the literal variant: the point x1 = ... = x5 = 1 (all off-diagonal entries 1)
    one_pt = {"x%d" % cc: F.const(1) for cc in range(1, 6)}
    ng, bad = eval_system_at_model("v_lit", F, one_pt)
    CHK.check(bad == 0, "(v-lit): all %d generators vanish at x1 = ... = x5 = 1 (G = all-ones matrix, rank 1)" % ng)

    # ---------------- second check, sympy: an upper bound from a seeded subset
    if not args.no_sympy:
        log("")
        log("SECOND CHECK 2 (sympy Groebner bases, pure Python, a different implementation): seeded subsets of the generators")
        # for the full systems the subset is the 220 principal 3x3 minors (all of them are generators of the full system)
        plan = [("ref (our full system, base 12)", "p3", X, 12, 0), ("(i) principal 3x3 minors", "p3", X, 12, 0),
                ("(ii) principal minors of orders 3 and 4", "p34", X, 12, 40),
                ("(iii) CM determinants, 4-subsets with the base point", "cm_base", X, 12, 40),
                ("(iv) CM determinants, all 4-subsets", "cm_all", X, 12, 40),
                ("(v-r) circle, rank(rJ - D) <= 2", "v_r", X + ["r"], 12, 80),
                ("(v-a) circle, unit-diagonal Gram matrix in inner products a0..a5", "v_a", ["a0", "a1", "a2", "a3", "a4", "a5"], 12, 300),
                ("(v-lit) unit-diagonal matrix with entries 1, x1..x5 (literal reading)", "v_lit", X, 12, 80),
                ("(vi) our full system, base point 0", "p3", X, 0, 0), ("(vi) our full system, base point 6", "p3", X, 6, 0)]
        flint_by_label = {r["label"]: r for r in results}
        for label, kind, names, base, size in plan:
            nall, nsub, zd, nstd, ts = sympy_subset_bound(kind, names, base, 20261203, size, None)
            fr = flint_by_label[label]
            log("  %s: sympy GB of %d of the %d distinct generators: %s, standard monomials %s (%.1f s)"
                % (label, nsub, nall, "zero-dimensional" if zd else "NOT zero-dimensional", nstd, ts))
            if fr.get("n_std") is not None and zd:
                CHK.check(nstd == fr["n_std"], "%s: the subset bound (%s) equals flint's count (%s) for the whole system" % (label, nstd, fr["n_std"]))
            else:
                CHK.check(False, "%s: sympy subset not zero-dimensional or flint count missing" % label)

    # ---------------- conclusions
    log("")
    log("CONCLUSIONS")
    va = [r for r in results if r["kind"] == "v_a"][0]
    for r in results:
        if r.get("unit"):
            log("  %-75s no complex solution" % r["label"]); continue
        log("  %-75s dim %s, %s solutions (with multiplicity); eliminant %s; v^2-v+1: %s; Rabinowitsch factors vanishing: %s"
            % (r["label"], r["dim"], r.get("n_std"), r.get("eliminant_v_factors", "-"),
               "none" if r.get("v2v1_unit") else "SOME", r.get("rab_factors_vanishing_somewhere", "-")))
    six = [r for r in results if r["kind"] not in ("v_lit", "v_a")]
    CHK.check(all(r.get("dim") == 0 and r.get("n_std") == 6 and r.get("radical_shape") and not r.get("rab_factors_vanishing_somewhere") for r in six),
              "every variant except (v-a) and (v-lit) is zero-dimensional and radical with exactly 6 complex solutions, with or without the Rabinowitsch polynomial")
    CHK.check(va.get("with_rabinowitsch") == {"dim": 0, "n_std": 6},
              "(v-a): with the Rabinowitsch polynomial (SzO Prop. 8, d = 2) exactly 6 solutions (counted with multiplicity)")
    CHK.check(all(r.get("v2v1_unit") for r in results), "NO tested variant has a solution with v^2 - v + 1 = 0")
    CHK.check(all(va.get("extra_tests", {}).values()), "(v-a): no solution with v^2 - v + 1 = 0 for v = (1 - a1)/(1 - a0) either")
    log("  (v-a) has 13 solutions counted with multiplicity: the 6 points of the 13-gon on the unit circle (a_c = cos(2 pi k/13)) and the")
    log("  degenerate point a0 = ... = a5 = 1 (all points equal; multiplicity %s); the Rabinowitsch factors a_i - 1 remove it." % (va.get("n_std", 0) - 6 if va.get("n_std") else "?"))
    vl = [r for r in results if r["kind"] == "v_lit"][0]
    log("  (v-lit) is degenerate: its only solution is x1 = ... = x5 = 1 (multiplicity %s); every Rabinowitsch factor x_i - 1"
        " vanishes there, so with the Rabinowitsch polynomial it has no solution." % vl.get("n_std"))
    json.dump({"results": results, "checks": CHK.n, "fails": CHK.fails}, open(os.path.join(args.out_dir, "p08_variants_results.json"), "w"),
              indent=1, sort_keys=True, default=str)
    log("")
    log("checks: %d, failed: %d" % (CHK.n, len(CHK.fails)))
    log("Total runtime %.1f min" % ((time.time() - T0) / 60))
    log("RESULT: PASS" if not CHK.fails else "RESULT: FAIL %s" % CHK.fails[0])

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("RESULT: FAIL exception %r" % (e,))
        sys.exit(1)
