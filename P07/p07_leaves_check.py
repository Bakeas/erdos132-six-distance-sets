# -*- coding: utf-8 -*-
"""
p07_leaves_check.py   (Erdos #132, worker prompt P07, task T1(d))  --  independent checker of the leaf certificates

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
It reads the three files t1\\leaf_*.json written by p07_t1_solve.py and re-proves, with its
OWN code, everything they claim:

 (a) all complex solutions.  It rebuilds every 3 x 3 minor of C from the pattern string
     (its own polynomial code: dictionaries {exponent tuple: Fraction}; no python-flint, no
     p03/p05/p06/p07 module).  Then:
       1. every element g of the stored degrevlex basis G0 is an explicit combination of minors
          (the stored cofactors are multiplied out and compared with g)          -> G0 inside I0;
       2. G0 is a Groebner basis (every S-polynomial reduces to 0 modulo G0);
       3. every minor reduces to 0 modulo G0                                    -> I0 inside <G0>;
       so <G0> = I0 (the ideal of the minors, colour 0 = 1).  4. the lex triangular set T0
       reduces to 0 modulo G0 and G0 has N standard monomials (N = dim Q[x]/I0);
       5. the eliminant of T0 is squarefree and its factors have total degree N; every minor
          vanishes at the generic solution x = h(t) of every factor f (exact, modulo f).
       Hence the zero set of I0 is exactly {h(t) : f(t) = 0}, N points.  With the Rabinowitsch
       polynomial, a point is a solution iff the product Q of the factors x_i, x_i - 1,
       x_i - x_j is nonzero there; Q modulo f decides this for all roots of f at once (f is
       irreducible), and u = -1/Q is computed and compared.
 (b) admissibility.  Real roots: exact Sturm sequences; isolating intervals with rational end
     points; signs by exact rational interval arithmetic: every squared distance is positive,
     and the stored 2 x 2 principal block of C is positive definite.  Together with rank <= 2
     (all minors vanish) this gives: C is positive semidefinite of rank 2, C_ii > 0 and
     C_ij < (C_ii + C_jj)/2 (SzO Theorem 11 with d = 2).
 (c) similarity.  The known set is rebuilt exactly in its number field L (cyclotomic: L =
     Q(2cos(2pi/m)), whose minimal polynomial psi is verified through the cyclotomic
     polynomial; hexagram: integer coordinates).  The stored labelling must give the
     pattern, and the model's squared distances x^M (colour 0 = 1) must satisfy T0 exactly in
     L.  Because f is irreducible, every root of f is the image of x^M under an embedding of
     L, and every embedding maps the model onto the same point set; so every solution is
     the known set up to similarity.
 (e) SzO p. 16: their parametrised solutions satisfy our triangular system exactly (after
     renormalising), with the stored variable map.
Optional: --sympy-gb recomputes the degrevlex basis of the stored subset of minors with
sympy (a second engine) and compares it with G0 (about 2-5 minutes per leaf).

Uses: the standard library; sympy only for the irreducibility of univariate polynomials
(and, with --sympy-gb, for Groebner bases).

    python p07_leaves_check.py                       checks t1\\leaf_*.json against ..\\P06b\\recert13\\L13_v2.txt
    python p07_leaves_check.py --sympy-gb            the same plus the sympy recomputation
    python p07_leaves_check.py --dir DIR --leaves-list FILE
Last line: RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, json, time, glob, hashlib, itertools, argparse
from fractions import Fraction
from math import comb, gcd

# sympy must not use python-flint as its ground types (it would load flint, which this checker
# must not use): force sympy's pure-Python arithmetic BEFORE sympy is imported anywhere.
os.environ["SYMPY_GROUND_TYPES"] = "python"
HERE = os.path.dirname(os.path.abspath(__file__))
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

FAILS = []


def check(cond, what):
    print("  [%s] %s" % ("OK  " if cond else "FAIL", what))
    sys.stdout.flush()
    if not cond:
        FAILS.append(what)
    return bool(cond)


# =============================================================== multivariate polynomials {exp tuple: Fraction}
def padd(a, b, s=1):
    r = dict(a)
    for e, c in b.items():
        v = r.get(e, 0) + s * c
        if v:
            r[e] = v
        else:
            r.pop(e, None)
    return r


def pmul(a, b):
    r = {}
    for e1, c1 in a.items():
        for e2, c2 in b.items():
            e = tuple(x + y for x, y in zip(e1, e2))
            v = r.get(e, 0) + c1 * c2
            if v:
                r[e] = v
            else:
                r.pop(e, None)
    return r


def pscale(a, c, mono=None):
    if mono is None:
        return {e: v * c for e, v in a.items()} if c else {}
    return {tuple(x + y for x, y in zip(e, mono)): v * c for e, v in a.items()} if c else {}


def drl_key(e):
    """degrevlex with x1 > x2 > ... : larger key = larger monomial"""
    return (sum(e), tuple(-x for x in reversed(e)))


def lex_key(e):
    return tuple(e)


def lm(a, key):
    return max(a, key=key)


def divides(a, b):
    return all(x <= y for x, y in zip(a, b))


def nf(h, G, key):
    """Full normal form of h modulo the list G (each a dict) for the order `key`."""
    lead = [(lm(g, key), g) for g in G]
    h = dict(h)
    out = {}
    while h:
        m = max(h, key=key)
        c = h[m]
        for L, g in lead:
            if divides(L, m):
                mono = tuple(x - y for x, y in zip(m, L))
                h = padd(h, pscale(g, c / g[L], mono), -1)
                break
        else:
            out[m] = c
            del h[m]
    return out


def parse_poly(d, nv):
    out = {}
    for es, c in d.items():
        e = tuple(int(x) for x in es.split(",")) if es else ()
        if len(e) != nv:
            raise ValueError("exponent length")
        out[e] = Fraction(c)
    return out


# =============================================================== univariate polynomials (lists of Fractions, low -> high)
def ut(a):
    a = list(a)
    while a and a[-1] == 0:
        a.pop()
    return a


def uadd(a, b, s=1):
    n = max(len(a), len(b))
    return ut([(a[i] if i < len(a) else 0) + s * (b[i] if i < len(b) else 0) for i in range(n)])


def umul(a, b):
    if not a or not b:
        return []
    r = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                r[i + j] += x * y
    return ut(r)


def udivmod(a, m):
    a = [Fraction(x) for x in ut(a)]
    m = ut(m)
    q = [Fraction(0)] * max(0, len(a) - len(m) + 1)
    while a and len(a) >= len(m):
        c = a[-1] / m[-1]
        s = len(a) - len(m)
        q[s] = c
        for i, y in enumerate(m):
            a[s + i] -= c * y
        a = ut(a)
    return ut(q), a


def umod(a, m):
    return udivmod(a, m)[1]


def uinv(a, m):
    r0, r1 = ut(m), umod(a, m)
    s0, s1 = [], [Fraction(1)]
    while r1:
        q, r = udivmod(r0, r1)
        r0, r1 = r1, r
        s0, s1 = s1, uadd(s0, umul(q, s1), -1)
    if len(r0) != 1:
        raise ValueError("not invertible")
    return umod([x / r0[0] for x in s0], m)


def ugcd(a, b):
    a, b = ut(a), ut(b)
    while b:
        a, b = b, umod(a, b)
    return [x / a[-1] for x in a] if a else a


def uderiv(a):
    return ut([i * a[i] for i in range(1, len(a))])


def ueval(a, x):
    r = Fraction(0)
    for c in reversed(a):
        r = r * x + c
    return r


def sturm_count(f, a, b):
    seq = [f, uderiv(f)]
    while seq[-1] and len(seq[-1]) > 1:
        r = umod(seq[-2], seq[-1])
        if not r:
            break
        seq.append([-x for x in r])

    def var(x):
        s = [v for v in (ueval(q, x) for q in seq if q) if v != 0]
        return sum(1 for i in range(len(s) - 1) if (s[i] > 0) != (s[i + 1] > 0))
    return var(a) - var(b)


def isolate(f):
    if len(f) == 2:
        r = -f[0] / f[1]
        return [(r - 1, r)]
    B = Fraction(int(1 + max(abs(c / f[-1]) for c in f[:-1])) + 1)
    out, st = [], [(-B, B)]
    while st:
        a, b = st.pop()
        kk = sturm_count(f, a, b)
        if kk == 1:
            out.append((a, b))
        elif kk > 1:
            m = (a + b) / 2
            st += [(a, m), (m, b)]
    return sorted(out)


def ival(g, a, b):
    lo = hi = Fraction(0)
    for c in reversed(g):
        cs = [lo * a, lo * b, hi * a, hi * b]
        lo, hi = min(cs) + c, max(cs) + c
    return lo, hi


def sign_at(g, f, a, b):
    """Sign of g(theta), theta the only root of f in (a, b]; needs g mod f != 0, f irreducible."""
    g = umod(g, f)
    if not g:
        return 0
    for _ in range(500):
        lo, hi = ival(g, a, b)
        if lo > 0:
            return 1
        if hi < 0:
            return -1
        m = (a + b) / 2
        if ueval(f, m) == 0:
            raise RuntimeError("rational root at a midpoint (f is not irreducible of degree > 1)")
        a, b = (a, m) if sturm_count(f, a, m) == 1 else (m, b)
    raise RuntimeError("sign not decided")


def _pm_mod(a, m, p):
    """a mod m over F_p (lists of ints, low -> high; m monic)."""
    a = [x % p for x in a]
    while len(a) >= len(m):
        c = a[-1]
        if c:
            s = len(a) - len(m)
            for i, y in enumerate(m):
                a[s + i] = (a[s + i] - c * y) % p
        a.pop()
    while a and a[-1] == 0:
        a.pop()
    return a


def _pm_mulmod(a, b, m, p):
    if not a or not b:
        return []
    r = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                r[i + j] += x * y
    return _pm_mod(r, m, p)


def _pm_gcd(a, b, p):
    a, b = list(a), list(b)
    while b:
        inv = pow(b[-1], -1, p)
        b = [(x * inv) % p for x in b]
        a = _pm_mod(a, b, p)
        a, b = b, a
    return a


def _frob_power(m, p, k):
    """x^(p^k) mod m over F_p."""
    r = [0, 1]
    for _ in range(k):
        e, base, acc = p, r, [1]
        while e:
            if e & 1:
                acc = _pm_mulmod(acc, base, m, p)
            base = _pm_mulmod(base, base, m, p)
            e >>= 1
        r = acc
    return r


def irreducible_modp(f, primes=(2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97)):
    """Pure-Python proof of irreducibility over Q: f (Fractions) is made a primitive integer
    polynomial; if f mod p is irreducible of the same degree for some prime p (Rabin's test:
    x^(p^n) = x mod f and gcd(x^(p^(n/q)) - x, f) = 1 for every prime q | n), then f is
    irreducible over Q.  Returns the prime used, or None if no listed prime works."""
    from math import lcm
    den = 1
    for c in f:
        den = lcm(den, Fraction(c).denominator)
    F = [int(Fraction(c) * den) for c in f]
    n = len(F) - 1
    if n <= 1:
        return 1 if n == 1 else None
    qs = [q for q in range(2, n + 1) if n % q == 0 and all(q % r for r in range(2, q))]
    for p in primes:
        if F[-1] % p == 0:
            continue
        inv = pow(F[-1], -1, p)
        m = [(c * inv) % p for c in F]
        if _pm_mod(_frob_power(m, p, n), m, p) != [0, 1]:
            continue
        ok = True
        for q in qs:
            h = _frob_power(m, p, n // q)
            h = h + [0] * max(0, 2 - len(h))
            h[1] = (h[1] - 1) % p
            while h and h[-1] == 0:
                h.pop()
            g = _pm_gcd(m, h, p)
            if len(g) != 1:
                ok = False
                break
        if ok:
            return p
    return None


def irreducible(f):
    """Exact irreducibility over Q: a pure-Python proof modulo a prime (degree 1 is trivial); sympy
    (pure-Python ground types) is asked only if no small prime works, and must agree otherwise."""
    import sympy
    t = sympy.Symbol("t")
    P = sympy.Poly([sympy.Rational(c.numerator, c.denominator) for c in reversed(f)], t)
    sy = P.is_irreducible
    pr = irreducible_modp(f)
    if pr is not None and not sy:
        raise RuntimeError("sympy and the mod-p proof disagree about irreducibility")
    return pr is not None or sy


# =============================================================== the field L = Q[y]/(psi)
class Field(object):
    def __init__(self, psi):
        self.psi = ut([Fraction(c) for c in psi])

    def r(self, a):
        return tuple(umod(list(a), self.psi))

    def add(self, a, b, s=1):
        return self.r(uadd(list(a), list(b), s))

    def mul(self, a, b):
        return self.r(umul(list(a), list(b)))

    def inv(self, a):
        return tuple(uinv(list(a), self.psi))

    def c(self, v):
        return self.r([Fraction(v)])

    def ev(self, coeffs, a):
        out = ()
        for c in reversed(coeffs):
            out = self.add(self.mul(out, a), self.c(c))
        return out


def cyclotomic(m):
    """Phi_m(z) by exact division: z^m - 1 = prod_{d | m} Phi_d(z)."""
    P = {}
    for d in range(1, m + 1):
        if m % d:
            continue
        q = [Fraction(-1)] + [Fraction(0)] * (d - 1) + [Fraction(1)]
        for e in range(1, d):
            if d % e == 0:
                q, r = udivmod(q, P[e])
                if r:
                    raise RuntimeError("cyclotomic division")
        P[d] = q
    return P[m]


def phi(m):
    return sum(1 for j in range(1, m + 1) if gcd(j, m) == 1)


def check_psi(psi, m):
    """psi = minimal polynomial of 2cos(2pi/m):  z^d psi(z + 1/z) = Phi_m(z) * const and
    deg psi = phi(m)/2.  Then the roots of psi are exactly zeta^j + zeta^-j, gcd(j, m) = 1."""
    d = len(psi) - 1
    acc = []
    zz = [Fraction(1), Fraction(0), Fraction(1)]       # z^2 + 1 = z * (z + 1/z)
    for i, c in enumerate(psi):
        term = [Fraction(c)]
        for _ in range(i):
            term = umul(term, zz)
        term = [Fraction(0)] * (d - i) + term        # times z^(d - i)
        acc = uadd(acc, term)
    q, r = udivmod(acc, cyclotomic(m))
    return (not r) and len(q) == 1 and 2 * d == phi(m)


def model_field(model):
    if model["type"] == "cyclotomic":
        return Field(model["psi"])
    return Field([0, 1])


def model_points_dist(model, F):
    if model["type"] == "cyclotomic":
        m = model["m"]
        c = [F.c(2), F.r([Fraction(0), Fraction(1)])]
        for j in range(1, m - 1):
            c.append(F.add(F.mul(c[1], c[j]), c[j - 1], -1))
        pts = list(range(m)) + (["O"] if model.get("centre") else [])

        def dist(a, b):
            if a == "O" or b == "O":
                return F.c(1)
            return F.add(F.c(2), c[(a - b) % m], -1)
        return pts, dist
    pts = [tuple(q) for q in model["points"]]

    def dist(a, b):
        u, v = a[0] - b[0], a[1] - b[1]
        return F.c(u * u + u * v + v * v)
    return pts, dist


# =============================================================== the system
def eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def build_minors(p, nv):
    n = 2
    while comb(n, 2) < len(p):
        n += 1
    assert comb(n, 2) == len(p)
    b = n - 1
    one = tuple([0] * nv)

    def var(c):
        if c == 0:
            return {one: Fraction(1)}
        e = [0] * nv
        e[c - 1] = 1
        return {tuple(e): Fraction(1)}
    d = lambda i, j: var(int(p[eidx(i, j)]))
    C = [[(pscale(d(i, b), 2) if i == j else padd(padd(d(i, b), d(j, b)), d(i, j), -1)) for j in range(b)] for i in range(b)]
    trip = list(itertools.combinations(range(b), 3))
    M = {}
    for x in range(len(trip)):
        for y in range(x, len(trip)):
            R, S = trip[x], trip[y]
            A = [[C[r][s] for s in S] for r in R]
            det = {}
            for (s0, s1, s2), sg in (((0, 1, 2), 1), ((1, 2, 0), 1), ((2, 0, 1), 1), ((0, 2, 1), -1), ((1, 0, 2), -1), ((2, 1, 0), -1)):
                det = padd(det, pmul(pmul(A[0][s0], A[1][s1]), A[2][s2]), sg)
            M[(R, S)] = det
    return n, C, M


# =============================================================== one leaf
def check_leaf(path, args):
    print("\n" + "-" * 100)
    raw = open(path, "rb").read()
    print("LEAF FILE %s (content SHA-256 %s)" % (os.path.basename(path), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()))
    J = json.loads(raw.decode("ascii"))
    p = J["pattern"]
    k = max(int(c) for c in p) + 1
    check(sorted(set(p)) == [str(c) for c in range(k)] and k == len(J["variables"]) + 1,
          "pattern %s uses the colours 0..%d; variables %s" % (p, k - 1, J["variables"]))
    nv = k - 1
    t0 = time.time()
    n, C, M = build_minors(p, nv)
    nz = {RS: m for RS, m in M.items() if m}
    check(len(nz) == J["n_minors_nonzero"] and n == 13, "own rebuild: %d points, %d pairs of triples, %d nonzero minors (= solver) [%.0f s]"
          % (n, len(M), len(nz), time.time() - t0))
    G0 = [parse_poly(g, nv) for g in J["G0_degrevlex"]]
    T0 = [parse_poly(g, nv) for g in J["T0_lex"]]

    # 1. membership: g = sum c_RS * minor_RS
    ok = len(J["membership"]) == len(G0)
    for g, cert in zip(G0, J["membership"]):
        tot = {}
        for ent in cert:
            RS = (tuple(ent["R"]), tuple(ent["S"]))
            if RS not in nz:
                ok = False
                break
            tot = padd(tot, pmul(parse_poly(ent["c"], nv), nz[RS]))
        if tot != g:
            ok = False
    check(ok, "1. every element of G0 (%d) equals its stored combination of minors (multiplied out exactly): G0 is inside I0" % len(G0))

    # 2. G0 is a Groebner basis (degrevlex)
    key = drl_key
    allzero = True
    for i in range(len(G0)):
        for j in range(i + 1, len(G0)):
            a, b = G0[i], G0[j]
            La, Lb = lm(a, key), lm(b, key)
            L = tuple(max(x, y) for x, y in zip(La, Lb))
            S = padd(pscale(a, 1 / a[La], tuple(x - y for x, y in zip(L, La))), pscale(b, 1 / b[Lb], tuple(x - y for x, y in zip(L, Lb))), -1)
            if nf(S, G0, key):
                allzero = False
    check(allzero, "2. all %d S-polynomials of G0 reduce to 0: G0 is a Groebner basis (degrevlex, %s)" % (comb(len(G0), 2), " > ".join(J["variables"])))

    # 3. every minor reduces to 0
    t = time.time()
    bad = sum(1 for m in nz.values() if nf(m, G0, key))
    check(bad == 0, "3. all %d nonzero minors reduce to 0 modulo G0: I0 is inside <G0>; hence <G0> = I0 [%.0f s]" % (len(nz), time.time() - t))

    # 4. T0 in <G0>, standard monomials
    check(all(not nf(q, G0, key) for q in T0), "4. every element of the lex triangular set T0 reduces to 0 modulo G0 (T0 is inside I0)")
    lms = [lm(g, key) for g in G0]
    pure = {}
    for e in lms:
        nzv = [i for i in range(nv) if e[i]]
        if len(nzv) == 1:
            pure[nzv[0]] = min(pure.get(nzv[0], 10 ** 9), e[nzv[0]])
    zd = len(pure) == nv
    N = sum(1 for e in itertools.product(*[range(pure[i]) for i in range(nv)]) if not any(divides(L, e) for L in lms)) if zd else -1
    check(zd and N == J["dim_quotient_I0"], "   I0 is zero-dimensional, dim_Q Q[x]/I0 = %d standard monomials (= solver)" % N)

    # 5. T0: shape, eliminant, factors
    last = nv - 1
    f0 = [q for q in T0 if all(all(e[i] == 0 for i in range(last)) for e in q)]
    check(len(f0) == 1, "5. T0 has exactly one element in %s alone (the eliminant)" % J["variables"][last])
    f0 = f0[0]
    fu = ut([f0.get(tuple([0] * last + [d]), Fraction(0)) for d in range(max(e[last] for e in f0) + 1)])
    fu = [c / fu[-1] for c in fu]
    hmap = {}
    for q in T0:
        if q is f0:
            continue
        vs = set(i for e in q for i in range(nv) if e[i]) - {last}
        if len(vs) != 1:
            continue
        i = vs.pop()
        lead = [c for e, c in q.items() if e[i] == 1 and sum(e) == 1]
        if len(lead) == 1 and all(e[i] <= 1 for e in q) and all(e[i] == 0 or sum(e) == 1 for e in q):
            rest = {}
            for e, c in q.items():
                if e[i] == 0:
                    rest[e[last]] = rest.get(e[last], 0) + c
            hmap[i] = ut([-rest.get(d, 0) / lead[0] for d in range(max(rest) + 1 if rest else 1)])
    hmap[last] = [Fraction(0), Fraction(1)]
    check(len(hmap) == nv, "   T0 is in shape position: x_i = h_i(%s) for every i" % J["variables"][last])
    comps = J["components"]
    prod = [Fraction(1)]
    for cc in comps:
        prod = umul(prod, [Fraction(x) for x in cc["f"]])
    check(prod == fu, "   the stored components multiply to the eliminant (%d factor(s))" % len(comps))
    check(len(ugcd(fu, uderiv(fu))) == 1 and len(fu) - 1 == N, "   the eliminant is squarefree of degree %d = N: exactly N distinct zeros of T0" % (len(fu) - 1))
    nsol = 0
    for cc in comps:
        f = [Fraction(x) for x in cc["f"]]
        irr = irreducible(f)
        hx = {i: umod(hmap[i], f) for i in range(nv)}
        same_h = all(hx[i] == [Fraction(x) for x in cc["h"][J["variables"][i]]] for i in range(nv))
        # all minors at the generic point
        powc = {}

        def pw(i, e):
            if (i, e) not in powc:
                r = [Fraction(1)]
                for _ in range(e):
                    r = umod(umul(r, hx[i]), f)
                powc[(i, e)] = r
            return powc[(i, e)]
        badm = 0
        for m in nz.values():
            acc = []
            for e, c in m.items():
                term = [c]
                for i in range(nv):
                    if e[i]:
                        term = umod(umul(term, pw(i, e[i])), f)
                acc = uadd(acc, term)
            if umod(acc, f):
                badm += 1
        vals = [[Fraction(1)]] + [hx[i] for i in range(nv)]
        Q = [Fraction(1)]
        for i in range(1, k):
            Q = umod(umul(Q, umul(vals[i], uadd(vals[i], [Fraction(1)], -1))), f)
        for i in range(1, k):
            for j in range(i + 1, k):
                Q = umod(umul(Q, uadd(vals[i], vals[j], -1)), f)
        degenerate = not Q
        uok = True
        if not degenerate:
            u = umod([-x for x in uinv(Q, f)], f)
            uok = u == [Fraction(x) for x in cc["u"]]
            nsol += len(f) - 1
        check(irr and same_h and badm == 0 and degenerate == cc["Q_is_zero"] and uok,
              "   component f = %s: irreducible, all %d minors vanish at x = h(t) mod f, Rabinowitsch product %s"
              % (cc["f_text"], len(nz), "= 0 (degenerate: excluded)" if degenerate else "!= 0, u = -1/Q (= solver)"))
    check(nsol == J["n_complex_solutions_full_system"],
          "   ==> the full system (minors, colour 0 = 1, Rabinowitsch) has exactly %d complex solution(s)" % nsol)

    # (b) admissibility
    b = n - 1
    nadm = 0
    for rec in J["real_roots"]:
        cc = comps[rec["component"]]
        f = [Fraction(x) for x in cc["f"]]
        a, bb = Fraction(rec["interval"][0]), Fraction(rec["interval"][1])
        okint = sturm_count(f, a, bb) == 1
        vals = [[Fraction(1)]] + [umod(hmap[i], f) for i in range(nv)]
        signs = [sign_at(v, f, a, bb) for v in vals]
        dv = lambda i, j: vals[int(p[eidx(i, j)])]

        def Cu(i, j):
            if i == j:
                return uadd(dv(i, b), dv(i, b))
            return uadd(uadd(dv(i, b), dv(j, b)), dv(i, j), -1)
        i, j = rec["pd_block"]
        det2 = uadd(umul(Cu(i, i), Cu(j, j)), umul(Cu(i, j), Cu(i, j)), -1)
        s1, s2 = sign_at(Cu(i, i), f, a, bb), sign_at(det2, f, a, bb)
        good = okint and all(s > 0 for s in signs) and s1 > 0 and s2 > 0
        nadm += good
        check(good == rec["admissible"] and good,
              "(b) real root in (%s, %s] of %s: all %d squared distances > 0, block {%d,%d} of C positive definite "
              "-> C PSD of rank 2, C_ii > 0, C_ij < (C_ii+C_jj)/2: admissible" % (rec["interval"][0][:12], rec["interval"][1][:12], cc["f_text"][:30], k, i, j))
    nreal = {}
    for ci, cc in enumerate(comps):
        if not cc["Q_is_zero"]:
            f = [Fraction(x) for x in cc["f"]]
            nreal[ci] = len(isolate(f))
    check(sum(nreal.values()) == nsol == len(J["real_roots"]) == nadm,
          "(b) every one of the %d solutions is real (exact Sturm counts %s) and admissible" % (nsol, nreal))

    # (c) the model
    md = J["model"]
    spec = dict(md["spec"])
    spec["psi"] = md["psi"]
    F = model_field(spec)
    if spec["type"] == "cyclotomic":
        check(check_psi([Fraction(x) for x in md["psi"]], spec["m"]),
              "(c) psi = %s is the minimal polynomial of 2cos(2pi/%d): y^d psi(y + 1/y) = Phi_%d(y), deg psi = phi(%d)/2"
              % ([str(x) for x in md["psi"]], spec["m"], spec["m"], spec["m"]))
    pts, dist = model_points_dist(spec, F)
    pi = md["labelling"]
    okb = sorted(pi) == list(range(n)) and len(pts) == n
    c2v, v2c = {}, {}
    for i in range(n):
        for j in range(i + 1, n):
            c, v = p[eidx(i, j)], dist(pts[pi[i]], pts[pi[j]])
            if c2v.setdefault(c, v) != v or v2c.setdefault(v, c) != c:
                okb = False
    check(okb and len(c2v) == k, "(c) the stored labelling is a bijection onto the %s and gives exactly the pattern "
                                 "(equal colours <-> equal squared distances, exact in L)" % md["name"])
    inv0 = F.inv(c2v["0"])
    xM = [F.mul(c2v[str(c)], inv0) for c in range(1, k)]
    check(all(xM[i] == tuple(Fraction(x) for x in md["xM"][J["variables"][i]]) for i in range(nv)), "(c) x^M (model squared distances / colour-0 distance) = stored values")
    okT = True
    for q in T0:
        acc = ()
        for e, c in q.items():
            term = F.c(c)
            for i in range(nv):
                for _ in range(e[i]):
                    term = F.mul(term, xM[i])
            acc = F.add(acc, term)
        if acc != ():
            okT = False
    cc = comps[md["component"]]
    fM = F.ev([Fraction(x) for x in cc["f"]], xM[last])
    check(okT and fM == () and not cc["Q_is_zero"],
          "(c) x^M satisfies every element of T0 exactly in L, and f(x^M_%d) = 0 for the component f = %s" % (nv, cc["f_text"]))
    # the Galois action on the model, verified explicitly (cyclotomic models): for every j with
    # gcd(j, m) = 1, sigma_j : y -> c_j is a root of psi in L, and sigma_j(c_i) = c_{ij mod m} for all i.
    # So sigma_j(dist(a, b)) = dist(j*a, j*b): sigma_j maps the model's distances to those of the same
    # model relabelled by a -> j*a (a bijection of Z/m; the centre stays).  These are deg(psi) distinct
    # embeddings, i.e. all of them.
    if spec["type"] == "cyclotomic":
        m = spec["m"]
        cs = [F.c(2), F.r([Fraction(0), Fraction(1)])]
        for j in range(1, m - 1):
            cs.append(F.add(F.mul(cs[1], cs[j]), cs[j - 1], -1))
        psi = [Fraction(x) for x in md["psi"]]
        js = [j for j in range(1, m // 2 + 1) if gcd(j, m) == 1]
        okG = len(js) == len(psi) - 1 and len(set(cs[j] for j in js)) == len(js)
        for j in js:
            okG = okG and F.ev(psi, cs[j]) == ()
            for i in range(m):
                okG = okG and F.ev(list(cs[i]), cs[j]) == cs[(i * j) % m]
        check(okG, "(c) Galois action verified exactly: the %d embeddings sigma_j (y -> c_j, gcd(j,%d) = 1) satisfy "
                   "sigma_j(c_i) = c_{ij mod %d} for all i: each maps the %s onto itself relabelled by a -> j*a"
              % (len(js), m, m, md["name"]))
    # the conclusion
    allin = all(comps[r["component"]] is cc for r in J["real_roots"])
    check(allin and nsol == len(cc["f"]) - 1,
          "(c) all %d solutions lie on this irreducible component: each is sigma(x^M) for an embedding sigma of L, "
          "and sigma maps the %s onto itself (relabelled): every solution is that set up to similarity" % (nsol, md["name"]))

    # SzO comparison (re-verify the stored variable map)
    sz = J.get("szo") or {}
    if sz.get("variable_map") and sz["variable_map"] != "none":
        mp = {}
        for part in sz["variable_map"].split(","):
            a, bq = part.split("<->")
            mp[int(a.strip().split()[1])] = "uvwxyz".index(bq.strip())
        S, tup = szo_param(md["name"])
        FS = Field(S)
        tl = [FS.r(q) for q in tup]
        iv = FS.inv(tl[mp[0]])
        ours = [FS.mul(tl[mp[c]], iv) for c in range(1, k)]
        okS = FS.ev([Fraction(x) for x in cc["f"]], ours[last]) == ()
        for q in T0:
            acc = ()
            for e, c in q.items():
                term = FS.c(c)
                for i in range(nv):
                    for _ in range(e[i]):
                        term = FS.mul(term, ours[i])
                acc = FS.add(acc, term)
            okS = okS and acc == ()
        okS = okS and (len(S) - 1 == nsol if len(S) > 2 else nsol == 1) and (len(S) <= 2 or irreducible(S))
        check(okS, "(e) SzO p. 16 (%s), map %s: their solutions satisfy our triangular system exactly; same number (%d)"
              % (md["name"], sz["variable_map"], nsol))

    # optional: sympy recomputes G0 from the stored subset of minors
    if args.sympy_gb and J.get("subset_J"):
        import sympy
        syms = sympy.symbols(" ".join(J["variables"]))
        polys = []
        for R, S in J["subset_J"]:
            m = nz[(tuple(R), tuple(S))]
            polys.append(sum(sympy.Rational(c.numerator, c.denominator) * sympy.prod([syms[i] ** e[i] for i in range(nv)]) for e, c in m.items()))
        t = time.time()
        Gs = sympy.groebner(polys, *syms, order="grevlex")
        mine = sorted(str(sympy.Poly(sum(sympy.Rational(c.numerator, c.denominator) * sympy.prod([syms[i] ** e[i] for i in range(nv)])
                                         for e, c in g.items()), *syms).monic().as_expr()) for g in G0)
        theirs = sorted(str(sympy.Poly(e, *syms).monic().as_expr()) for e in Gs.exprs)
        check(mine == theirs, "(a') sympy's Groebner basis of the %d stored minors equals G0 (second engine; %.0f s)" % (len(polys), time.time() - t))
    return p, md["name"], nsol


def szo_param(name):
    F1 = lambda *c: [Fraction(x) for x in c]
    if name == "R12+centre":
        return F1(1, -4, 1), [F1(1), F1(3), F1(4), F1(0, 1), F1(2), F1(4, -1)]
    if name == "H13":
        return F1(0, 1), [F1(1), F1(3), F1(4), F1(7), F1(9), F1(12)]
    if name == "R13":
        return F1(1, -21, 70, -84, 45, -11, 1), [F1(1), F1(0, 1), F1(1, -2, 1), F1(0, 4, -4, 1), F1(1, -6, 11, -6, 1), F1(0, 9, -24, 22, -8, 1)]
    raise ValueError(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(HERE, "t1"))
    ap.add_argument("--leaves-list", default=os.path.join(HERE, "..", "P06b", "recert13", "L13_v2.txt"))
    ap.add_argument("--sympy-gb", action="store_true")
    ap.add_argument("--log", default=None)
    args = ap.parse_args()
    logp = args.log or os.path.join(args.dir, "p07_leaves_check.log")

    class Tee(object):
        def __init__(s, f):
            s.f = open(f, "a", encoding="utf-8")

        def write(s, x):
            sys.__stdout__.write(x)
            s.f.write(x)

        def flush(s):
            sys.__stdout__.flush()
            s.f.flush()
    sys.stdout = Tee(logp)
    import platform, zlib
    print("\n" + "=" * 100)
    print("p07_leaves_check.py  (Erdos #132, P07 T1(d): independent check of the leaf certificates)")
    print("  AI-generated (Claude, Anthropic); not reviewed by a human.  %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    print("  python %s on %s; sympy %s" % (sys.version.split()[0], platform.platform(), __import__("sympy").__version__))
    me = os.path.abspath(__file__)
    print("  own content SHA-256 %s" % hashlib.sha256(open(me, "rb").read().replace(b"\r\n", b"\n")).hexdigest())
    T = time.time()
    files = sorted(glob.glob(os.path.join(args.dir, "leaf_*.json")))
    check(len(files) > 0, "leaf certificates found in %s: %d" % (args.dir, len(files)))
    done = []
    for f in files:
        try:
            done.append(check_leaf(f, args))
        except Exception as e:
            check(False, "%s: exception %r" % (os.path.basename(f), e))
    if os.path.exists(args.leaves_list):
        raw = open(args.leaves_list, "rb").read().replace(b"\r\n", b"\n")
        L = [l for l in raw.decode("ascii").split("\n") if l.strip() and not l.startswith("#")]
        print("\nleaves list %s: %d patterns, content SHA-256 %s" % (args.leaves_list, len(L), hashlib.sha256(raw).hexdigest()))
        check(sorted(L) == sorted(p for p, _, _ in done), "the certificates cover exactly the patterns of the leaves list")
    else:
        check(False, "leaves list %s not found" % args.leaves_list)
    bad = [x for x in sys.modules if x.split(".")[0] in ("flint", "p03_core", "p03_cert_check", "p05_engine", "p06_engine", "p07_t1_solve", "p07_util")]
    check(not bad, "no python-flint / engine / solver module was loaded (%s)" % (bad or "none"))
    print("\nSUMMARY: " + "; ".join("%s: %d solution(s), all similar to the %s" % (nm, ns, nm) for _, nm, ns in done))
    print("Total runtime %.0f s" % (time.time() - T))
    if FAILS:
        print("RESULT: FAIL %d check(s) failed: %s" % (len(FAILS), "; ".join(FAILS)[:300]))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
