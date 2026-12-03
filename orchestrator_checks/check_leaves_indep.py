# Orchestrator's independent check of P07 T1 (own code; reads patterns and claimed solutions as data).
import json, sys, itertools, random, time
from fractions import Fraction
import sympy as sp

P06B = sys.argv[1]; T1 = sys.argv[2]
pats = [l.strip() for l in open(P06B + '/controls13.txt') if l.strip() and not l.startswith('#')]
n = 13; b = 12
def eidx(i, j):
    if i > j: i, j = j, i
    return j*(j-1)//2 + i

# arithmetic in Z[t]/(f), f monic integer, coefficients ascending
def pmul(a, c, f):
    r = [0]*(len(a)+len(c)-1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(c): r[i+j] += x*y
    d = len(f)-1
    for k in range(len(r)-1, d-1, -1):
        q = r[k]
        if q:
            for i in range(d+1): r[k-d+i] -= q*f[i]
    r = r[:d] + [0]*(d-len(r[:d]))
    return r
def padd(a, c): return [x+y for x, y in zip(a, c)]
def psub(a, c): return [x-y for x, y in zip(a, c)]
def const(v, d): return [v] + [0]*(d-1)

def check_solution(p, xs, f):
    # xs: dict colour -> residue (list len d) ; colour 0 -> 1
    d = len(f)-1
    D = lambda i, j: xs[int(p[eidx(i, j)])]
    C = [[None]*12 for _ in range(12)]
    for i in range(12):
        for j in range(12):
            C[i][j] = [2*v for v in D(i, b)] if i == j else psub(padd(D(i, b), D(j, b)), D(i, j))
    trip = list(itertools.combinations(range(12), 3))
    bad = 0; cnt = 0
    for ia, R in enumerate(trip):
        for S in trip[ia:]:
            m = lambda r, s: C[R[r]][S[s]]
            det = [0]*d
            for perm, sg in (((0,1,2),1),((1,2,0),1),((2,0,1),1),((0,2,1),-1),((2,1,0),-1),((1,0,2),-1)):
                t = pmul(pmul(m(0,perm[0]), m(1,perm[1]), f), m(2,perm[2]), f)
                det = padd(det, t) if sg == 1 else psub(det, t)
            cnt += 1
            if any(det): bad += 1
    return cnt, bad

t = sp.symbols('t')
X = sp.symbols('x1:6')
results = {}
for name, fn in (('R12+centre', 'leaf_R12_plus_centre.json'), ('H13', 'leaf_H13.json'), ('R13', 'leaf_R13.json')):
    L = json.load(open(T1 + '/' + fn))
    p = L['pattern']; assert p in pats, name
    for comp in L['components']:
        if comp.get('Q_is_zero'): continue
        f = [int(Fraction(c)) for c in comp['f']]
        assert all(Fraction(c).denominator == 1 for c in comp['f']) and f[-1] == 1
        d = len(f)-1
        h = comp['h']
        xs = {0: const(1, d)}
        for c in range(1, 6):
            key = 'x%d' % c
            if key in h:
                coeffs = [Fraction(v) for v in h[key]]
                assert all(v.denominator == 1 for v in coeffs)
                r = [int(v) for v in coeffs] + [0]*(d-len(coeffs)); xs[c] = r[:d]
            else:
                xs[c] = None
        # the eliminating variable itself
        for c in range(1, 6):
            if xs[c] is None:
                xs[c] = ([0, 1] + [0]*(d-2)) if d >= 2 else [-f[0]]
        cnt, bad = check_solution(p, xs, f)
        fpoly = sum(sp.Integer(c)*t**i for i, c in enumerate(f))
        fac = sp.factor_list(fpoly)
        irred = len(fac[1]) == 1 and fac[1][0][1] == 1
        # Rabinowitsch residues nonzero
        vals = [xs[c] for c in range(1, 6)]
        nz = all(any(v) for v in vals) and all(any(psub(v, const(1, d))) for v in vals) and \
             all(any(psub(vals[i], vals[j])) for i in range(5) for j in range(i+1, 5))
        print(name, 'deg f =', d, 'f irreducible:', irred, 'minors checked:', cnt, 'nonzero:', bad, 'Rabinowitsch factors nonzero:', nz)
    # independent upper bound on #solutions of the minors alone: GB of a random subset over QQ
    sym = {0: sp.Integer(1)}; sym.update({c: X[c-1] for c in range(1, 6)})
    Dm = lambda i, j: sym[int(p[eidx(i, j)])]
    M = sp.Matrix(12, 12, lambda i, j: 2*Dm(i, b) if i == j else Dm(i, b)+Dm(j, b)-Dm(i, j))
    trip = list(itertools.combinations(range(12), 3))
    rng = random.Random(20261201)
    pairs = [(R, S) for ia, R in enumerate(trip) for S in trip[ia:]]
    for k in (25, 60, 120):
        sub = rng.sample(pairs, k)
        polys = [sp.expand(M.extract(list(R), list(S)).det()) for R, S in sub]
        polys = [q for q in polys if q != 0]
        t0 = time.time()
        G = sp.groebner(polys, *X, order='grevlex')
        zd = G.is_zero_dimensional
        if zd:
            # count standard monomials
            lms = [sp.Poly(g, *X).monoms(order='grevlex')[0] for g in G.exprs]
            def divisible(m): return any(all(m[i] >= l[i] for i in range(5)) for l in lms)
            std = 0; frontier = [(0,)*5]; seen = set(frontier)
            while frontier:
                m = frontier.pop()
                if divisible(m): continue
                std += 1
                for i in range(5):
                    m2 = tuple(m[j]+(1 if j == i else 0) for j in range(5))
                    if m2 not in seen: seen.add(m2); frontier.append(m2)
            print('   subset of', k, 'minors: zero-dimensional, standard monomials =', std, '(%.1fs)' % (time.time()-t0))
            break
        else:
            print('   subset of', k, 'minors: not zero-dimensional yet (%.1fs)' % (time.time()-t0))
