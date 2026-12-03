# Probe: which natural variant of the R13 system has extra complex solutions with v^2 - v + 1 = 0 (v = x1)?
import itertools, sys, time
import sympy as sp
p = [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith('#')][2]
assert set(p) == set('012345')
b = 12
def eidx(i, j):
    if i > j: i, j = j, i
    return j*(j-1)//2 + i
X = sp.symbols('x1:6'); x1 = X[0]
sym = {0: sp.Integer(1)}; sym.update({c: X[c-1] for c in range(1, 6)})
D = lambda i, j: sym[int(p[eidx(i, j)])]
C = sp.Matrix(12, 12, lambda i, j: 2*D(i, b) if i == j else D(i, b)+D(j, b)-D(i, j))
def report(name, polys):
    t0 = time.time()
    polys = [q for q in set(sp.expand(q) for q in polys) if q != 0]
    G = sp.groebner(polys, *X, order='grevlex')
    if not G.is_zero_dimensional:
        print(name, ': NOT zero-dimensional (%.0fs)' % (time.time()-t0)); return
    L = G.fglm('lex')
    uni = [g for g in L.exprs if g.free_symbols <= {X[4]}]
    # eliminant in x1: use order with x1 last
    G2 = sp.groebner(polys, *(X[1:] + (x1,)), order='lex')
    e1 = [g for g in G2.exprs if g.free_symbols <= {x1}]
    print(name, ': zero-dimensional; eliminant in x1 =', sp.factor(e1[0]) if e1 else None, '(%.0fs)' % (time.time()-t0))
trip = list(itertools.combinations(range(12), 3))
# A: only principal 3x3 minors of C (= Cayley-Menger determinants of 4-point subsets with the base point)
report('A principal 3x3 minors only', [C.extract(list(R), list(R)).det() for R in trip])
# B: principal minors of orders 3 and 4
quad = list(itertools.combinations(range(12), 4))
report('B principal minors of orders 3 and 4', [C.extract(list(R), list(R)).det() for R in trip] + [C.extract(list(R), list(R)).det() for R in quad])
