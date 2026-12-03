# Evaluate the R13 system at SzÖ's formulas with v^2 - v + 1 = 0 (u = 1, v = x1, w = x2, x = x3, y = x4, z = x5).
import itertools, sys
p = [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith('#')][2]
b = 12
def eidx(i, j):
    if i > j: i, j = j, i
    return j*(j-1)//2 + i
f = [1, -1, 1]          # v^2 - v + 1, ascending
def mul(a, c):
    r = [0]*3
    for i in range(2):
        for j in range(2): r[i+j] += a[i]*c[j]
    # reduce v^2 = v - 1
    r0, r1, r2 = r; return [r0 - r2, r1 + r2]
add = lambda a, c: [a[0]+c[0], a[1]+c[1]]
sub = lambda a, c: [a[0]-c[0], a[1]-c[1]]
# SzÖ formulas reduced with v^2 = v - 1: w = -v, x = 3, y = 4v - 4, z = 3 - 8v
def pw(k):
    r = [1, 0]
    for _ in range(k): r = mul(r, [0, 1])
    return r
def poly(cs):   # cs ascending in v
    r = [0, 0]
    for k, c in enumerate(cs): r = add(r, [c*pw(k)[0], c*pw(k)[1]])
    return r
val = {0: [1, 0], 1: [0, 1], 2: poly([1, -2, 1]), 3: poly([0, 4, -4, 1]), 4: poly([1, -6, 11, -6, 1]), 5: poly([0, 9, -24, 22, -8, 1])}
print('values (a + b v):', val)
D = lambda i, j: val[int(p[eidx(i, j)])]
C = [[[2*t for t in D(i, b)] if i == j else sub(add(D(i, b), D(j, b)), D(i, j)) for j in range(12)] for i in range(12)]
def det3(R, S):
    m = lambda r, s: C[R[r]][S[s]]
    tot = [0, 0]
    for perm, sg in (((0,1,2),1),((1,2,0),1),((2,0,1),1),((0,2,1),-1),((2,1,0),-1),((1,0,2),-1)):
        t = mul(mul(m(0,perm[0]), m(1,perm[1])), m(2,perm[2]))
        tot = add(tot, t) if sg == 1 else sub(tot, t)
    return tot
trip = list(itertools.combinations(range(12), 3))
allbad = sum(1 for ia, R in enumerate(trip) for S in trip[ia:] if any(det3(R, S)))
prbad = sum(1 for R in trip if any(det3(R, R)))
print('all 3x3 minors nonzero at this point:', allbad, 'of 24310;  principal 3x3 minors nonzero:', prbad, 'of 220')
# does the Rabinowitsch product vanish? (distances 0, equal to 1, or equal to each other)
vals = [val[c] for c in range(1, 6)]
print('some x_i = 0:', any(v == [0, 0] for v in vals), ' some x_i = 1:', any(v == [1, 0] for v in vals),
      ' some x_i = x_j:', any(vals[i] == vals[j] for i in range(5) for j in range(i+1, 5)))
