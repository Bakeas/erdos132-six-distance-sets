# -*- coding: utf-8 -*-
"""
p07_cm_engine.py   (Erdos #132, worker prompt P07, task T3)  --  the Cayley-Menger second path: system + certifier

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
A second, independent way to kill a colour pattern.

 * The system (new formulation).  For every set S of 3 .. n-1 points among 0..n-2, the
   Cayley-Menger determinant of the points S + {base n-1}:
        CM(S + b) = det [[0, 1, ..., 1], [1, D]]   (D = squared distances, colour 0 = 1,
                                                  colour c = x_c),
   plus the same Rabinowitsch polynomial 1 + u*Q as before (Q = the full product or a
   sub-product of the factors x_i, x_i - 1, x_i - x_j).  By the classical identity
   CM(S + b) = (-1)^(|S|+1) det C_S and the principal-rank theorem for symmetric matrices
   (rank C <= 2 iff every principal minor of order >= 3 vanishes; true over any field),
   this system has exactly the same complex solutions as the 3x3-minor system [PROVED-HERE in P05].
   This file computes CM(S + b) as (-1)^(|S|+1) det C_S (fraction-free elimination);
   the checker p07_cm_check.py builds it from the bordered matrix by Laplace expansion, so
   every accepted certificate also confirms the identity for the generators it uses.
 * The certifier (new engine, own code; no p03/p05/p06 code): Buchberger's algorithm with the
   Gebauer-Moeller update, degrevlex.  First modulo p = 2^61 - 1 with a trace (which pair and
   which reduction steps made each basis element); if 1 appears, the ancestors of the constant
   are replayed exactly over Q, recording every new element as a chain step
        B * E_t = sum P * (generator or earlier E),
   the format of all our chain certificates.  The replay is only a way to FIND the
   certificate; the checker verifies it from scratch.
 * The Rabinowitsch sub-product is chosen modulo p (own search): none, then each single factor,
   then the full product; the chosen system is confirmed modulo a second prime (2^62 - 57).
 * Known limit (measured in the sandbox): for some hard level-6 targets the Groebner basis of the
   CM ideal over Q has huge coefficients (intermediate elements with > 300,000-bit numbers), so the
   exact replay does not finish within any practical cap; such targets get only the mod-p verdict.

Everything exact; floating point is used only for timing.
"""

import sys, os, time, json, heapq, itertools
from math import comb

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

P1 = (1 << 61) - 1
P2 = (1 << 62) - 57


class Cap(Exception):
    pass


def eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def shape(p):
    n = 2
    while comb(n, 2) < len(p):
        n += 1
    assert comb(n, 2) == len(p) and n >= 4
    k = max(int(c) for c in p) + 1
    return n, k


def ctx_for(k, field, prime=None):
    import flint
    names = tuple("x%d" % c for c in range(1, k)) + ("u",)
    if field == "Q":
        return flint.fmpq_mpoly_ctx.get(names, ordering="degrevlex")
    return flint.nmod_mpoly_ctx.get(names, ordering="degrevlex", modulus=prime)


def _det(M, ctx):
    """Determinant by fraction-free (Bareiss) elimination, exact; entries are ctx polynomials
    over Q (Bareiss divisions are exact)."""
    n = len(M)
    A = [row[:] for row in M]
    sign = 1
    prev = ctx.from_dict({(0,) * ctx.nvars(): 1})
    for kk in range(n - 1):
        if A[kk][kk].is_zero():
            sw = next((r for r in range(kk + 1, n) if not A[r][kk].is_zero()), None)
            if sw is None:
                return ctx.from_dict({})
            A[kk], A[sw] = A[sw], A[kk]
            sign = -sign
        for i in range(kk + 1, n):
            for j in range(kk + 1, n):
                num = A[i][j] * A[kk][kk] - A[i][kk] * A[kk][j]
                A[i][j] = num / prev if not prev.is_one() else num
            A[i][kk] = ctx.from_dict({})
        prev = A[kk][kk]
    return A[n - 1][n - 1] if sign > 0 else -A[n - 1][n - 1]


def cm_generators(p):
    """[(S, polynomial over Q)] for all S of size 3..n-1 in 0..n-2 (lexicographic by size, then S)."""
    n, k = shape(p)
    ctx = ctx_for(k, "Q")
    g = ctx.gens()
    one = ctx.from_dict({(0,) * ctx.nvars(): 1})
    d = [one] + list(g[:k - 1])
    b = n - 1
    dd = lambda i, j: d[int(p[eidx(i, j)])]
    C = [[(2 * dd(i, b) if i == j else dd(i, b) + dd(j, b) - dd(i, j)) for j in range(b)] for i in range(b)]
    out = []
    for s in range(3, n):
        for S in itertools.combinations(range(b), s):
            M = [[C[i][j] for j in S] for i in S]
            det = _det(M, ctx)
            out.append((list(S), det if (s + 1) % 2 == 0 else -det))
    return ctx, out


def factor_poly(f, xs):
    if f[0] == "x":
        return xs[f[1] - 1]
    if f[0] == "x1":
        return xs[f[1] - 1] - 1
    return xs[f[1] - 1] - xs[f[2] - 1]


def all_factors(k):
    F = [["x", i] for i in range(1, k)] + [["x1", i] for i in range(1, k)]
    F += [["xx", i, j] for i in range(1, k) for j in range(i + 1, k)]
    return F


def rab_poly(ctx, k, factors):
    """factors None = full product ("RAB")."""
    g = ctx.gens()
    xs, u = list(g[:k - 1]), g[k - 1]
    Q = ctx.from_dict({(0,) * ctx.nvars(): 1})
    for f in (all_factors(k) if factors is None else factors):
        Q = Q * factor_poly(f, xs)
    return 1 + u * Q


# ============================================================================== Buchberger (own)
def _lcm(a, b):
    return tuple(max(x, y) for x, y in zip(a, b))


def _div(a, b):
    return all(x <= y for x, y in zip(b, a))          # b divides a


def _coprime(a, b):
    return all(x == 0 or y == 0 for x, y in zip(a, b))


def _key(e):
    return (sum(e), tuple(-x for x in reversed(e)))   # degrevlex: larger key = larger monomial


class Buch(object):
    """Buchberger with the Gebauer-Moeller update, normal selection strategy.
    trace=True records, for every new basis element, the pair and the reduction operations."""

    def __init__(self, ctx, polys, deadline, trace=False, max_basis=4000, tail=True):
        self.tail = tail
        self.ctx = ctx
        self.deadline = deadline
        self.trace = trace
        self.G = []            # polynomials
        self.LM = []
        self.origin = []       # ("in", i) or ("pair", i, j, ops)
        self.active = []
        self.B = []            # heap of (key(lcm), i, j)
        self.max_basis = max_basis
        self.result = None
        self.const_index = None
        for i, f in enumerate(polys):
            if f.is_zero():
                continue
            self._add(f, ("in", i))
            if self.result:
                break

    def _add(self, h, origin):
        idx = len(self.G)
        self.G.append(h)
        self.LM.append(h.monomial(0))
        self.origin.append(origin)
        if h.is_constant():
            self.result = "one"
            self.const_index = idx
            return
        self._update(idx)

    def _update(self, h):
        LMh = self.LM[h]
        C = list(self.active)
        D = []
        pairs = [(g, _lcm(LMh, self.LM[g])) for g in C]
        for a, (g1, l1) in enumerate(pairs):
            if _coprime(LMh, self.LM[g1]):
                D.append((g1, l1))
                continue
            redundant = False
            for b, (g2, l2) in enumerate(pairs):
                if b != a and _div(l1, l2) and (l2 != l1 or b < a):
                    redundant = True
                    break
            if not redundant:
                D.append((g1, l1))
        E = [(g, l) for g, l in D if not _coprime(LMh, self.LM[g])]
        newB = []
        for (kk, i, j) in self.B:
            lij = _lcm(self.LM[i], self.LM[j])
            if _div(lij, LMh) and _lcm(self.LM[i], LMh) != lij and _lcm(LMh, self.LM[j]) != lij:
                continue
            newB.append((kk, i, j))
        for g, l in E:
            newB.append((_key(l), g, h))
        heapq.heapify(newB)
        self.B = newB
        self.active = [g for g in self.active if not _div(self.LM[g], LMh)] + [h]

    def spoly(self, i, j):
        ctx = self.ctx
        L = _lcm(self.LM[i], self.LM[j])
        a = tuple(x - y for x, y in zip(L, self.LM[i]))
        b = tuple(x - y for x, y in zip(L, self.LM[j]))
        ci, cj = self.G[i].coefficient(0), self.G[j].coefficient(0)
        mi = ctx.from_dict({a: 1 / ci if self._isQ() else pow(int(ci), -1, self._p())})
        mj = ctx.from_dict({b: 1 / cj if self._isQ() else pow(int(cj), -1, self._p())})
        return mi * self.G[i] - mj * self.G[j], (a, mi), (b, mj)

    def _isQ(self):
        return not hasattr(self.ctx, "modulus")

    def _p(self):
        return self.ctx.modulus()

    def reduce(self, h, ops=None):
        """Full reduction by the active basis; ops (if a list) records (g, monomial, coefficient)."""
        ctx = self.ctx
        Q = self._isQ()
        out = ctx.from_dict({})
        steps = 0
        while not h.is_zero():
            m = h.monomial(0)
            for g in self.active:
                Lg = self.LM[g]
                if _div(m, Lg):
                    mono = tuple(x - y for x, y in zip(m, Lg))
                    c = h.coefficient(0) / self.G[g].coefficient(0) if Q else (int(h.coefficient(0)) * pow(int(self.G[g].coefficient(0)), -1, self._p())) % self._p()
                    t = ctx.from_dict({mono: c})
                    h = h - t * self.G[g]
                    if ops is not None:
                        ops.append((g, mono))
                    break
            else:
                if not self.tail:
                    return h
                c = h.coefficient(0)
                lead = ctx.from_dict({m: c})
                out = out + lead
                h = h - lead
            steps += 1
            if steps % 64 == 0 and time.perf_counter() > self.deadline:
                raise Cap("time")
        return out

    def run(self):
        while self.result is None:
            if time.perf_counter() > self.deadline:
                raise Cap("time")
            if not self.B:
                self.result = "complete"
                break
            kk, i, j = heapq.heappop(self.B)
            s, _, _ = self.spoly(i, j)
            ops = [] if self.trace else None
            h = self.reduce(s, ops)
            if not h.is_zero():
                if len(self.G) >= self.max_basis:
                    raise Cap("basis size")
                self._add(h, ("pair", i, j, ops))
        return self.result


def modp_status(gens_polys_Q, k, deadline, prime=P1, tail=True):
    """Convert to GF(p) and run Buchberger: 'one', 'complete' (no constant) or raises Cap."""
    ctx = ctx_for(k, "p", prime)
    polys = []
    for f in gens_polys_Q:
        dct = {}
        for e, c in f.to_dict().items():
            num, den = int(c.p), int(c.q)
            dct[e] = (num * pow(den, -1, prime)) % prime
        polys.append(ctx.from_dict(dct))
    B = Buch(ctx, polys, deadline, trace=True, tail=tail)
    return B.run(), B


# ============================================================================== replay over Q -> chain certificate
def replay_certificate(pattern, gens_desc, gens_Q, Bp, deadline):
    """Replay the ancestors of the constant found modulo p over Q, recording chain steps.
    Returns the certificate dict, or raises Cap / RuntimeError on a mismatch."""
    import flint
    ctxQ = gens_Q[0].context() if gens_Q else None
    # ancestors of the constant
    need = set()
    st = [Bp.const_index]
    while st:
        t = st.pop()
        if t in need:
            continue
        need.add(t)
        o = Bp.origin[t]
        if o[0] == "pair":
            st += [o[1], o[2]] + [g for g, _ in o[3]]
    order = sorted(need)
    E = {}                 # basis index -> (polynomial over Q, ref)
    steps = []
    for t in order:
        if time.perf_counter() > deadline:
            raise Cap("time")
        o = Bp.origin[t]
        if o[0] == "in":
            E[t] = (gens_Q[o[1]], ["f", o[1]])
            continue
        _, i, j, ops = o
        gi, gj = E[i][0], E[j][0]
        L = _lcm(Bp.LM[i], Bp.LM[j])
        if gi.monomial(0) != Bp.LM[i] or gj.monomial(0) != Bp.LM[j]:
            raise RuntimeError("leading monomial mismatch (unlucky prime)")
        a = tuple(x - y for x, y in zip(L, Bp.LM[i]))
        b = tuple(x - y for x, y in zip(L, Bp.LM[j]))
        ci, cj = gi.coefficient(0), gj.coefficient(0)
        mult = {}                                            # basis index -> multiplier over Q
        mult[i] = ctxQ.from_dict({a: 1 / ci})
        mult[j] = mult.get(j, ctxQ.from_dict({})) - ctxQ.from_dict({b: 1 / cj})
        h = mult[i] * gi - ctxQ.from_dict({b: 1 / cj}) * gj
        for oi, (g, mono) in enumerate(ops):
            if oi % 32 == 0 and time.perf_counter() > deadline:
                raise Cap("time")
            pg = E[g][0]
            target = tuple(x + y for x, y in zip(mono, pg.monomial(0)))
            c = h[target]
            if c == 0:
                continue
            tt = ctxQ.from_dict({mono: c / pg.coefficient(0)})
            h = h - tt * pg
            mult[g] = mult.get(g, ctxQ.from_dict({})) - tt
        if h.is_zero():
            raise RuntimeError("replay gave 0 (unlucky prime)")
        if h.monomial(0) != Bp.LM[t]:
            raise RuntimeError("leading monomial mismatch in the replay (unlucky prime)")
        # integer step: B * hp = sum P * ref, hp = primitive integer h (all big numbers stay fmpz)
        den = flint.fmpz(1)
        for g, m in mult.items():
            for c in m.coeffs():
                den = den.lcm(c.q)
        hd = h.to_dict()
        hden = flint.fmpz(1)
        for c in hd.values():
            hden = hden.lcm(c.q)
        hint = {e: c.p * (hden // c.q) for e, c in hd.items()}
        cont = flint.fmpz(0)
        for v in hint.values():
            cont = cont.gcd(v)
        if hint[h.monomial(0)] < 0:
            cont = -cont
        hp = {e: v // cont for e, v in hint.items()}           # primitive, positive leading coefficient
        # h = (cont / hden) * hp  ->  den * h = (den * cont / hden) * hp
        Bn, r = divmod(den * cont, hden)
        if r != 0:
            raise RuntimeError("non-integral step divisor (cannot happen)")
        terms = []
        for g in sorted(mult):
            m = mult[g]
            if m.is_zero():
                continue
            P = [[[int(x) for x in e], str(c.p * (den // c.q))] for e, c in m.to_dict().items()]
            terms.append([E[g][1], P])
        steps.append(["L", str(Bn), terms])
        hpQ = ctxQ.from_dict({e: v for e, v in hp.items()})
        E[t] = (hpQ, ["e", len(steps) - 1])
    if not steps:
        raise RuntimeError("the constant is an input polynomial")
    last = E[Bp.const_index][0]
    if not last.is_constant() or last.is_zero():
        raise RuntimeError("replay did not end in a constant")
    return steps


def _gcd(a, b):
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def certify(pattern, cap=60.0, factor_cap=3.0, log=None):
    """Find a CM certificate.  Returns a dict with status in
       'cert'          a certificate was found (it is judged later by p07_cm_check.py);
       'modp_complete' complete basis WITHOUT a constant for the full Rabinowitsch product modulo
                       BOTH primes (for a target that our first path killed this is a RED FLAG);
       'prime_split'   the two primes disagree about the full product (reported);
       'cap'           the budget was used up (the mod-p verdict found so far is reported);
       'fail'          replay mismatch on both primes;
    plus timings and the mod-p verdicts ('modp_trials', 'modp_p1', 'modp_p2').
    Mod p is only a guide: no decision of the project rests on it."""
    t0 = time.perf_counter()
    end = t0 + cap
    n, k = shape(pattern)
    ctxQ, cms = cm_generators(pattern)
    out = {"pattern": pattern, "n": n, "colours": k, "n_cm": len(cms), "t_build": time.perf_counter() - t0}
    # Rabinowitsch choices (mod p, short caps): none, each single factor, then the full product.
    # Every choice with 1 in the ideal mod p gets an exact replay over Q with a time slice
    # (a third of the remaining budget, at least 10 s; the full product, tried last, gets all that is
    # left); if that replay is too slow, the search goes on with the next choice.
    F = all_factors(k)
    choices = [[]] + [[f] for f in F] + [None]
    tried = []
    found = None
    first_one = None
    replay_caps = []
    steps = None
    for ch in choices:
        if time.perf_counter() > end:
            break
        polys = [q for _, q in cms] + ([] if ch == [] else [rab_poly(ctxQ, k, ch)])
        dl = min(end, time.perf_counter() + (factor_cap if ch is not None else max(factor_cap, 0.5 * (end - time.perf_counter()))))
        try:
            st, Bp = modp_status(polys, k, dl)
        except Cap:
            st, Bp = "cap", None
        tried.append([("RAB" if ch is None else ch), st])
        if st != "one":
            continue
        if first_one is None:
            first_one = ch
            try:
                st2, _ = modp_status(polys, k, time.perf_counter() + max(5.0, min(30.0, end - time.perf_counter())), P2)
            except Cap:
                st2 = "cap"
            out["modp_p1"] = "1 in the ideal (factors %s)" % ("RAB" if ch is None else ch,)
            out["modp_p2"] = "1 in the ideal" if st2 == "one" else st2
        gens_desc = [["CM", S] for S, _ in cms] + ([] if ch == [] else [["RAB"] if ch is None else ["RABQ", ch]])
        slice_end = end if ch is None else min(end, time.perf_counter() + max(10.0, (end - time.perf_counter()) / 3.0))
        try:
            steps = replay_certificate(pattern, gens_desc, polys, Bp, slice_end)
        except Cap:
            replay_caps.append("RAB" if ch is None else ch)
            continue
        except RuntimeError as e:
            try:
                st2b, Bp2 = modp_status(polys, k, slice_end, P2)
                steps = replay_certificate(pattern, gens_desc, polys, Bp2, slice_end) if st2b == "one" else None
            except (RuntimeError, Cap):
                steps = None
            if steps is None:
                replay_caps.append(("RAB" if ch is None else ch, "replay mismatch: %s" % e))
                continue
        found = (ch, polys, Bp, gens_desc)
        break
    out["modp_trials"] = tried[:6] + ([["...", "%d more" % (len(tried) - 6)]] if len(tried) > 6 else [])
    out["n_modp_trials"] = len(tried)
    out["replay_too_slow_for"] = replay_caps
    out["t_modp"] = time.perf_counter() - t0
    if found is None:
        if first_one is not None:
            out["factors"] = "RAB" if first_one is None else first_one
            out["status"] = "cap"
            out["why"] = "1 in the ideal mod p, but the exact replay over Q did not finish within the cap"
            out["t"] = time.perf_counter() - t0
            return out
        last = tried[-1][1] if tried and tried[-1][0] == "RAB" else "not reached"
        out["modp_p1"] = "full product: %s" % last
        if last == "complete":
            # confirm with a second prime before anything is called a red flag
            polys = [q for _, q in cms] + [rab_poly(ctxQ, k, None)]
            try:
                st2, _ = modp_status(polys, k, time.perf_counter() + max(10.0, end - time.perf_counter()), P2)
            except Cap:
                st2 = "cap"
            out["modp_p2"] = "full product: %s" % st2
            out["status"] = "modp_complete" if st2 == "complete" else ("prime_split" if st2 == "one" else "cap")
        else:
            out["status"] = "cap"
        out["t"] = time.perf_counter() - t0
        return out
    ch, polys, Bp, gens_desc = found
    out["factors"] = "RAB" if ch is None else ch
    out["modp_steps"] = len(Bp.G)
    cert = {"pattern": pattern, "format": "cm-chain", "gens": gens_desc, "steps": steps}
    out["status"] = "cert"
    out["cert"] = json.dumps(cert, separators=(",", ":"))
    out["cert_steps"] = len(steps)
    out["t"] = time.perf_counter() - t0
    return out
