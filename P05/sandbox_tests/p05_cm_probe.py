# -*- coding: utf-8 -*-
"""
p05_cm_probe.py  --  sandbox probe for the cost estimate of P05 T3(c) (not part of the production code)

AI-generated (Claude, Anthropic), 28 Nov 2026.

For a seeded sample of KILLED level-6 patterns it builds the Cayley-Menger
formulation (CM determinants of all 4-, 5- and 6-point subsets, colour 0 = 1,
full Rabinowitsch product) and measures (1) Buchberger modulo 2^61-1 (does it
reach 1? how fast?) and (2) Buchberger over Q with a time cap (a certificate
would be possible when it reaches a constant).  Same for the minors system, for
comparison.  Only timing; nothing is killed here.
"""
import sys, os, time, random, itertools, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import p03_core as C

P = C.TRIAGE_PRIME


def cm_system(pstr, field, prime=None):
    vec = C.from_str(pstr)
    n = C.n_from_len(len(vec))
    k = max(vec) + 1
    ctx = C.get_ctx(k, field, prime)
    gens = ctx.gens()
    one, zero = ctx.constant(1), ctx.constant(0)
    X = [one] + list(gens[:k - 1])
    U = gens[k - 1]
    def D(i, j):
        return zero if i == j else X[vec[C.edge_index(i, j)]]
    def det(M):
        # signed Laplace expansion along the rows (memoised on the remaining columns)
        def rec2(r, avail):
            if not avail:
                return one
            key = (r, tuple(avail))
            if key in memo2:
                return memo2[key]
            s = zero
            for pos, c in enumerate(avail):
                if M[r][c].is_zero():
                    continue
                t = M[r][c] * rec2(r + 1, avail[:pos] + avail[pos + 1:])
                s = s + t if pos % 2 == 0 else s - t
            memo2[key] = s
            return s
        memo2 = {}
        return rec2(0, list(range(len(M))))
    polys = []
    seen = set()
    for size in (4, 5, 6):
        for S in itertools.combinations(range(n), size):
            M = [[zero] + [one] * size] + [[one] + [D(a, b) for b in S] for a in S]
            d = det(M)
            if d.is_zero():
                continue
            key = str(d)
            if key in seen or str(-d) in seen:
                continue
            seen.add(key)
            polys.append(d)
    Pp = one
    xs = X[1:]
    for xi in xs:
        Pp = Pp * xi * (xi - 1)
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            Pp = Pp * (xs[i] - xs[j])
    polys.append(1 + U * Pp)
    return ctx, polys


def run(ctx, polys, field, cap):
    B = C.Buchberger(ctx, polys, field, time_cap=cap, strategy="normal", reduce_inputs=False)
    t = time.perf_counter()
    st = B.run()
    return st, time.perf_counter() - t, B.steps


def main():
    kills = [l.strip() for l in open(sys.argv[1]) if l.strip()]
    ctrls = [l.split()[0] for l in open(sys.argv[4]) if l.strip()] if len(sys.argv) > 4 else []
    for p in random.Random(20261136).sample(ctrls, min(5, len(ctrls))):
        ctxp, cmp_ = cm_system(p, "p", P)
        st, t, s = run(ctxp, cmp_, "p", 60)
        print("  control %s: CM mod p %s %.2fs (must not be 'kill')" % (p, st, t))
    nsamp = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    capq = float(sys.argv[3]) if len(sys.argv) > 3 else 30.0
    samp = sorted(random.Random(20261135).sample(kills, nsamp))
    print("CM probe: %d sampled kills, Q cap %.0f s" % (len(samp), capq))
    out = []
    for p in samp:
        ctxp, cmp_ = cm_system(p, "p", P)
        st1, t1, s1 = run(ctxp, cmp_, "p", 60)
        ctxm, dm, mp_ = C.build_system(p, "p", P)
        st2, t2, s2 = run(ctxm, mp_, "p", 60)
        ctxq, cmq = cm_system(p, "Q")
        st3, t3, s3 = run(ctxq, cmq, "Q", capq)
        print("  %s  CM: %d gens, mod p %s %.2fs, over Q %s %.2fs  | minors: %d gens, mod p %s %.2fs"
              % (p, len(cmp_), st1, t1, st3, t3, len(mp_), st2, t2))
        sys.stdout.flush()
        out.append({"p": p, "cm_modp": [st1, t1], "cm_q": [st3, t3], "minors_modp": [st2, t2]})
    n_q = sum(1 for o in out if o["cm_q"][0] == "kill")
    print("CM over Q reached the constant for %d of %d within %.0f s; mean time of those %.2f s"
          % (n_q, len(out), capq, sum(o["cm_q"][1] for o in out if o["cm_q"][0] == "kill") / max(1, n_q)))
    print("CM mod p reached 1 for %d of %d" % (sum(1 for o in out if o["cm_modp"][0] == "kill"), len(out)))


if __name__ == "__main__":
    main()
