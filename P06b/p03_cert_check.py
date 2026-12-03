# -*- coding: utf-8 -*-
"""
p03_cert_check.py  --  independent checker for Nullstellensatz kill certificates

AI-generated (Claude, Anthropic), 26 Nov 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
Two certificate formats are accepted.

(1) "cof" (expanded Nullstellensatz form).  Polynomials c_k and a
nonzero integer D such that

        sum_k  c_k * f_k  =  D          (an identity of polynomials)

where every f_k is one of the equations of Szollosi-Ostergard Prop. 12
(EJC 27(1) 2020 #P1.23, p. 13), d = 2:
   - a 3x3 minor of C, C[i][j] = x(i,n-1)+x(j,n-1)-x(i,j), C[i][i] = 2x(i,n-1),
     (colour 0 normalised to 1, colours 1..k-1 are x1..x_{k-1}), or
   - the Rabinowitsch polynomial 1 + u * prod x_i(x_i-1) * prod_{i<j}(x_i-x_j)
     ("RAB"), or 1 + u*Q where Q is a product of some of these factors
     ("RABQ").  Either is enough: at a genuine solution every factor is
     nonzero, so u = -1/Q(x) would make all listed polynomials vanish.
If the system had a complex solution, the left side would vanish there and
the right side would be D != 0: impossible.  So the pattern is killed.

(2) "chain" (the same proof, not multiplied out).  A list of steps; step t
defines a polynomial E[t] as an explicit integer combination of input
equations and earlier E's (B*E[t] = A*(mi*E[i] - mj*E[j]) - sum Q_l*E[l]).
Every E[t] is then in the ideal, and the last one is a nonzero constant.
Expanding the chain gives a certificate of form (1), usually a much larger one.

This file REBUILDS every f_k from the pattern by itself (it does not trust
the polynomials of the program that found the certificate), multiplies
everything out with exact Python integers, and compares with D.
It does not import python-flint, sympy or p03_core.

Monomials are packed into one Python integer (exponent of variable v times
BASE**v).  This is exact because the code first checks that every exponent
that can occur is < BASE.

Usage (standalone):
    python p03_cert_check.py certs_file.jsonl.gz
prints one line per certificate and, at the end, the number verified and
the SHA-256 of the sorted list of verified patterns.
"""

import sys, json, gzip, hashlib, itertools, time
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)     # certificates can contain integers with > 4300 digits

BASE_BITS = 24
BASE = 1 << BASE_BITS


def _n_from_len(L):
    n = 1
    while n * (n - 1) // 2 < L:
        n += 1
    if n * (n - 1) // 2 != L:
        raise ValueError("pattern length is not a binomial C(n,2)")
    return n


def _eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


# --- tiny polynomial arithmetic: dict {packed monomial: int coefficient} ---

def _padd(a, b, sign=1):
    r = dict(a)
    for m, c in b.items():
        v = r.get(m, 0) + sign * c
        if v:
            r[m] = v
        elif m in r:
            del r[m]
    return r


def _pmul(a, b):
    r = {}
    for ma, ca in a.items():
        for mb, cb in b.items():
            m = ma + mb
            v = r.get(m, 0) + ca * cb
            if v:
                r[m] = v
            else:
                r.pop(m, None)
    return r


def _pscale(a, s):
    return {m: c * s for m, c in a.items()} if s else {}


def _maxexp(p, nv):
    """Largest single exponent appearing in p (unpacking the monomials)."""
    mx = 0
    for m in p:
        for v in range(nv):
            e = (m >> (BASE_BITS * v)) & (BASE - 1)
            if e > mx:
                mx = e
    return mx


def _build_matrix(vec, n, nv):
    """C as a matrix of polynomials (own construction, no shared code)."""
    def x(colour):
        if colour == 0:
            return {0: 1}
        return {1 << (BASE_BITS * (colour - 1)): 1}
    b = n - 1
    m = n - 1
    C = []
    for i in range(m):
        row = []
        for j in range(m):
            if i == j:
                row.append(_pscale(x(vec[_eidx(i, b)]), 2))
            else:
                p = _padd(x(vec[_eidx(i, b)]), x(vec[_eidx(j, b)]))
                p = _padd(p, x(vec[_eidx(i, j)]), -1)
                row.append(p)
        C.append(row)
    return C


def _det3(a):
    t1 = _pmul(a[0][0], _padd(_pmul(a[1][1], a[2][2]), _pmul(a[1][2], a[2][1]), -1))
    t2 = _pmul(a[0][1], _padd(_pmul(a[1][0], a[2][2]), _pmul(a[1][2], a[2][0]), -1))
    t3 = _pmul(a[0][2], _padd(_pmul(a[1][0], a[2][1]), _pmul(a[1][1], a[2][0]), -1))
    return _padd(_padd(t1, t2, -1), t3)


def _rabinowitsch(k):
    """1 + u * prod_{i=1}^{k-1} x_i (x_i - 1) * prod_{1<=i<j<=k-1} (x_i - x_j)."""
    def var(i):            # x_i for i = 1..k-1 ; u is variable index k-1
        return {1 << (BASE_BITS * (i - 1)): 1}
    P = {0: 1}
    for i in range(1, k):
        P = _pmul(P, var(i))
        P = _pmul(P, _padd(var(i), {0: 1}, -1))
    for i in range(1, k):
        for j in range(i + 1, k):
            P = _pmul(P, _padd(var(i), var(j), -1))
    U = {1 << (BASE_BITS * (k - 1)): 1}
    return _padd({0: 1}, _pmul(U, P))


def _rabinowitsch_q(k, factors):
    """1 + u * Q where Q is a product of forbidden linear forms:
    ["x", i] = x_i, ["x1", i] = x_i - 1, ["xx", i, j] = x_i - x_j (1 <= i < j <= k-1).
    Every such factor is nonzero at any genuine configuration (squared
    distances nonzero and pairwise distinct, colour 0 normalised to 1), so if
    the original system had a solution, u = -1/Q(x) would solve this one."""
    def var(i):
        return {1 << (BASE_BITS * (i - 1)): 1}
    Q = {0: 1}
    for f in factors:
        if f[0] == "x" and len(f) == 2 and 1 <= f[1] <= k - 1:
            lin = var(f[1])
        elif f[0] == "x1" and len(f) == 2 and 1 <= f[1] <= k - 1:
            lin = _padd(var(f[1]), {0: 1}, -1)
        elif f[0] == "xx" and len(f) == 3 and 1 <= f[1] < f[2] <= k - 1:
            lin = _padd(var(f[1]), var(f[2]), -1)
        else:
            raise ValueError("factor %r is not a forbidden linear form" % (f,))
        Q = _pmul(Q, lin)
    U = {1 << (BASE_BITS * (k - 1)): 1}
    return _padd({0: 1}, _pmul(U, Q))


def verify_certificate_obj(obj):
    """Safe wrapper: any malformed input gives (False, reason)."""
    try:
        return _verify_certificate_obj(obj)
    except Exception as e:
        return False, "malformed certificate: %r" % (e,)


def _verify_certificate_obj(obj):
    """Return (True, info) if the certificate is valid, else (False, reason)."""
    s = obj["pattern"]
    if not s or any(ch not in "012345" for ch in s):
        return False, "bad pattern string"
    vec = [int(ch) for ch in s]
    n = _n_from_len(len(vec))
    if n < 4:
        return False, "n < 4"
    k = max(vec) + 1
    if sorted(set(vec)) != list(range(k)):
        return False, "colours are not 0..k-1"
    nv = k                      # x1..x_{k-1} and u
    D = int(obj["D"])
    if D == 0:
        return False, "D = 0"
    C = _build_matrix(vec, n, nv)
    nrab = sum(1 for entry in obj["cof"] if entry[0][0] in ("RAB", "RABQ"))
    if nrab > 1:
        # two different conditions on the same auxiliary variable u would be unsound
        return False, "more than one Rabinowitsch polynomial"
    total = {}
    used = set()
    for entry in obj["cof"]:
        desc, terms = entry
        if desc[0] == "RAB":
            f = _rabinowitsch(k)
            key = ("RAB",)
        elif desc[0] == "RABQ":
            try:
                f = _rabinowitsch_q(k, desc[1])
            except ValueError as e:
                return False, str(e)
            key = ("RABQ", tuple(tuple(x) for x in desc[1]))
        elif desc[0] == "M":
            R, S = tuple(desc[1]), tuple(desc[2])
            for T in (R, S):
                if len(T) != 3 or not all(0 <= t < n - 1 for t in T) or not (T[0] < T[1] < T[2]):
                    return False, "bad minor index set %r" % (T,)
            f = _det3([[C[r][c] for c in S] for r in R])
            key = ("M", R, S)
        else:
            return False, "unknown generator %r" % (desc,)
        if key in used:
            return False, "generator listed twice"
        used.add(key)
        cof = {}
        maxe_c = 0
        for mon, cstr in terms:
            if len(mon) != nv or any((not isinstance(e, int)) or e < 0 for e in mon):
                return False, "bad monomial"
            if max(mon) >= BASE // 2:
                return False, "exponent too large for packing"
            pm = 0
            for v, e in enumerate(mon):
                pm |= e << (BASE_BITS * v)
            if pm in cof:
                return False, "monomial repeated"
            c = int(cstr)
            if c == 0:
                return False, "zero coefficient stored"
            cof[pm] = c
            maxe_c = max(maxe_c, max(mon) if mon else 0)
        if maxe_c + _maxexp(f, nv) >= BASE // 2:
            return False, "exponents too large for packing"
        total = _padd(total, _pmul(cof, f))
    if total == {0: D}:
        return True, "ok: sum c_k f_k = D = %d (%d generators used)" % (D, len(used))
    return False, "identity fails (%d terms left)" % len(total)


def _poly_from_json(terms, nv):
    """[[exponents], "int"] list -> packed dict.  Checks the exponent bound."""
    out = {}
    for mon, cstr in terms:
        if len(mon) != nv or any((not isinstance(e, int)) or e < 0 for e in mon):
            raise ValueError("bad monomial")
        if max(mon) >= BASE // 4:
            raise ValueError("exponent too large for packing")
        pm = 0
        for v, e in enumerate(mon):
            pm |= e << (BASE_BITS * v)
        if pm in out:
            raise ValueError("monomial repeated")
        c = int(cstr)
        if c == 0:
            raise ValueError("zero coefficient stored")
        out[pm] = c
    return out


def _check_exps(p, nv):
    if p and _maxexp(p, nv) >= BASE // 4:
        raise ValueError("exponent too large for packing")


def verify_chain_obj(obj):
    """Safe wrapper: any malformed input gives (False, reason)."""
    try:
        return _verify_chain_obj(obj)
    except Exception as e:
        return False, "malformed certificate: %r" % (e,)


def _verify_chain_obj(obj):
    """Chain (straight-line) certificate.  obj["gens"] lists the input
    equations used (rebuilt here from the pattern).  Each step
         ["L", B, [[ref, P], ...]]       with ref = ["f", k] or ["e", m]
    defines a new element  E[t] = (sum P * ref) / B ,  where the division by
    the integer B != 0 must be exact and every ["e", m] has m < t.
    Then every E[t] lies in the ideal generated by the inputs.  The LAST step
    must give a nonzero constant, so 1 is in the ideal: the pattern is killed."""
    s = obj["pattern"]
    if not s or any(ch not in "012345" for ch in s):
        return False, "bad pattern string"
    vec = [int(ch) for ch in s]
    n = _n_from_len(len(vec))
    if n < 4:
        return False, "n < 4"
    k = max(vec) + 1
    if sorted(set(vec)) != list(range(k)):
        return False, "colours are not 0..k-1"
    nv = k
    C = _build_matrix(vec, n, nv)
    gens = []
    nrab = 0
    seen = set()
    for desc in obj["gens"]:
        if desc[0] == "RAB":
            nrab += 1
            gens.append(_rabinowitsch(k)); key = ("RAB",)
        elif desc[0] == "RABQ":
            nrab += 1
            try:
                gens.append(_rabinowitsch_q(k, desc[1]))
            except ValueError as e:
                return False, str(e)
            key = ("RABQ", tuple(tuple(x) for x in desc[1]))
        elif desc[0] == "M":
            R, S = tuple(desc[1]), tuple(desc[2])
            for T in (R, S):
                if len(T) != 3 or not all(0 <= t < n - 1 for t in T) or not (T[0] < T[1] < T[2]):
                    return False, "bad minor index set %r" % (T,)
            gens.append(_det3([[C[r][c] for c in S] for r in R])); key = ("M", R, S)
        else:
            return False, "unknown generator %r" % (desc,)
        if key in seen:
            return False, "generator listed twice"
        seen.add(key)
    if nrab > 1:
        return False, "more than one Rabinowitsch polynomial"
    steps = obj["steps"]
    if not steps:
        return False, "no steps"
    E = []
    for t, st in enumerate(steps):
        if st[0] != "L" or len(st) != 3:
            return False, "unknown step type in step %d" % t
        Bc = int(st[1])
        if Bc == 0:
            return False, "B = 0 in step %d" % t
        num = {}
        for ref, terms in st[2]:
            if ref[0] == "f" and 0 <= ref[1] < len(gens):
                base = gens[ref[1]]
            elif ref[0] == "e" and 0 <= ref[1] < t:
                base = E[ref[1]]
            else:
                return False, "bad reference %r in step %d" % (ref, t)
            P = _poly_from_json(terms, nv)
            if _maxexp(P, nv) + _maxexp(base, nv) >= BASE // 4:
                return False, "exponents too large for packing"
            num = _padd(num, _pmul(P, base))
        if t == len(steps) - 1:
            if len(num) == 1 and 0 in num and num[0] != 0:
                return True, "ok: chain of %d steps ends in a nonzero constant" % len(steps)
            return False, "last step is not a nonzero constant (%d terms)" % len(num)
        et = {}
        for m, c in num.items():
            if c % Bc:
                return False, "inexact division in step %d" % t
            et[m] = c // Bc
        E.append(et)
    return False, "unreachable"


def verify_certificate_text(txt):
    try:
        obj = json.loads(txt)
        if obj.get("format") == "chain":
            return verify_chain_obj(obj)
        return verify_certificate_obj(obj)
    except Exception as e:
        return False, "exception: %r" % (e,)


def main(argv):
    if len(argv) < 2:
        print("usage: python p03_cert_check.py CERTFILE(.jsonl or .jsonl.gz)")
        return 2
    path = argv[1]
    op = gzip.open if path.endswith(".gz") else open
    good, bad = [], []
    t0 = time.time()
    with op(path, "rt", encoding="ascii") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            ok, msg = (verify_chain_obj(obj) if obj.get("format") == "chain" else verify_certificate_obj(obj))
            (good if ok else bad).append(obj["pattern"])
            if not ok:
                print("FAILED", obj["pattern"], msg)
    good.sort()
    h = hashlib.sha256(("\n".join(good) + "\n").encode("ascii")).hexdigest()
    print("verified certificates:", len(good), " failed:", len(bad), " time %.1f s" % (time.time() - t0))
    print("SHA-256 of sorted verified pattern list:", h)
    print("RESULT: PASS" if not bad else "RESULT: FAIL %d certificates failed" % len(bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
