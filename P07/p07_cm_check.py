# -*- coding: utf-8 -*-
"""
p07_cm_check.py   (Erdos #132, worker prompt P07, task T3)  --  checker for Cayley-Menger certificates

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
A certificate in the Cayley-Menger ("cm-chain") formulation proves that a colour pattern has no
complex solution.  This program checks it with its OWN code, standard library only:

  generators  ["CM", S]  : the Cayley-Menger determinant of the points S + {n-1}, i.e.
                           det [[0, 1, ..., 1], [1, D]] with D the squared distances (colour 0 = 1,
                           colour c = x_c), computed here by Laplace expansion of the bordered
                           matrix (memoised over column sets).  S: 3 .. n-1 increasing indices
                           in 0..n-2.
              ["RAB"], ["RABQ", F] : 1 + u * Q (full product, or the listed factors x_i, x_i - 1,
                           x_i - x_j with i < j).  At most one.
  steps       ["L", B, [[ref, P], ...]] : B * E_t = sum P * ref, ref = ["f", i] or ["e", j], j < t;
                           B nonzero and dividing exactly; the last E_t a nonzero constant.

Why the generators are necessary conditions: for a planar realisation the CM determinant of 4 or
more points vanishes (their Gram matrix has rank <= 2), colour 0 can be scaled to 1 (all CM
determinants are homogeneous), and every Rabinowitsch factor is nonzero, so u = -1/Q exists.
So a valid certificate shows the pattern has no planar (indeed no complex) realisation.

Arithmetic: plain Python dictionaries {exponent tuple: int}.  It shares no code with
p03_cert_check.py, p03_core.py, the engines, p07_check2.py or p07_cm_engine.py.

    python p07_cm_check.py FILE.jsonl.gz [...]      one line per certificate, then a summary
Last line: RESULT: PASS (all accepted) or RESULT: FAIL <n> rejected.
"""

import sys, os, json, zlib, hashlib, time, itertools
from math import comb

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

EXP_LIMIT = 1 << 22


class Bad(Exception):
    pass


def p_add(a, b, s=1):
    r = dict(a)
    for e, c in b.items():
        v = r.get(e, 0) + s * c
        if v:
            r[e] = v
        else:
            r.pop(e, None)
    return r


def p_mul(a, b):
    if len(a) > len(b):
        a, b = b, a
    r = {}
    for e1, c1 in a.items():
        for e2, c2 in b.items():
            e = tuple(x + y for x, y in zip(e1, e2))
            v = r.get(e, 0) + c1 * c2
            if v:
                r[e] = v
            else:
                del r[e]
    return r


def parse(terms, nv):
    if not isinstance(terms, list):
        raise Bad("bad polynomial")
    out = {}
    for t in terms:
        if not (isinstance(t, list) and len(t) == 2 and isinstance(t[0], list) and isinstance(t[1], str)):
            raise Bad("bad term")
        if len(t[0]) != nv or any(type(a) is not int or a < 0 or a >= EXP_LIMIT for a in t[0]):
            raise Bad("bad exponent vector")
        e = tuple(t[0])
        if e in out:
            raise Bad("repeated monomial")
        try:
            c = int(t[1])
        except ValueError:
            raise Bad("bad coefficient")
        if c:
            out[e] = c
    return out


class Pattern(object):
    def __init__(self, p):
        if not isinstance(p, str) or not p or any(ch not in "012345" for ch in p):
            raise Bad("bad pattern string")
        n = 2
        while comb(n, 2) < len(p):
            n += 1
        if comb(n, 2) != len(p) or n < 4:
            raise Bad("bad pattern length")
        k = max(int(ch) for ch in p) + 1
        if set(p) != set(str(c) for c in range(k)):
            raise Bad("colours are not 0..k-1")
        self.p, self.n, self.k, self.nv = p, n, k, k

    def var(self, i):                      # i = 1..k-1 -> x_i ; i = k -> u
        e = [0] * self.nv
        e[i - 1] = 1
        return {tuple(e): 1}

    def const(self, c):
        return {tuple([0] * self.nv): c} if c else {}

    def dist(self, i, j):
        if i > j:
            i, j = j, i
        c = int(self.p[j * (j - 1) // 2 + i])
        return self.const(1) if c == 0 else self.var(c)

    def cm(self, S):
        if (not isinstance(S, list) or not (3 <= len(S) <= self.n - 1) or any(type(s) is not int for s in S)
                or any(not (0 <= s <= self.n - 2) for s in S) or any(S[a] >= S[a + 1] for a in range(len(S) - 1))):
            raise Bad("bad CM index set %s" % (S,))
        pts = list(S) + [self.n - 1]
        m = len(pts) + 1
        one = self.const(1)

        def entry(r, c):
            if r == 0 and c == 0:
                return {}
            if r == 0 or c == 0:
                return one
            if r == c:
                return {}
            return self.dist(pts[r - 1], pts[c - 1])
        memo = {}

        def det(r, cols):                       # rows r..m-1, the given column tuple
            if r == m:
                return one
            key = (r, cols)
            if key in memo:
                return memo[key]
            tot = {}
            for pos, c in enumerate(cols):
                a = entry(r, c)
                if not a:
                    continue
                sub = det(r + 1, cols[:pos] + cols[pos + 1:])
                if sub:
                    tot = p_add(tot, p_mul(a, sub), -1 if pos % 2 else 1)
            memo[key] = tot
            return tot
        return det(0, tuple(range(m)))

    def factor(self, f):
        okv = lambda i: type(i) is int and 1 <= i <= self.k - 1
        if not isinstance(f, list) or not f:
            raise Bad("bad factor")
        if f[0] == "x" and len(f) == 2 and okv(f[1]):
            return self.var(f[1])
        if f[0] == "x1" and len(f) == 2 and okv(f[1]):
            return p_add(self.var(f[1]), self.const(1), -1)
        if f[0] == "xx" and len(f) == 3 and okv(f[1]) and okv(f[2]) and f[1] < f[2]:
            return p_add(self.var(f[1]), self.var(f[2]), -1)
        raise Bad("factor %s not allowed" % (f,))

    def rab(self, factors):
        Q = self.const(1)
        if factors is None:
            for i in range(1, self.k):
                Q = p_mul(Q, p_mul(self.var(i), p_add(self.var(i), self.const(1), -1)))
            for i in range(1, self.k):
                for j in range(i + 1, self.k):
                    Q = p_mul(Q, p_add(self.var(i), self.var(j), -1))
        else:
            for f in factors:
                Q = p_mul(Q, self.factor(f))
        return p_add(self.const(1), p_mul(self.var(self.k), Q))


def verify(o):
    if not isinstance(o, dict) or o.get("format") != "cm-chain":
        raise Bad("not a cm-chain certificate")
    P = Pattern(o.get("pattern"))
    gens, steps = o.get("gens"), o.get("steps")
    if not isinstance(gens, list) or not isinstance(steps, list) or not steps:
        raise Bad("no generators or steps")
    G, nrab = [], 0
    for g in gens:
        if not isinstance(g, list) or not g:
            raise Bad("bad generator")
        if g[0] == "CM" and len(g) == 2:
            G.append(P.cm(g[1]))
        elif g[0] == "RAB" and len(g) == 1:
            nrab += 1
            G.append(P.rab(None))
        elif g[0] == "RABQ" and len(g) == 2 and isinstance(g[1], list):
            nrab += 1
            G.append(P.rab(g[1]))
        else:
            raise Bad("unknown generator %s" % (g[0],))
        if nrab > 1:
            raise Bad("more than one Rabinowitsch polynomial")
    E = []
    for t, s in enumerate(steps):
        if not (isinstance(s, list) and len(s) == 3 and s[0] == "L" and isinstance(s[1], str) and isinstance(s[2], list)):
            raise Bad("bad step %d" % t)
        try:
            B = int(s[1])
        except ValueError:
            raise Bad("bad divisor in step %d" % t)
        if B == 0:
            raise Bad("B = 0 in step %d" % t)
        acc = {}
        for term in s[2]:
            if not (isinstance(term, list) and len(term) == 2 and isinstance(term[0], list) and len(term[0]) == 2):
                raise Bad("bad term in step %d" % t)
            kind, i = term[0]
            if type(i) is not int:
                raise Bad("bad reference in step %d" % t)
            if kind == "f" and 0 <= i < len(G):
                ref = G[i]
            elif kind == "e" and 0 <= i < t:
                ref = E[i]
            else:
                raise Bad("bad reference %s in step %d" % (term[0], t))
            acc = p_add(acc, p_mul(parse(term[1], P.nv), ref))
        q = {}
        for e, c in acc.items():
            if c % B:
                raise Bad("inexact division in step %d" % t)
            q[e] = c // B
        E.append(q)
    last = E[-1]
    zero = tuple([0] * P.nv)
    if not last or set(last) != {zero}:
        raise Bad("the last step is not a nonzero constant")
    return "cm-chain of %d steps ends in the nonzero constant %s" % (len(steps), str(last[zero])[:20])


def verify_text(txt):
    try:
        o = json.loads(txt)
    except Exception:
        return False, "not valid JSON", None
    p = o.get("pattern") if isinstance(o, dict) else None
    try:
        return True, verify(o), p
    except Bad as e:
        return False, str(e), p
    except Exception as e:
        return False, "error %r" % (e,), p


def _members(path, chunk=1 << 20):
    """Yield the decompressed bytes of each gzip member of a file, streaming: the file is read in
    1 MB chunks, so the cost is linear in the file size (no copy of the rest of the file per
    member).  A file that ends inside a member raises ValueError (a damaged or cut-off file)."""
    with open(path, "rb") as f:
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        parts, pending, started = [], b"", False
        while True:
            data = pending or f.read(chunk)
            pending = b""
            if not data:
                break
            started = True
            parts.append(d.decompress(data))
            if d.eof:
                parts.append(d.flush())
                yield b"".join(parts)
                parts, started = [], False
                pending = d.unused_data
                d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        if started:
            raise ValueError("%s ends inside a gzip member (damaged or cut off)" % path)


def texts(path):
    if path.endswith(".gz"):
        for out in _members(path):
            for line in out.decode("ascii").split("\n"):
                if line.strip():
                    yield line.strip()
    else:
        for line in open(path, "rb").read().decode("ascii").split("\n"):
            if line.strip():
                yield line.strip()


def main():
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not files:
        print(__doc__)
        return 0
    print("p07_cm_check.py  (Erdos #132, P07 T3: checker for Cayley-Menger certificates); python %s" % sys.version.split()[0])
    print("  own content SHA-256 %s" % hashlib.sha256(open(os.path.abspath(__file__), "rb").read().replace(b"\r\n", b"\n")).hexdigest())
    n = bad = 0
    acc = []
    for f in files:
        for txt in texts(f):
            t = time.process_time()
            ok, msg, p = verify_text(txt)
            n += 1
            bad += not ok
            if ok:
                acc.append(p)
            print("%s  %-8s %7.2f s  %s" % (p, "OK" if ok else "REJECTED", time.process_time() - t, msg))
    acc = sorted(set(acc))
    print("accepted %d of %d; SHA-256 of the sorted list of accepted patterns: %s"
          % (n - bad, n, hashlib.sha256("".join(x + "\n" for x in acc).encode()).hexdigest()))
    print("RESULT: PASS" if not bad else "RESULT: FAIL %d rejected" % bad)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
