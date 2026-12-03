import json, sys, itertools, random, time
import sympy as sp
P06B = sys.argv[1]; T1 = sys.argv[2]
b = 12
def eidx(i, j):
    if i > j: i, j = j, i
    return j*(j-1)//2 + i
X = sp.symbols('x1:6')
for name, fn, target in (('R12+centre', 'leaf_R12_plus_centre.json', 2), ('H13', 'leaf_H13.json', 2)):
    p = json.load(open(T1 + '/' + fn))['pattern']
    sym = {0: sp.Integer(1)}; sym.update({c: X[c-1] for c in range(1, 6)})
    Dm = lambda i, j: sym[int(p[eidx(i, j)])]
    M = sp.Matrix(12, 12, lambda i, j: 2*Dm(i, b) if i == j else Dm(i, b)+Dm(j, b)-Dm(i, j))
    trip = list(itertools.combinations(range(12), 3))
    pairs = [(R, S) for ia, R in enumerate(trip) for S in trip[ia:]]
    rng = random.Random(7); rng.shuffle(pairs)
    polys = []; seen = set(); k = 0
    for R, S in pairs:
        q = sp.expand(M.extract(list(R), list(S)).det())
        if q == 0: continue
        key = sp.srepr(q)
        if key in seen or sp.srepr(-q) in seen: continue
        seen.add(key); polys.append(q)
        if len(polys) in (60, 150, 400) :
            G = sp.groebner(polys, *X, order='grevlex')
            if G.is_zero_dimensional:
                lms = [sp.Poly(g, *X).monoms(order='grevlex')[0] for g in G.exprs]
                std = 0; fr = [(0,)*5]; sn = set(fr)
                while fr:
                    m = fr.pop()
                    if any(all(m[i] >= l[i] for i in range(5)) for l in lms): continue
                    std += 1
                    for i in range(5):
                        m2 = tuple(m[j]+(i == j) for j in range(5))
                        if m2 not in sn: sn.add(m2); fr.append(m2)
                print(name, len(polys), 'distinct minors: standard monomials', std, ' GB:', [str(g) for g in G.exprs][:8])
                if std == target: break
