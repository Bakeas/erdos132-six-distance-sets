# -*- coding: utf-8 -*-
"""
p03_core.py  --  shared code for the P03 scripts (Erdos #132, worker project)

AI-generated (Claude, Anthropic), 26 Nov 2026.  Not reviewed by a human yet.

What is in here (plain words)
-----------------------------
1. Patterns.  An n-point "pattern" (CGM) is an edge colouring of the complete
   graph K_n with at most 6 colours, written as a vector in the column order
   (0,1),(0,2),(1,2),(0,3),(1,3),(2,3),...  Colours are renamed by first
   appearance (0,1,2,...).  The canonical form of a pattern is the
   lexicographically smallest such vector over all n! relabellings of the
   points (Szollosi-Ostergard, EJC 27(1) 2020 #P1.23, Sec. 3.1, p. 7).
   We store a pattern as a string of digits, e.g. "0001012345".

2. Systems.  For a pattern we build the polynomial system of SzO Prop. 12
   (p. 13) with d = 2:
     C[i][j] = x(i,n-1) + x(j,n-1) - x(i,j)   (i != j),   C[i][i] = 2 x(i,n-1),
   i, j = 0..n-2, where x(.) is the squared distance of the colour of that
   edge; colour 0 is normalised to 1; colours 1..k-1 are variables x1..x_{k-1}.
   Equations: all 3x3 minors of C, and the Rabinowitsch polynomial
     1 + u * prod_i x_i (x_i - 1) * prod_{i<j} (x_i - x_j).
   A pattern is KILLED iff this system has no complex solution, i.e. iff 1 is
   in the ideal over Q.

3. Engines (ways to decide "is 1 in the ideal?").
   - flint_naive : python-flint's built-in Buchberger over Z (C code).
   - buch (field Q): our own Buchberger written in Python on top of
     python-flint polynomial arithmetic, with the sugar strategy and the
     Gebauer-Moller criteria.  It stops as soon as a nonzero constant appears
     and records how every new polynomial was made.  From this record it
     computes a NULLSTELLENSATZ CERTIFICATE: integer polynomials c_i and an
     integer D != 0 with  sum_i c_i * f_i = D.  That certificate is checked by
     p03_cert_check.py, which is separate, pure-Python code (no python-flint).
   - buch (field GF(p)): the same Buchberger modulo a prime.  TRIAGE ONLY,
     never a proof of anything.

4. A small Windows-safe worker pool ("spawn" start method, per-task hard
   timeouts that kill a hung worker and start a fresh one, low priority).

Nothing in this file uses floating-point numbers to decide anything.
"""

import sys, os, time, json, gzip, hashlib, itertools, platform, heapq
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)     # certificates can contain integers with > 4300 digits
from math import comb

# ---------------------------------------------------------------------------
# 0. Small utilities: logging, versions, priority, memory, hashes
# ---------------------------------------------------------------------------

class Tee:
    """Write everything to the console and to a UTF-8 log file."""
    def __init__(self, logpath):
        self.f = open(logpath, "w", encoding="utf-8")
        self.out = sys.stdout
    def write(self, s):
        try:
            self.out.write(s)
        except UnicodeEncodeError:
            self.out.write(s.encode("ascii", "backslashreplace").decode("ascii"))
        self.f.write(s)
        self.f.flush()
    def flush(self):
        self.out.flush(); self.f.flush()


def start_log(script_path):
    """Send print() output to the console and to <script>.log next to the script."""
    here = os.path.dirname(os.path.abspath(script_path))
    base = os.path.splitext(os.path.basename(script_path))[0]
    logpath = os.path.join(here, base + ".log")
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    sys.stdout = Tee(logpath)
    return here, logpath


def print_versions(title):
    import flint
    print(title)
    print("Python  :", sys.version.replace("\n", " "))
    print("Platform:", platform.platform())
    print("python-flint:", flint.__version__)
    try:
        import sympy
        print("sympy   :", sympy.__version__, "(not used by P03)")
    except Exception:
        print("sympy   : not installed (not needed)")
    print("CPU threads reported by os.cpu_count():", os.cpu_count())
    sys.stdout.flush()


def set_low_priority():
    """Lower the priority of the current process (Windows: BELOW_NORMAL)."""
    try:
        if os.name == "nt":
            import ctypes
            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            h = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(h, BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(10)
    except Exception:
        pass


_WIN = {}


def _win_pmc(pid=None):
    """Windows only: PROCESS_MEMORY_COUNTERS of this process (pid=None) or of pid.
    Return types are declared explicitly so handles are not truncated on 64-bit.
    The DLL functions are looked up once and cached."""
    import ctypes
    from ctypes import wintypes
    if not _WIN:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.GetCurrentProcess.argtypes = []
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.CloseHandle.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        _WIN.update(PMC=PMC, k32=k32, psapi=psapi)
    PMC, k32, psapi = _WIN["PMC"], _WIN["k32"], _WIN["psapi"]
    pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
    if pid is None:
        h = k32.GetCurrentProcess()
        ok = psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
        return pmc if ok else None
    h = k32.OpenProcess(0x1000 | 0x0010, False, pid)   # QUERY_LIMITED_INFORMATION | VM_READ
    if not h:
        return None
    try:
        ok = psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
        return pmc if ok else None
    finally:
        k32.CloseHandle(h)


def peak_rss_mb():
    """Peak memory (resident set / peak working set) of THIS process in MB, or -1."""
    try:
        if os.name == "nt":
            pmc = _win_pmc()
            return pmc.PeakWorkingSetSize / 2**20 if pmc else -1.0
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    except Exception:
        return -1.0


def current_rss_mb():
    """Current memory (resident set / working set) of THIS process in MB, or -1."""
    try:
        if os.name == "nt":
            pmc = _win_pmc()
            return pmc.WorkingSetSize / 2**20 if pmc else -1.0
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
    except Exception:
        return -1.0


def rss_of_pid_mb(pid):
    """Current memory of process pid in MB (Windows: working set), or -1."""
    try:
        if os.name == "nt":
            pmc = _win_pmc(pid)
            return pmc.WorkingSetSize / 2**20 if pmc else -1.0
        with open("/proc/%d/statm" % pid) as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
    except Exception:
        return -1.0


# Memory limits.  The project rule is: no run above 8 GB of RAM without approval.
# set_memory_budget(total_mb, nworkers) splits a total budget between the
# worker processes; the pool passes the numbers to every worker it starts.
MEM_CAP_MB = 1500.0         # growth of a worker during ONE task beyond this -> that task stops ('cap_mem')
POOL_MEM_KILL_MB = 2500.0   # the pool kills any worker whose memory exceeds this ('hard_mem')
RECYCLE_MB = 800.0          # a worker whose memory is above this after a task is replaced


def set_memory_budget(total_mb, nworkers):
    """Per-worker limits from a total budget for all workers together
    (the main process needs well under 300 MB and is not counted)."""
    global MEM_CAP_MB, POOL_MEM_KILL_MB, RECYCLE_MB
    per = float(total_mb) / max(1, nworkers)
    POOL_MEM_KILL_MB = per
    MEM_CAP_MB = 0.70 * per
    RECYCLE_MB = 0.45 * per
    return {"per_worker_mb": per, "task_growth_cap_mb": MEM_CAP_MB, "recycle_mb": RECYCLE_MB}


def memory_config():
    return (MEM_CAP_MB, POOL_MEM_KILL_MB, RECYCLE_MB)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_list_with_hash(path, lines, header_lines=()):
    """Write lines (strings) to path (gzip if path ends with .gz), then write
    path + '.sha256' with the SHA-256 of the file.  Returns the hash.
    gzip is written with mtime=0 so the bytes (and hash) are reproducible."""
    data = "".join("# " + h + "\n" for h in header_lines) + "".join(s + "\n" for s in lines)
    raw = data.encode("ascii")
    if path.endswith(".gz"):
        with open(path, "wb") as fo:
            with gzip.GzipFile(filename="", mode="wb", fileobj=fo, mtime=0) as g:
                g.write(raw)
    else:
        with open(path, "wb") as fo:
            fo.write(raw)
    hx = sha256_file(path)
    with open(path + ".sha256", "w", encoding="ascii") as f:
        f.write(hx + "  " + os.path.basename(path) + "\n")
    return hx


def read_list(path):
    """Read a list written by write_list_with_hash (skips '#' lines)."""
    if path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="ascii") as f:
            text = f.read()
    else:
        with open(path, "r", encoding="ascii") as f:
            text = f.read()
    return [s for s in text.split("\n") if s and not s.startswith("#")]


def check_hash(path):
    """Compare the file's SHA-256 with path.sha256.  Returns (ok, hash)."""
    hx = sha256_file(path)
    try:
        with open(path + ".sha256", "r", encoding="ascii") as f:
            want = f.read().split()[0]
    except Exception:
        return (False, hx)
    return (hx == want, hx)


class Checks:
    """Collects [OK]/[FAIL] lines; the scripts print RESULT: PASS/FAIL at the end."""
    def __init__(self):
        self.fails = []
        self.n_ok = 0
    def check(self, cond, msg):
        if cond:
            self.n_ok += 1
            print("  [OK]   " + msg)
        else:
            self.fails.append(msg)
            print("  [FAIL] " + msg)
        sys.stdout.flush()
        return cond
    def result_line(self):
        if self.fails:
            return "RESULT: FAIL " + "; ".join(self.fails[:3]) + (" ..." if len(self.fails) > 3 else "")
        return "RESULT: PASS"


# ---------------------------------------------------------------------------
# 1. Patterns
# ---------------------------------------------------------------------------

def edge_index(i, j):
    """Position of edge {i,j} in the column-wise vector."""
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def edge_list(n):
    return [(i, j) for j in range(1, n) for i in range(j)]


def n_from_len(L):
    n = 1
    while comb(n, 2) < L:
        n += 1
    if comb(n, 2) != L:
        raise ValueError("bad pattern length %d" % L)
    return n


def rename(vec):
    """Rename colours by first appearance: (3,3,1,3,0) -> (0,0,1,0,2)."""
    m = {}
    out = []
    for c in vec:
        if c not in m:
            m[c] = len(m)
        out.append(m[c])
    return tuple(out)


def to_str(vec):
    return "".join(str(c) for c in vec)


def from_str(s):
    return tuple(int(ch) for ch in s)


_PERM_CACHE = {}


def perm_maps(n):
    """List of (perm, idxmap) for all n! perms.  New point a = old point perm[a];
    the relabelled vector is tuple(vec[k] for k in idxmap)."""
    if n not in _PERM_CACHE:
        el = edge_list(n)
        lst = []
        for p in itertools.permutations(range(n)):
            lst.append((p, tuple(edge_index(p[a], p[b]) for (a, b) in el)))
        _PERM_CACHE[n] = lst
    return _PERM_CACHE[n]


def canon_brute(vec, n):
    """Canonical form by brute force over all n! relabellings (slow but simple)."""
    best = None
    for _, idx in perm_maps(n):
        w = rename(tuple(vec[k] for k in idx))
        if best is None or w < best:
            best = w
    return best


def is_canonical_brute(vec, n):
    for _, idx in perm_maps(n):
        if rename(tuple(vec[k] for k in idx)) < vec:
            return False
    return True


def new_columns(m, k, s):
    """All new columns (length m) for a parent that uses colours 0..k-1, such
    that new colours appear in first-appearance order and at most s colours
    are used in total."""
    out = []
    def rec(prefix, kk):
        if len(prefix) == m:
            out.append(tuple(prefix))
            return
        for c in range(kk):
            prefix.append(c); rec(prefix, kk); prefix.pop()
        if kk < s:
            prefix.append(kk); rec(prefix, kk + 1); prefix.pop()
    rec([], k)
    return out


def orderly_levels(nmax, s=6):
    """Canonical patterns for n = 2..nmax with at most s colours (orderly
    generation, canonicity by brute force; fine for n <= 5)."""
    levels = {2: [(0,)]}
    for n in range(3, nmax + 1):
        res = []
        for par in levels[n - 1]:
            k = max(par) + 1
            for col in new_columns(n - 1, k, s):
                child = par + col
                if is_canonical_brute(child, n):
                    res.append(child)
        res.sort()
        levels[n] = res
    return levels


def has_mono_k4(vec, n):
    """True if some 4 points have all 6 edges of the same colour."""
    for q in itertools.combinations(range(n), 4):
        cols = {vec[edge_index(a, b)] for a, b in itertools.combinations(q, 2)}
        if len(cols) == 1:
            return True
    return False


def sub_pattern(vec, pts):
    """Pattern induced on the points pts (in the given order), renamed."""
    return rename(tuple(vec[edge_index(pts[a], pts[b])] for (a, b) in edge_list(len(pts))))


def build_canon_table(canon_list, n):
    """For every first-appearance vector w in the orbit of a canonical form c:
       table[w] = (c, [tau, ...]) where tau runs over ALL point perms with
       rename(w relabelled by tau) == c.   Built from orbits, so it is fast."""
    table = {}
    for c in canon_list:
        for p, idx in perm_maps(n):
            w = rename(tuple(c[k] for k in idx))
            inv = [0] * n
            for a in range(n):
                inv[p[a]] = a
            inv = tuple(inv)
            e = table.get(w)
            if e is None:
                table[w] = (c, [inv])
            else:
                e[1].append(inv)
    return table


def pattern_from_points(sqdist_fn, pts):
    """Pattern of a point set: sqdist_fn(a, b) must return an EXACT value
    (int, Fraction or a hashable exact key) for points a, b."""
    n = len(pts)
    vals = [sqdist_fn(pts[i], pts[j]) for (i, j) in edge_list(n)]
    m = {}
    out = []
    for v in vals:
        if v not in m:
            m[v] = len(m)
        out.append(m[v])
    return tuple(out), len(m)


# ---------------------------------------------------------------------------
# 2. Polynomial systems (SzO Prop. 12, d = 2)
# ---------------------------------------------------------------------------

def var_names(k):
    return tuple("x%d" % i for i in range(1, k)) + ("u",)


def get_ctx(k, field, prime=None):
    """Polynomial ring in x1..x_{k-1}, u, degrevlex with x1 > ... > u.
    field: 'Z' (fmpz_mpoly), 'Q' (fmpq_mpoly) or 'p' (nmod_mpoly mod prime)."""
    import flint
    names = var_names(k)
    if field == "Z":
        return flint.fmpz_mpoly_ctx.get(names, "degrevlex")
    if field == "Q":
        return flint.fmpq_mpoly_ctx.get(names, "degrevlex")
    if field == "p":
        return flint.nmod_mpoly_ctx.get(names, modulus=prime, ordering="degrevlex")
    raise ValueError(field)


def all_factors(k):
    """The forbidden linear forms for k colours (colour 0 = 1):
    ('x',i) = x_i, ('x1',i) = x_i - 1, ('xx',i,j) = x_i - x_j."""
    return ([("x", i) for i in range(1, k)] + [("x1", i) for i in range(1, k)]
            + [("xx", i, j) for i in range(1, k) for j in range(i + 1, k)])


def build_system(pstr, field="Z", prime=None, factors=None):
    """Return (ctx, descs, polys) for pattern string pstr.
    descs[i] describes polys[i]: ('M', R, S) = minor with rows R, cols S of C,
    or ('RAB',) = the Rabinowitsch polynomial 1 + u*P with the FULL product P,
    or ('RABQ', factors) = 1 + u*Q with Q the product of the given factors
    (a sub-product of P; enough for a kill certificate, see p03_cert_check).
    Zero minors and exact duplicates (also up to sign) are dropped; this does
    not change the ideal."""
    vec = from_str(pstr)
    n = n_from_len(len(vec))
    k = max(vec) + 1
    ctx = get_ctx(k, field, prime)
    gens = ctx.gens()
    one = ctx.constant(1)
    X = [one] + list(gens[:k - 1])
    U = gens[k - 1]
    b = n - 1
    m = n - 1
    def d(i, j):
        return X[vec[edge_index(i, j)]]
    C = [[None] * m for _ in range(m)]
    for i in range(m):
        for j in range(m):
            if i == j:
                C[i][j] = 2 * d(i, b)
            else:
                C[i][j] = d(i, b) + d(j, b) - d(i, j)
    descs, polys, seen = [], [], set()
    triples = list(itertools.combinations(range(m), 3))
    for ri, R in enumerate(triples):
        for S in triples[ri:]:
            a = [[C[r][c] for c in S] for r in R]
            det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
                   - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                   + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
            if det.is_zero():
                continue
            key = str(det)
            nkey = str(-det)
            if key in seen or nkey in seen:
                continue
            seen.add(key)
            descs.append(("M", R, S))
            polys.append(det)
    if factors is None:
        P = one
        xs = X[1:]
        for xi in xs:
            P = P * xi * (xi - 1)
        for i in range(len(xs)):
            for j in range(i + 1, len(xs)):
                P = P * (xs[i] - xs[j])
        descs.append(("RAB",))
    else:
        P = one
        for f in factors:
            if f[0] == "x":
                P = P * X[f[1]]
            elif f[0] == "x1":
                P = P * (X[f[1]] - 1)
            else:
                P = P * (X[f[1]] - X[f[2]])
        descs.append(("RABQ", tuple(tuple(f) for f in factors)))
    polys.append(1 + U * P)
    return ctx, descs, polys


# ---------------------------------------------------------------------------
# 3a. Engine F: python-flint built-in Buchberger over Z
# ---------------------------------------------------------------------------

def task_flint_naive(pstr):
    """Run fmpz_mpoly_vec.buchberger_naive (no limits; the pool's hard timeout
    stops it).  'kill' if the basis contains a nonzero constant (then 1 is in
    the ideal over Q); 'gb_complete' if a full basis without constants came
    back (then 1 is NOT in the ideal: a decided survivor)."""
    import flint
    t0 = time.perf_counter()
    ctx, descs, polys = build_system(pstr, "Z")
    tb = time.perf_counter() - t0
    if any(p.is_constant() for p in polys):
        return {"status": "kill", "t": time.perf_counter() - t0, "t_build": tb, "ngens": len(polys)}
    G = flint.fmpz_mpoly_vec(polys, ctx).buchberger_naive()
    kill = any(g.is_constant() and not g.is_zero() for g in G)
    return {"status": "kill" if kill else "gb_complete", "t": time.perf_counter() - t0,
            "t_build": tb, "ngens": len(polys), "gb_len": len(G)}


# ---------------------------------------------------------------------------
# 3b. Engine B: our own Buchberger with a derivation record
# ---------------------------------------------------------------------------

def _divides(a, b):
    for x, y in zip(a, b):
        if x > y:
            return False
    return True


def _lcm(a, b):
    return tuple(x if x > y else y for x, y in zip(a, b))


def _coprime(a, b):
    for x, y in zip(a, b):
        if x and y:
            return False
    return True


class _CapReached(Exception):
    pass


class CertificateTooLarge(Exception):
    pass


CERT_TERM_CAP = 2_000_000   # give up on a certificate with a cofactor this large


class _MemCapReached(Exception):
    pass


class Buchberger:
    """Buchberger's algorithm over a field (Q or GF(p)) with
       - sugar selection strategy,
       - Gebauer-Moller update (product + chain criteria),
       - over Q: every intermediate polynomial is kept PRIMITIVE (integer
         coefficients with gcd 1), which keeps the numbers small,
       - a full derivation record (trace) of every new basis element,
       - early stop as soon as a nonzero constant is produced.
    status after run(): 'kill', 'gb_complete' (no constant; basis complete),
                        'cap_time' or 'cap_steps' (undecided).

    Trace convention: element t satisfies
        G[t] = sc * (mi*G[i] - mj*G[j]) - sum_l Q[l]*G[l]      ('S' record)
        G[t] = sc * inputs[k]           - sum_l Q[l]*G[l]      ('G' record)
    with all l < t."""

    def __init__(self, ctx, polys, field, time_cap=None, step_cap=None,
                 strategy="sugar", reduce_inputs=True):
        """strategy: 'sugar' (sugar degree first) or 'normal' (smallest lcm in
        the monomial order first).  reduce_inputs: reduce each input by the
        earlier ones before adding it.  Over Q, strategy='normal' with
        reduce_inputs=False avoids the coefficient explosion we measured at
        n = 6 (see the P03 report)."""
        self.strategy = strategy
        self.reduce_inputs = reduce_inputs
        self.ctx = ctx
        self.inputs = polys
        self.field = field
        self.time_cap = time_cap
        self.step_cap = step_cap
        self.G, self.LM, self.sugar, self.trace = [], [], [], []
        self.active = []
        self.pairs = {}
        self.heap = []
        self.counter = 0
        self.steps = 0
        self.final = None
        self.status = None
        self.deadline = None
        self.max_basis = 0
        self.max_terms = 0
        self._ncalls = 0
        self._rss0 = current_rss_mb()
        self.ops = None if field != "Q" else True    # record single division steps (chain certificates)

    def _content_scale(self, p):
        """Scalar s with s*p primitive (Q) or monic (GF(p))."""
        lc = p.leading_coefficient()
        if self.field != "Q":
            return lc ** -1
        from math import gcd, lcm
        import flint
        den = 1
        for c in p.coeffs():
            den = lcm(den, int(c.q))
        g = 0
        for c in p.coeffs():
            g = gcd(g, int(c.p) * (den // int(c.q)))
        sc = flint.fmpq(den, g)
        return -sc if lc < 0 else sc

    def _term(self, mon):
        return self.ctx.term(exp_vec=mon, coeff=1)

    def _reduce(self, h):
        """Full reduction of h by the active basis.
        Returns (r, sigma, quots) with  sigma*h = sum_l quots[l]*G[l] + r,
        r normalised (primitive over Q / monic mod p) unless r == 0.
        Raises _CapReached if the time cap passes."""
        G = self.G
        order = self.active
        dl = self.deadline
        raw = {}                 # true quotient = M * raw
        M = 1                    # cumulative scale applied to h so far
        isQ = self.field == "Q"
        ops = [] if self.ops else None   # [(idx, q, s)] : h <- s*(h - q*G[idx])
        while True:
            changed = False
            for idx in order:
                if h.is_zero():
                    break
                if dl is not None and time.perf_counter() > dl:
                    raise _CapReached()
                self._ncalls += 1
                if self._ncalls % 64 == 0 and current_rss_mb() - self._rss0 > MEM_CAP_MB:
                    raise _MemCapReached()
                q, r = divmod(h, G[idx])
                if q.is_zero():
                    continue
                qq = q * (1 / M) if M != 1 else q
                raw[idx] = raw[idx] + qq if idx in raw else qq
                h = r
                changed = True
                sc = 1
                if isQ and not h.is_zero():
                    sc = self._content_scale(h)
                    if sc != 1:
                        h = h * sc
                        M = M * sc
                if ops is not None:
                    ops.append((idx, q, sc))
            if not changed or h.is_zero():
                break
        if not h.is_zero():
            sc = self._content_scale(h)
            if sc != 1:
                h = h * sc
                M = M * sc
                if ops is not None:
                    ops.append((None, None, sc))
        quots = {l: (q * M if M != 1 else q) for l, q in raw.items()}
        self._last_ops = ops
        return h, M, quots

    def _push_pair(self, i, j):
        L = _lcm(self.LM[i], self.LM[j])
        di = sum(L) - sum(self.LM[i])
        dj = sum(L) - sum(self.LM[j])
        sg = max(self.sugar[i] + di, self.sugar[j] + dj)
        key = (i, j) if i < j else (j, i)
        self.pairs[key] = L
        self.counter += 1
        if self.strategy == "normal":
            pr = (sum(L), tuple(-x for x in reversed(L)), self.counter)
        else:
            pr = (sg, sum(L), self.counter)
        heapq.heappush(self.heap, pr + (sg, key[0], key[1]))

    def _update(self, t):
        """Gebauer-Moller UPDATE after appending basis element t
        (Becker-Weispfenning, Groebner Bases, 1993, p. 230)."""
        H = self.LM[t]
        Cn = [g for g in self.active]
        D = []
        while Cn:
            g1 = Cn.pop()
            L1 = _lcm(H, self.LM[g1])
            if _coprime(H, self.LM[g1]):
                D.append(g1)
                continue
            bad = False
            for g2 in Cn:
                if _divides(_lcm(H, self.LM[g2]), L1):
                    bad = True
                    break
            if not bad:
                for g2 in D:
                    if _divides(_lcm(H, self.LM[g2]), L1):
                        bad = True
                        break
            if not bad:
                D.append(g1)
        E = [g for g in D if not _coprime(H, self.LM[g])]
        for key in list(self.pairs.keys()):
            g1, g2 = key
            L = self.pairs[key]
            if _divides(H, L) and _lcm(self.LM[g1], H) != L and _lcm(H, self.LM[g2]) != L:
                del self.pairs[key]
        for g in E:
            self._push_pair(g, t)
        self.active = [g for g in self.active if not _divides(H, self.LM[g])] + [t]

    def _add(self, r, rec, sg):
        t = len(self.G)
        self.G.append(r)
        self.LM.append(tuple(int(e) for e in r.monoms()[0]))
        self.sugar.append(sg)
        self.trace.append(rec)
        self._update(t)
        self.max_basis = max(self.max_basis, len(self.active))

    def _check_caps(self, t0):
        if self.step_cap is not None and self.steps >= self.step_cap:
            self.status = "cap_steps"; return True
        if self.time_cap is not None and time.perf_counter() - t0 > self.time_cap:
            self.status = "cap_time"; return True
        return False

    def run(self):
        t0 = time.perf_counter()
        self.deadline = None if self.time_cap is None else t0 + self.time_cap
        try:
            return self._run(t0)
        except _CapReached:
            self.status = "cap_time"
            return self.status
        except (_MemCapReached, MemoryError):
            self.status = "cap_mem"
            self.G = []; self.trace = []
            return self.status

    def _run(self, t0):
        order = sorted(range(len(self.inputs)),
                       key=lambda i: (self.inputs[i].total_degree(),
                                      tuple(int(e) for e in self.inputs[i].monoms()[0])))
        for gi in order:
            f = self.inputs[gi]
            if f.is_zero():
                continue
            if not self.reduce_inputs:
                if f.is_constant():
                    # same record shape as below: (..., quots, constant, ops)
                    self.final = ("G", gi, 1, {}, f, [])
                    self.status = "kill"; return self.status
                sc = self._content_scale(f)
                self._add(f * sc, ("G", gi, sc, {}, [(None, None, sc)]), f.total_degree())
                continue
            r, sigma, quots = self._reduce(f)
            self.steps += 1
            if r.is_zero():
                continue
            if r.is_constant():
                self.final = ("G", gi, sigma, quots, r, self._last_ops)
                self.status = "kill"; return self.status
            self._add(r, ("G", gi, sigma, quots, self._last_ops), f.total_degree())
            if self._check_caps(t0):
                return self.status
        while self.heap:
            *_, sg, i, j = heapq.heappop(self.heap)
            if (i, j) not in self.pairs:
                continue
            L = self.pairs.pop((i, j))
            mi = self._term(tuple(a - b for a, b in zip(L, self.LM[i])))
            mj = self._term(tuple(a - b for a, b in zip(L, self.LM[j])))
            lci = self.G[i].leading_coefficient()
            lcj = self.G[j].leading_coefficient()
            # S = lcj*mi*G[i] - lci*mj*G[j]  (cancels the leading terms, stays integral)
            mi = mi * lcj
            mj = mj * lci
            S = mi * self.G[i] - mj * self.G[j]
            r, sigma, quots = self._reduce(S)
            self.steps += 1
            if not r.is_zero():
                self.max_terms = max(self.max_terms, len(r))
                if r.is_constant():
                    self.final = ("S", i, j, mi, mj, sigma, quots, r, self._last_ops)
                    self.status = "kill"; return self.status
                self._add(r, ("S", i, j, mi, mj, sigma, quots, self._last_ops), sg)
            if self._check_caps(t0):
                return self.status
        self.status = "gb_complete"
        return self.status

    def certificate(self):
        """After a kill: cofactors c_k of the INPUT polynomials with
        sum_k c_k * inputs[k] = 1 (field Q), computed by walking the trace
        backwards.  Only elements that were actually used get expanded."""
        assert self.status == "kill"
        coef, cin = {}, {}
        def add(dct, key, val):
            if val.is_zero():
                return
            if key in dct:
                v = dct[key] + val
                if v.is_zero():
                    del dct[key]
                else:
                    dct[key] = v
            else:
                dct[key] = val
        fin = self.final
        c = fin[-2].leading_coefficient()
        inv = 1 / c if self.field == "Q" else c ** -1
        # sigma*X = sum quots*G + c   =>   1 = (sigma/c) X - sum (quots/c) G
        if fin[0] == "G":
            _, gi, sigma, quots, _, _ = fin
            add(cin, gi, self.ctx.constant(sigma * inv))
        else:
            _, i, j, mi, mj, sigma, quots, _, _ = fin
            add(coef, i, mi * (sigma * inv))
            add(coef, j, -(mj * (sigma * inv)))
        for l, q in quots.items():
            add(coef, l, -(q * inv))
        for t in range(len(self.G) - 1, -1, -1):
            if t not in coef:
                continue
            a = coef.pop(t)
            if len(a) > CERT_TERM_CAP or (t % 8 == 0 and current_rss_mb() - self._rss0 > MEM_CAP_MB):
                raise CertificateTooLarge()
            rec = self.trace[t]
            # G[t] = sigma*X - sum quots*G
            if rec[0] == "G":
                _, gi, sigma, quots, _ = rec
                add(cin, gi, a * sigma)
            else:
                _, i, j, mi, mj, sigma, quots, _ = rec
                add(coef, i, a * (mi * sigma))
                add(coef, j, -(a * (mj * sigma)))
            for l, q in quots.items():
                add(coef, l, -(a * q))
        assert not coef
        return cin


def _int_poly_json(p, mult):
    """p (fmpq_mpoly) times the integer mult must have integer coefficients;
    returns [[exponents], "coefficient"] pairs."""
    out = []
    for mon, cf in zip(p.monoms(), p.coeffs()):
        num = int(cf.p) * mult
        q = int(cf.q)
        assert num % q == 0
        out.append([[int(e) for e in mon], str(num // q)])
    return out


def _den_lcm(p):
    from math import lcm
    d = 1
    for cf in p.coeffs():
        d = lcm(d, int(cf.q))
    return d


def chain_certificate_json(pstr, descs, B):
    """Straight-line (chain) form of a kill certificate, all integers.
    Every step defines a new element H by
        Bt * H = sum over refs of  P_ref * ref
    where ref is an input equation ("f", k) or an earlier element ("e", m),
    and Bt != 0 is an integer, P_ref integer polynomials; the division by Bt
    is exact.  One step per single division of the Groebner computation, so
    the integers stay small.  The last element is a nonzero constant.
    Only what the final constant depends on is kept."""
    from math import gcd, lcm
    import flint
    assert B.status == "kill"
    fin = B.final
    def refs(rec):
        ops = rec[-1] if rec is not fin else fin[-1]
        r = [i for (i, q, sc) in ops if i is not None]
        if rec[0] == "S":
            r += [rec[1], rec[2]]
        return r
    need = set()
    stack = list(refs(fin))
    while stack:
        t = stack.pop()
        if t in need:
            continue
        need.add(t)
        stack.extend(refs(B.trace[t]))
    order = sorted(need)
    used_inputs = sorted({B.trace[t][1] for t in order if B.trace[t][0] == "G"}
                         | ({fin[1]} if fin[0] == "G" else set()))
    inid = {k: a for a, k in enumerate(used_inputs)}
    def dj(d):
        if d[0] == "RAB":
            return ["RAB"]
        if d[0] == "RABQ":
            return ["RABQ", [list(f) for f in d[1]]]
        return ["M", list(d[1]), list(d[2])]
    steps = []
    elem_of = {}          # basis index -> chain element id
    stats = {"terms": 0, "bits": 0}
    def ipoly(p, mult):
        out = []
        for mon, cf in zip(p.monoms(), p.coeffs()):
            num = int(cf.p) * mult
            q = int(cf.q)
            assert num % q == 0
            v = num // q
            stats["bits"] = max(stats["bits"], v.bit_length() if v > 0 else (-v).bit_length())
            out.append([[int(e) for e in mon], v])
        return out
    def emit(Bt, items):
        """items: list of (ref, list of [mon, int]) ; divides out a common gcd."""
        g = Bt
        for _, terms in items:
            for _, c in terms:
                g = gcd(g, c)
                if g == 1:
                    break
        if g > 1:
            Bt //= g
            items = [(r, [[m, c // g] for m, c in terms]) for r, terms in items]
        stats["bits"] = max(stats["bits"], Bt.bit_length())
        js = []
        for r, terms in items:
            stats["terms"] += len(terms)
            js.append([r, [[m, str(c)] for m, c in terms]])
        steps.append(["L", str(Bt), js])
        return len(steps) - 1
    def expand(rec, ops):
        if rec[0] == "G":
            cur = emit(1, [(["f", inid[rec[1]]], [[[0] * B.ctx.nvars(), 1]])])
        else:
            _, i, j, mi, mj = rec[:5]
            cur = emit(1, [(["e", elem_of[i]], ipoly(mi, 1)), (["e", elem_of[j]], ipoly(-mj, 1))])
        for (idx, q, sc) in ops:
            scq = flint.fmpq(sc)
            a, b = int(scq.p), int(scq.q)
            if idx is None:
                cur = emit(b, [(["e", cur], [[[0] * B.ctx.nvars(), a]])])
                continue
            d = _den_lcm(q)
            cur = emit(b * d, [(["e", cur], [[[0] * B.ctx.nvars(), a * d]]),
                               (["e", elem_of[idx]], ipoly(-q, a * d))])
        return cur
    for t in order:
        rec = B.trace[t]
        elem_of[t] = expand(rec, rec[-1])
    expand(fin, fin[-1])
    obj = {"pattern": pstr, "format": "chain", "gens": [dj(descs[k]) for k in used_inputs], "steps": steps}
    txt = json.dumps(obj, separators=(",", ":"))
    return txt, stats["terms"], stats["bits"], len(steps)


def certificate_to_json(pstr, descs, cin):
    """Integer form: D and integer cofactors with sum c_k f_k = D."""
    from math import lcm
    den = 1
    for k, p in cin.items():
        for cf in p.coeffs():
            den = lcm(den, int(cf.q))
    terms = []
    nterms = 0
    maxbits = den.bit_length()
    for k in sorted(cin.keys()):
        p = cin[k]
        if p.is_zero():
            continue
        lst = []
        for mon, cf in zip(p.monoms(), p.coeffs()):
            v = int(cf.p) * (den // int(cf.q))
            maxbits = max(maxbits, abs(v).bit_length())
            lst.append([[int(e) for e in mon], str(v)])
        nterms += len(lst)
        d = descs[k]
        if d[0] == "RAB":
            dj = ["RAB"]
        elif d[0] == "RABQ":
            dj = ["RABQ", [list(f) for f in d[1]]]
        else:
            dj = ["M", list(d[1]), list(d[2])]
        terms.append([dj, lst])
    obj = {"pattern": pstr, "D": str(den), "cof": terms}
    return json.dumps(obj, separators=(",", ":")), nterms, maxbits


def task_buch(pstr, field="Q", time_cap=60.0, step_cap=None, want_cert=True, prime=None):
    """Engine B on one pattern.  For field 'Q' and a kill, also returns the
    certificate (JSON text).  The certificate is NOT checked here; checking is
    done by p03_cert_check.py (separate code)."""
    t0 = time.perf_counter()
    ctx, descs, polys = build_system(pstr, field, prime)
    tb = time.perf_counter() - t0
    B = Buchberger(ctx, polys, field, time_cap=time_cap, step_cap=step_cap)
    st = B.run()
    t1 = time.perf_counter()
    res = {"status": st, "t": t1 - t0, "t_build": tb, "steps": B.steps,
           "ngens": len(polys), "basis": len(B.G), "max_active": B.max_basis,
           "max_terms": B.max_terms}
    if st == "kill" and field == "Q" and want_cert:
        try:
            cin = B.certificate()
        except CertificateTooLarge:
            res["status"] = "kill_cert_too_large"
            return res
        txt, nterms, maxbits = certificate_to_json(pstr, descs, cin)
        res["t_cert"] = time.perf_counter() - t1
        res["cert"] = txt
        res["cert_terms"] = nterms
        res["cert_bits"] = maxbits
        res["cert_bytes"] = len(txt)
        res["cert_gens_used"] = len(json.loads(txt)["cof"])
    return res


def task_buch_cert(pstr, time_cap=60.0, step_cap=None):
    """Engine B over Q; if it reports a kill, run the INDEPENDENT checker
    (p03_cert_check.py) on the JSON text of the certificate.  The caller must
    treat the pattern as killed only if 'cert_ok' is True."""
    import p03_cert_check
    res = task_buch(pstr, "Q", time_cap=time_cap, step_cap=step_cap, want_cert=True)
    if res["status"] == "kill":
        t0 = time.perf_counter()
        ok, msg = p03_cert_check.verify_certificate_text(res["cert"])
        res["t_check"] = time.perf_counter() - t0
        res["cert_ok"] = bool(ok)
        res["check_msg"] = msg
    return res


def task_check_cert(cert_txt):
    """Run the independent checker (p03_cert_check.py) on one certificate."""
    import p03_cert_check
    t0 = time.perf_counter()
    ok, msg = p03_cert_check.verify_certificate_text(cert_txt)
    return {"ok": ok, "msg": msg, "t_check": time.perf_counter() - t0}


TASKS = {"flint_naive": task_flint_naive, "buch": task_buch, "buch_cert": task_buch_cert,
         "check_cert": task_check_cert}


# ---------------------------------------------------------------------------
# 4. Windows-safe worker pool with hard timeouts
# ---------------------------------------------------------------------------

def _worker_main(conn, extra_path, memcfg=None):
    """Body of a worker process.  Receives (task_id, task_name, kwargs);
    sends back (task_id, result_dict).  memcfg = (task growth cap, pool kill
    limit, recycle limit) in MB, set by the pool from the run's RAM budget."""
    global MEM_CAP_MB, POOL_MEM_KILL_MB, RECYCLE_MB
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    if memcfg is not None:
        MEM_CAP_MB, POOL_MEM_KILL_MB, RECYCLE_MB = memcfg
    set_low_priority()
    while True:
        try:
            msg = conn.recv()
        except EOFError:
            break
        if msg is None:
            break
        tid, name, kw = msg
        rss0 = current_rss_mb()
        try:
            res = TASKS[name](**kw)
        except MemoryError:
            res = {"status": "error", "error": "MemoryError"}
        except Exception as e:
            res = {"status": "error", "error": repr(e)[:300]}
        cur = current_rss_mb()
        res["peak_mb"] = peak_rss_mb()       # lifetime peak of this worker process
        res["rss_start_mb"] = rss0
        res["rss_end_mb"] = cur
        res["pid"] = os.getpid()
        res["recycle"] = cur > RECYCLE_MB
        try:
            conn.send((tid, res))
        except Exception:
            break
        if res["recycle"]:
            break          # exit; the pool starts a fresh worker (returns memory to the OS)


class Pool:
    """nworkers spawn-started processes.  Each task gets a hard wall-clock
    timeout; a worker that exceeds it is terminated and replaced, and the
    task is reported as {'status': 'hard_timeout'}."""

    def __init__(self, nworkers, here):
        import multiprocessing as mp
        self.mp = mp.get_context("spawn")
        self.n = nworkers
        self.here = here
        self.workers = [None] * nworkers
        self.restarts = 0
        self.recycled = 0
        self.mem_max = 0.0
        for w in range(nworkers):
            self._start(w)

    def _start(self, w):
        parent, child = self.mp.Pipe()
        p = self.mp.Process(target=_worker_main, args=(child, self.here, memory_config()), daemon=True)
        p.start()
        child.close()
        self.workers[w] = {"proc": p, "conn": parent, "task": None, "t0": None, "limit": None}

    def _mem_check(self, w):
        """True if worker w uses more than POOL_MEM_KILL_MB (checked about once a second)."""
        W = self.workers[w]
        now = time.time()
        if now - W.get("mem_t", 0) < 1.0:
            return False
        W["mem_t"] = now
        m = rss_of_pid_mb(W["proc"].pid)
        W["mem_max"] = max(W.get("mem_max", 0), m)
        W["task_mem"] = max(W.get("task_mem", -1.0), m)
        self.mem_max = max(self.mem_max, m)
        return m > POOL_MEM_KILL_MB

    def _kill(self, w, count=True):
        W = self.workers[w]
        try:
            W["proc"].terminate()
            W["proc"].join(5)
        except Exception:
            pass
        try:
            W["conn"].close()
        except Exception:
            pass
        if count:
            self.restarts += 1
        else:
            self.recycled += 1
        self._start(w)

    def run(self, tasks, on_result, progress_every=60.0, progress_fn=None):
        """tasks: list of (task_id, task_name, kwargs, hard_timeout_seconds).
        on_result(task_id, result) is called in the main process."""
        from multiprocessing.connection import wait
        pending = list(reversed(tasks))
        busy = 0
        last = time.time()
        while pending or busy:
            for w in range(self.n):
                W = self.workers[w]
                if W["task"] is None and pending:
                    tid, name, kw, lim = pending.pop()
                    try:
                        W["conn"].send((tid, name, kw))
                    except Exception:
                        self._kill(w); pending.append((tid, name, kw, lim)); continue
                    W["task"] = (tid, name, kw, lim)
                    W["t0"] = time.time()
                    W["task_mem"] = -1.0
                    W["mem_t"] = time.time()      # first memory sample about 1 s after the start
                    busy += 1
            conns = [self.workers[w]["conn"] for w in range(self.n) if self.workers[w]["task"] is not None]
            ready = wait(conns, timeout=0.5) if conns else []
            for w in range(self.n):
                W = self.workers[w]
                if W["task"] is None:
                    continue
                if W["conn"] in ready:
                    try:
                        tid, res = W["conn"].recv()
                    except Exception:
                        tid = W["task"][0]
                        res = {"status": "error", "error": "worker died"}
                        self._kill(w)
                        W = self.workers[w]
                    res.setdefault("wall", time.time() - (W["t0"] or time.time()))
                    # memory of this task: max of the pool's 1-second samples and the worker's end value
                    res["task_mem_mb"] = max(W.get("task_mem", -1.0), res.get("rss_end_mb", -1.0))
                    W["task"] = None
                    busy -= 1
                    if res.get("recycle"):
                        self._kill(w, count=False)
                    on_result(tid, res)
                elif self._mem_check(w):
                    tid = W["task"][0]
                    el = time.time() - W["t0"]
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "hard_mem", "t": el, "wall": el, "task_mem_mb": W.get("task_mem", -1.0)})
                elif time.time() - W["t0"] > W["task"][3]:
                    tid = W["task"][0]
                    el = time.time() - W["t0"]
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "hard_timeout", "t": el, "wall": el, "task_mem_mb": W.get("task_mem", -1.0)})
                elif not W["proc"].is_alive():
                    tid = W["task"][0]
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "error", "error": "worker died"})
            if progress_fn is not None and time.time() - last >= progress_every:
                last = time.time()
                progress_fn()

    def close(self):
        for W in self.workers:
            try:
                W["conn"].send(None)
            except Exception:
                pass
        for W in self.workers:
            try:
                W["proc"].join(3)
                if W["proc"].is_alive():
                    W["proc"].terminate()
            except Exception:
                pass


def default_workers():
    c = os.cpu_count() or 2
    return max(1, c - 1)


class Checkpoint:
    """Append-only JSONL file of finished task results (resumable runs)."""
    def __init__(self, path):
        self.path = path
        self.done = {}
        if os.path.exists(path):
            with open(path, "r", encoding="ascii") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue          # a half-written last line after a crash
                    self.done[obj["id"]] = obj["res"]
        self.f = open(path, "a", encoding="ascii")
        self.nw = 0
    def add(self, tid, res):
        self.done[tid] = res
        self.f.write(json.dumps({"id": tid, "res": res}, separators=(",", ":")) + "\n")
        self.nw += 1
        self.f.flush()
        if self.nw % 50 == 0:
            try:
                os.fsync(self.f.fileno())
            except Exception:
                pass
    def close(self):
        try:
            self.f.flush(); os.fsync(self.f.fileno())
        except Exception:
            pass
        self.f.close()


# ---------------------------------------------------------------------------
# 5. Exact positive-control point sets
# ---------------------------------------------------------------------------

def eis_norm(a, b):
    """Norm of the Eisenstein integer a + b*w (w = exp(2 pi i/3)):
    |a + b w|^2 = a^2 - a b + b^2 (exact integer)."""
    return a * a - a * b + b * b


def eis_sq(p, q):
    return eis_norm(p[0] - q[0], p[1] - q[1])


def gauss_sq(p, q):
    return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2


def regular_polygon_pattern(N, centre=False):
    """Pattern of the regular N-gon (optionally with its centre).
    Exactness [PROVED-HERE]: the chord between vertices i, j has length
    2R sin(k pi/N), k = min(|i-j|, N-|i-j|) in 1..floor(N/2); sin is strictly
    increasing on (0, pi/2], so distinct k give distinct lengths.  The centre
    is at distance R, and 2R sin(k pi/N) = R iff k pi/N = pi/6 iff N = 6k.
    So equal colours <=> equal exact distances, with no numerics."""
    pts = list(range(N)) + (["c"] if centre else [])
    def key(a, b):
        if a == "c" or b == "c":
            if N % 6 == 0:
                return ("k", N // 6)
            return ("R",)
        k = abs(a - b)
        k = min(k, N - k)
        return ("k", k)
    return pts, key


def hexagram_centre():
    """H13: centre + 6 units + 6 Eisenstein integers of norm 3 (exact)."""
    units = [(1, 0), (0, 1), (-1, -1), (-1, 0), (0, -1), (1, 1)]
    norm3 = [(2, 1), (1, 2), (-1, 1), (-2, -1), (-1, -2), (1, -1)]
    return [(0, 0)] + units + norm3


def lattice_patch(R2, kind="eis"):
    """All lattice points with norm <= R2 (Eisenstein or Gaussian integers)."""
    from math import isqrt
    pts = []
    r = isqrt(R2) + 3           # loop bound only; membership is decided exactly
    for a in range(-2 * r, 2 * r + 1):
        for b in range(-2 * r, 2 * r + 1):
            nrm = eis_norm(a, b) if kind == "eis" else a * a + b * b
            if nrm <= R2:
                pts.append((a, b))
    return pts


# The 12-point 5-distance set found by an exact search in the Eisenstein
# lattice (squared distances {1, 3, 4, 7, 9}); coordinates (a, b) = a + b*w.
E12_FIVE = [(0, 0), (-3, -3), (-3, -2), (-3, -1), (-2, -3), (-2, -2), (-2, -1),
            (-2, 0), (-1, -2), (-1, -1), (-1, 0), (0, -1)]


def _random_lattice_sets(kind, rng, count, max_dist=6, min_size=7, R2=13):
    """Random exact lattice subsets with <= max_dist distinct squared distances.
    Method: pick max_dist allowed squared norms at random, then grow a random
    maximal set greedily (exact integer arithmetic only)."""
    sq = eis_sq if kind == "eis" else gauss_sq
    patch = lattice_patch(R2, kind)
    allnorms = sorted({sq(p, q) for p in patch for q in patch if p != q})
    small = [x for x in allnorms if x <= 3 * R2]
    out = []
    tries = 0
    while len(out) < count and tries < 4000:
        tries += 1
        S = set(rng.sample(small[:12], max_dist))
        pts = [(0, 0)]
        cand = [p for p in patch if p != (0, 0)]
        rng.shuffle(cand)
        for p in cand:
            if all(sq(p, q) in S for q in pts):
                pts.append(p)
        if len(pts) >= min_size:
            ds = {sq(p, q) for p, q in itertools.combinations(pts, 2)}
            if len(ds) <= max_dist:
                out.append(pts)
    return out


def control_sets(seed=20261126, n_random=10):
    """Exact planar point sets with <= 6 distinct distances.
    Returns a list of (name, points, key) where key(a, b) is an exact,
    hashable representation of the squared distance."""
    import random
    sets = []
    for N in range(5, 14):
        pts, key = regular_polygon_pattern(N)
        sets.append(("R%d" % N, pts, key))
    for N in range(5, 13):
        pts, key = regular_polygon_pattern(N, centre=True)
        sets.append(("R%d+centre" % N, pts, key))
    sets.append(("H13 (hexagram+centre)", hexagram_centre(), eis_sq))
    sets.append(("E12 (12-point 5-distance lattice set)", E12_FIVE, eis_sq))
    rng = random.Random(seed)
    for t, pts in enumerate(_random_lattice_sets("eis", rng, n_random)):
        sets.append(("random triangular-lattice set #%d (%d pts)" % (t, len(pts)), pts, eis_sq))
    for t, pts in enumerate(_random_lattice_sets("gauss", rng, n_random // 2)):
        sets.append(("random square-lattice set #%d (%d pts)" % (t, len(pts)), pts, gauss_sq))
    good = []
    for name, pts, key in sets:
        nd = len({key(p, q) for p, q in itertools.combinations(pts, 2)})
        if nd <= 6:
            good.append((name, pts, key, nd))
    return good


def control_patterns(sets, n, canon_fn):
    """Distinct canonical n-point patterns of all n-subsets of the control sets.
    Returns dict canonical_vector -> name of the first set it came from."""
    out = {}
    for name, pts, key, nd in sets:
        seen_raw = set()
        for sub in itertools.combinations(pts, n):
            vec, _ = pattern_from_points(key, list(sub))
            if vec in seen_raw:
                continue
            seen_raw.add(vec)
            c = canon_fn(vec)
            if c not in out:
                out[c] = name
    return out


def canon6_via_table5(vec, table5):
    """Exact canonical form of a 6-point pattern using the 5-point table
    (table built from ALL 1205 canonical 5-point forms).  The canonical
    prefix is the smallest canonical 5-point sub-pattern; among relabellings
    achieving it we take the smallest full vector."""
    best_pre = None
    cands = []
    for j in range(6):
        others = [i for i in range(6) if i != j]
        sub = sub_pattern(vec, others)
        c, taus = table5[sub]
        if best_pre is None or c < best_pre:
            best_pre = c
            cands = [(others, taus, j)]
        elif c == best_pre:
            cands.append((others, taus, j))
    best = None
    for others, taus, j in cands:
        for tau in taus:
            order = [others[tau[a]] for a in range(5)] + [j]
            w = sub_pattern(vec, order)
            if best is None or w < best:
                best = w
    return best


# ---------------------------------------------------------------------------
# 6. Level-6 generation (orderly, table-driven canonicity test)
# ---------------------------------------------------------------------------

_GEN_CACHE = {}


def _gen6_setup(l5_strings, hereditary):
    """Per-process cache: table of all 5-point vectors, and the set L5."""
    key = (hereditary, len(l5_strings), l5_strings[0] if l5_strings else "")
    if key not in _GEN_CACHE:
        lv = orderly_levels(5, 6)
        table5 = build_canon_table(lv[5], 5)
        if hereditary:
            allowed = set(from_str(p) for p in l5_strings)
        else:
            allowed = set(lv[5])
        _GEN_CACHE.clear()
        _GEN_CACHE[key] = (table5, allowed)
    return _GEN_CACHE[key]


def children6(p, table5, allowed, s=6):
    """All canonical 6-point children of the canonical 5-point parent p whose
    six 5-point sub-patterns are all in `allowed`.

    Canonicity test (exact, no brute force): a child v = p + column is
    canonical iff every relabelling v' satisfies v' >= v.  Put point j last
    in v'; the prefix of v' is a relabelling of the sub-pattern v - j, so it
    is >= canon(v - j).  Hence: if canon(v - j) < p for some j, v is not
    canonical; if canon(v - j) > p, no relabelling with j last beats v; if
    canon(v - j) == p, we try exactly the relabellings tau that map v - j to
    p (stored in table5) and compare the full vectors."""
    k = max(p) + 1
    el6 = edge_list(6)
    idx = {}
    for j in range(6):
        others = [i for i in range(6) if i != j]
        idx[j] = (others, tuple(edge_index(others[a], others[b]) for (a, b) in edge_list(5)))
    out = []
    pre6 = p[:6]
    def full_ok(v, j, taus):
        others = idx[j][0]
        for tau in taus:
            order = [others[tau[a]] for a in range(5)] + [j]
            w = rename(tuple(v[edge_index(order[a], order[b])] for (a, b) in el6))
            if w < v:
                return False
        return True
    def rng(kk):
        return range(kk + 1) if kk < s else range(kk)
    for c0 in rng(k):
        k1 = max(k, c0 + 1)
        for c1 in rng(k1):
            k2 = max(k1, c1 + 1)
            for c2 in rng(k2):
                k3 = max(k2, c2 + 1)
                for c3 in rng(k3):
                    k4 = max(k3, c3 + 1)
                    sub4 = rename(pre6 + (c0, c1, c2, c3))      # delete point 4
                    cj4, taus4 = table5[sub4]
                    if cj4 not in allowed or cj4 < p:
                        continue
                    for c4 in rng(k4):
                        v = p + (c0, c1, c2, c3, c4)
                        good = True
                        eq = []
                        if cj4 == p:
                            eq.append((4, taus4))
                        for j in (0, 1, 2, 3):
                            sub = rename(tuple(v[t] for t in idx[j][1]))
                            cj, taus = table5[sub]
                            if cj not in allowed or cj < p:
                                good = False
                                break
                            if cj == p:
                                eq.append((j, taus))
                        if not good:
                            continue
                        eq.append((5, table5[p][1]))          # automorphisms of p
                        for j, taus in eq:
                            if not full_ok(v, j, taus):
                                good = False
                                break
                        if good:
                            out.append(v)
    return out


def task_gen6_chunk(parents, l5_strings, hereditary, out_path):
    """Generate the children of a chunk of parents and write them (atomically)
    to out_path (gzip text, one pattern per line).  Returns counts."""
    t0 = time.perf_counter()
    table5, allowed = _gen6_setup(l5_strings, hereditary)
    t1 = time.perf_counter()
    lines = []
    per = []
    for ps in parents:
        ch = children6(from_str(ps), table5, allowed)
        per.append(len(ch))
        lines.extend(to_str(v) for v in ch)
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as fo:
        with gzip.GzipFile(filename="", mode="wb", fileobj=fo, mtime=0) as g:
            g.write(("".join(x + "\n" for x in lines)).encode("ascii"))
    os.replace(tmp, out_path)
    return {"status": "ok", "count": len(lines), "per_parent": per,
            "t_setup": t1 - t0, "t": time.perf_counter() - t0}


TASKS["gen6_chunk"] = task_gen6_chunk


# ---------------------------------------------------------------------------
# 7. Level-6 pipeline: mod-p triage -> small Rabinowitsch factor set -> Q certificate
# ---------------------------------------------------------------------------

TRIAGE_PRIME = 2305843009213693951        # 2^61 - 1, a prime


def _modp_status(pstr, factors, time_cap, prime=TRIAGE_PRIME):
    ctx, descs, polys = build_system(pstr, "p", prime, factors=factors)
    B = Buchberger(ctx, polys, "p", time_cap=time_cap)
    return B.run(), B.steps


def find_small_factor_set(pstr, time_cap=2.0, prime=TRIAGE_PRIME, deadline=None):
    """Heuristic search (mod p; NOT a proof) for a short list of forbidden
    linear forms Q such that  minors + (1 + u*Q)  generates (1) mod p.
    Order: no factor; one factor; else greedy removal from the full list.
    Every test is capped at time_cap seconds and stops at the deadline
    (time.perf_counter() value); if the deadline passes, the full list of
    factors is returned (always valid)."""
    k = max(from_str(pstr)) + 1
    tests = 0
    def cap():
        if deadline is None:
            return time_cap
        return max(0.0, min(time_cap, deadline - time.perf_counter()))
    def out_of_time():
        return deadline is not None and time.perf_counter() >= deadline
    st, _ = _modp_status(pstr, [], cap(), prime); tests += 1
    if st == "kill":
        return [], tests
    for f in all_factors(k):
        if out_of_time():
            return all_factors(k), tests
        st, _ = _modp_status(pstr, [f], cap(), prime); tests += 1
        if st == "kill":
            return [f], tests
    fac = all_factors(k)
    for f in list(fac):
        if out_of_time():
            return fac, tests
        trial = [g for g in fac if g != f]
        st, _ = _modp_status(pstr, trial, cap(), prime); tests += 1
        if st == "kill":
            fac = trial
    return fac, tests


def task_pipeline6(pstr, cap_modp=60.0, cap_small=2.0, cap_q=60.0, check=True, prime=TRIAGE_PRIME,
                   budget=None, want_cert=True):
    """One system (any n >= 4) through the certified pipeline:
       (a) Buchberger modulo the prime p = 2^61-1 on the full system (triage);
       (b) if (a) says 'kill': search (mod p) for a short Rabinowitsch product Q;
       (c) Buchberger over Q on {minors, 1 + u*Q}, then a chain certificate;
       (d) the independent checker p03_cert_check.py.
    Only (d) can make a kill.  Timings of every stage are returned.
    budget: optional total seconds for (a)-(c) together (production runs);
    the per-stage caps still apply.  'status' is one of
       kill                  certificate found and accepted by the checker
       kill_unchecked        certificate found, check=False (never a kill)
       kept_gb_complete      (a) finished without a constant: almost surely
                             a survivor (mod p; keeping is always sound)
       kept_cap_time/...     (a) undecided
       kept_q_cap_time/...   (c) undecided
       kept_cert_rejected    checker rejected the certificate (RED FLAG)"""
    import p03_cert_check
    out = {}
    t0 = time.perf_counter()
    dl = None if budget is None else t0 + budget
    def stage_cap(c):
        if dl is None:
            return c
        return max(0.001, min(c, dl - time.perf_counter()))
    ctx, descs, polys = build_system(pstr, "p", prime)
    B = Buchberger(ctx, polys, "p", time_cap=stage_cap(cap_modp))
    stp = B.run()
    out["modp_status"] = stp
    out["t_modp"] = time.perf_counter() - t0
    out["modp_steps"] = B.steps
    if stp != "kill":
        out["status"] = "kept_" + stp
        out["t"] = time.perf_counter() - t0
        return out
    t1 = time.perf_counter()
    fac, ntests = find_small_factor_set(pstr, cap_small, prime, deadline=dl)
    out["t_small"] = time.perf_counter() - t1
    out["factors"] = [list(f) for f in fac]
    out["small_tests"] = ntests
    t2 = time.perf_counter()
    ctxq, dq, pq = build_system(pstr, "Q", factors=fac)
    BQ = Buchberger(ctxq, pq, "Q", time_cap=stage_cap(cap_q), strategy="normal", reduce_inputs=False)
    stq = BQ.run()
    out["q_status"] = stq
    out["q_steps"] = BQ.steps
    out["t_q"] = time.perf_counter() - t2
    if stq != "kill":
        out["status"] = "kept_q_" + stq
        out["t"] = time.perf_counter() - t0
        return out
    t3 = time.perf_counter()
    txt, nterms, maxbits, nsteps = chain_certificate_json(pstr, dq, BQ)
    out["cert_steps"] = nsteps
    out["t_cert"] = time.perf_counter() - t3
    out["cert_terms"] = nterms
    out["cert_bits"] = maxbits
    out["cert_bytes"] = len(txt)
    out["cert_gz_bytes"] = len(gzip.compress(txt.encode("ascii"), 6))
    if want_cert:
        out["cert"] = txt
    if check:
        t4 = time.perf_counter()
        ok, msg = p03_cert_check.verify_certificate_text(txt)
        out["t_check"] = time.perf_counter() - t4
        out["cert_ok"] = bool(ok)
        out["status"] = "kill" if ok else "kept_cert_rejected"
        if not ok:
            out["check_msg"] = msg
    else:
        out["status"] = "kill_unchecked"
    out["t"] = time.perf_counter() - t0
    return out


TASKS["pipeline6"] = task_pipeline6
