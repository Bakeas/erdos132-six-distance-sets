# -*- coding: utf-8 -*-
"""
p05_gen.py   (Erdos #132, worker prompt P05, task T1)  --  general generator: level n from L_{n-1}

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
Input: a list L of canonical (n-1)-point colour patterns (for example the kept
level-6 list L6).  Output: C_n(L), every canonical n-point pattern with at most
6 colours ALL of whose (n-1)-point sub-patterns are in L (heredity, SzO
Lemma 7).  This is "orderly generation" (Read; Kaski-Ostergard): every
canonical pattern v has exactly one parent, its first n-1 points, so each
child is produced once, from its parent p = v minus the last point, by
appending a new column of colours.

How it is fast (no canonical forms in the hot loop):
  * Relabelling table T_{n-1}: for every member of L and every one of the
    (n-1)! orders of its points, the relabelled vector renamed by first
    appearance, packed into one 64-bit integer (3 bits per entry).  Sorted,
    with the index of the member it belongs to.  A sub-pattern is in L iff
    its packed vector is in the table (one binary search) -- and the table
    also tells WHICH member it is, i.e. its canonical form.
  * Early pruning: while the new column is filled entry by entry, the
    sub-pattern on {0, ..., m-1, new} is already complete; it must occur as a
    sub-pattern of some member of L (the "shadow" tables, which are just the
    prefixes of the table keys).  After n-2 entries it is a full (n-1)-point
    sub-pattern and is looked up in T_{n-1} itself.
  * Canonicity (exact criterion, see children6 in p03_core.py): the child v is
    canonical iff for every point j, canon(v - j) >= p, and in the tie case
    canon(v - j) = p every relabelling with j last gives a vector >= v.
    Ties with j = the new point are handled with the automorphisms of p;
    other ties by trying all (n-1)! relabellings that put j last.
  * numpy, worker processes (spawn start, BELOW_NORMAL priority), chunks of
    parents with atomic chunk files; resumable with the same command.

Commands (Anaconda Prompt, env c7, in the P05 folder):
    python p05_gen.py --input L6.txt --out gen7              level 7 from L6 (P06; after GO)
    python p05_gen.py --input L6.txt --out gen7 --status     progress (read-only)
    python p05_gen.py --input L6.txt --out gen7 --controls controls7.txt   + the fatal control check
Options: --workers N (default 7), --ram-gb G (default 7), --chunk K (parents per task),
         --name NAME (output file name stem, default C<n>).
Output (in the --out folder): C<n>.txt.gz (+ .content.sha256), perparent<n>.tsv, p05_gen.log.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, gzip, hashlib, argparse, itertools, collections
from math import comb, factorial

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np
import p05_util as U

NCOL = 6                         # at most 6 colours (distances)
TABLE_ROWS = 1_000_000           # relabelled vectors per block when the table is built (memory bound)


class Fatal(Exception):
    pass


# ---------------------------------------------------------------------------
# 1. pattern basics (vectors are numpy int8 rows, column order (0,1),(0,2),(1,2),(0,3),...)
# ---------------------------------------------------------------------------

def eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def edges(n):
    return [(i, j) for j in range(1, n) for i in range(j)]


def npoints(L):
    n = 1
    while comb(n, 2) < L:
        n += 1
    if comb(n, 2) != L:
        raise ValueError("pattern length %d is not C(n,2)" % L)
    return n


def to_arr(strings):
    if not strings:
        return np.zeros((0, 0), np.int8)
    a = np.frombuffer("".join(strings).encode("ascii"), dtype=np.uint8).reshape(len(strings), len(strings[0]))
    return (a - 48).astype(np.int8)


def to_strings(arr):
    if len(arr) == 0:
        return []
    b = (arr.astype(np.uint8) + 48).tobytes()
    L = arr.shape[1]
    return [b[i * L:(i + 1) * L].decode("ascii") for i in range(len(arr))]


def rename_rows(X, init=None, k0=0):
    """First-appearance renaming of every row of X (values 0..5).
    init: optional length-6 map (old colour -> new colour, -1 = not yet named),
    shared by all rows, with k0 colours already named.  Returns (renamed, number of colours)."""
    N, L = X.shape
    if init is None:
        M = np.full((N, NCOL), -1, np.int8)
    else:
        M = np.tile(np.asarray(init, np.int8), (N, 1))
    cnt = np.full(N, k0, np.int8)
    out = np.empty((N, L), np.int8)
    rows = np.arange(N)
    for t in range(L):
        c = X[:, t]
        m = M[rows, c]
        new = m < 0
        if new.any():
            rn = rows[new]
            M[rn, c[new]] = cnt[new]
            m = np.where(new, cnt, m)
            cnt = cnt + new.astype(np.int8)
        out[:, t] = m
    return out, cnt


def weights(L):
    return np.array([1 << (3 * (L - 1 - t)) for t in range(L)], dtype=np.int64)


def encode(X):
    """Pack rows (values < 8) into int64 keys, first entry most significant (key order = lex order)."""
    if X.shape[1] == 0:
        return np.zeros(len(X), np.int64)
    return (X.astype(np.int64) * weights(X.shape[1])).sum(axis=1)


def lex_less(A, B):
    """Row-wise: A[r] < B[r] lexicographically (A, B same shape, or B one row)."""
    B = np.broadcast_to(B, A.shape)
    d = A != B
    has = d.any(axis=1)
    first = d.argmax(axis=1)
    r = np.arange(len(A))
    return has & (A[r, first] < B[r, first])


# ---------------------------------------------------------------------------
# 2. the relabelling table
# ---------------------------------------------------------------------------

def perm_edge_maps(m):
    """(m!, C(m,2)) array: row for perm P gives, for each edge (a,b) of the relabelled
    pattern, the index of the old edge (P[a], P[b])  (new point a = old point P[a])."""
    el = edges(m)
    return np.array([[eidx(P[a], P[b]) for (a, b) in el] for P in itertools.permutations(range(m))], dtype=np.int16)


def build_table(Lv, m, log=print):
    """Lv: (M, C(m,2)) int8 array of canonical patterns, SORTED.  Returns (keys, idx):
    the sorted distinct packed first-appearance vectors of all relabellings, and
    for each the index of the member whose orbit it is in.
    Fatal if a member is not canonical, or two members share an orbit."""
    PM = perm_edge_maps(m)
    nperm = len(PM)
    E = Lv.shape[1]
    ks, ids = [], []
    own = encode(Lv)
    block = max(1, TABLE_ROWS // nperm)
    for s in range(0, len(Lv), block):
        blk = Lv[s:s + block]
        W = blk[:, PM].reshape(-1, E)
        R, _ = rename_rows(W)
        k = encode(R).reshape(len(blk), nperm)
        mn = k.min(axis=1)
        bad = np.nonzero(mn != own[s:s + len(blk)])[0]
        if len(bad):
            raise Fatal("input pattern %s is not canonical (its orbit has a smaller vector)"
                        % to_strings(blk[bad[:1]])[0])
        ku = [np.unique(row) for row in k]
        for i, row in enumerate(ku):
            ks.append(row)
            ids.append(np.full(len(row), s + i, np.int32))
    keys = np.concatenate(ks) if ks else np.zeros(0, np.int64)
    idx = np.concatenate(ids) if ids else np.zeros(0, np.int32)
    del ks, ids
    order = np.argsort(keys, kind="stable")
    keys = keys[order]
    idx = idx[order]
    del order
    if len(keys) > 1:
        dup = np.nonzero(keys[1:] == keys[:-1])[0]
        if len(dup):
            raise Fatal("two input patterns lie in the same orbit (members %d and %d)" % (idx[dup[0]], idx[dup[0] + 1]))
    return keys, idx


def lookup(keys, idx, q):
    """Member index of each packed vector in q, or -1."""
    if len(keys) == 0:
        return np.full(len(q), -1, np.int64)
    pos = np.searchsorted(keys, q)
    pos = np.minimum(pos, len(keys) - 1)
    found = keys[pos] == q
    return np.where(found, idx[pos].astype(np.int64), -1)


def shadow(keys, E, s):
    """Sorted packed first-appearance vectors of all s-point sub-patterns (any order of
    any s points) of the members: the prefixes of length C(s,2) of the table vectors."""
    return np.unique(keys >> (3 * (E - comb(s, 2))))


def in_sorted(sorted_arr, q):
    if len(sorted_arr) == 0:
        return np.zeros(len(q), bool)
    pos = np.minimum(np.searchsorted(sorted_arr, q), len(sorted_arr) - 1)
    return sorted_arr[pos] == q


# ---------------------------------------------------------------------------
# 3. children of one parent
# ---------------------------------------------------------------------------

class Gen:
    """Everything needed to generate children of members of L (an (n-1)-point list)."""

    def __init__(self, Lv, keys, idx, n):
        self.Lv, self.keys, self.idx, self.n = Lv, keys, idx, n
        self.m = n - 1                                  # points of a parent
        self.E = comb(self.m, 2)
        self.shadows = {s: shadow(keys, self.E, s) for s in range(3, self.m)}
        # j-last relabelling maps of a child (for tie checks): for each j, all orders (perm of others) + [j]
        En = comb(n, 2)
        el = edges(n)
        self.tie_maps = {}
        for j in range(n - 1):
            others = [i for i in range(n) if i != j]
            maps = []
            for P in itertools.permutations(others):
                order = list(P) + [j]
                maps.append([eidx(order[a], order[b]) for (a, b) in el])
            self.tie_maps[j] = np.array(maps, dtype=np.int16)
        # for j < n-1: positions (in the parent vector) of p - j, and the column indices without j
        self.sub_idx = {}
        elm1 = edges(self.m - 1)
        for j in range(self.m):
            others = [i for i in range(self.m) if i != j]
            self.sub_idx[j] = (np.array([eidx(others[a], others[b]) for (a, b) in elm1], dtype=np.int16),
                               np.array(others, dtype=np.int16))
        self.perms_m = list(itertools.permutations(range(self.m)))
        self.PM = perm_edge_maps(self.m)
        self.stats = collections.Counter()

    @staticmethod
    def _prefix_map(vec):
        """Renaming map of a vector (first appearance), as a length-6 array, and its colour count."""
        mp = np.full(NCOL, -1, np.int8)
        k = 0
        for c in vec:
            if mp[c] < 0:
                mp[c] = k
                k += 1
        return mp, k

    def automorphisms(self, p):
        """[(sigma, colour map)] for every relabelling sigma != id with rename(p o sigma) = p."""
        W = p[self.PM]                                  # (m!, E)
        R, _ = rename_rows(W)
        hit = np.nonzero((R == p).all(axis=1))[0]
        out = []
        for h in hit:
            sigma = self.perms_m[h]
            if list(sigma) == list(range(self.m)):
                continue
            mp, _ = self._prefix_map(W[h])
            out.append((np.array(sigma, dtype=np.int16), mp))
        return out

    def children(self, r):
        """All children of member r of L, as a sorted (N, C(n,2)) int8 array."""
        n, m = self.n, self.m
        p = np.asarray(self.Lv[r])
        k = int(p.max()) + 1
        empty = np.zeros((0, comb(n, 2)), np.int8)
        cols = np.zeros((1, 0), np.int8)                # the new column, entry t = colour of edge (t, new)
        kk = np.array([k], np.int8)                     # colours used so far by the child
        st = self.stats
        tie_last = np.zeros(1, bool)                    # per row: canon(v - (m-1)) == p (set at level s == m)
        for t in range(m):                              # choose entry c_t
            reps, kks, tls = [], [], []
            for c in range(NCOL):
                ok = (c < kk) | ((c == kk) & (kk < NCOL))       # an old colour, or the next new one
                if ok.any():
                    sel = np.nonzero(ok)[0]
                    reps.append(np.concatenate([cols[sel], np.full((len(sel), 1), c, np.int8)], axis=1))
                    kks.append(np.where(kk[sel] == c, kk[sel] + 1, kk[sel]).astype(np.int8))
                    tls.append(tie_last[sel])
            cols = np.concatenate(reps)
            kk = np.concatenate(kks)
            tie_last = np.concatenate(tls)
            mm = t + 1                                  # entries chosen
            s = mm + 1                                  # points of the complete sub-pattern {0..mm-1, new}
            st["rows_level%d" % mm] += len(cols)
            if 3 <= s <= m:
                pre = p[:comb(mm, 2)]
                mp, kp = self._prefix_map(pre)
                tail, _ = rename_rows(cols, mp, kp)
                q = (encode(mp[pre][None, :])[0] << np.int64(3 * mm)) | encode(tail)    # (pre is already first-appearance)
                if s < m:                               # must be a sub-pattern of some member of L
                    keep = in_sorted(self.shadows[s], q)
                else:                                   # s == m: this is v - (m-1); look it up in T_{n-1}
                    who = lookup(self.keys, self.idx, q)
                    keep = who >= r                     # in L and canon(v - j) >= p
                    tie_last = who == r
                cols, kk, tie_last = cols[keep], kk[keep], tie_last[keep]
                if len(cols) == 0:
                    return empty
        # complete columns: the other sub-patterns v - j, j = 0..m-2 (j = m-1 was done above; j = m is p)
        ties = {m - 1: tie_last}
        keep = np.ones(len(cols), bool)
        for j in range(m - 1):
            pidx, oth = self.sub_idx[j]
            pre = p[pidx]
            mp, kp = self._prefix_map(pre)
            tail, _ = rename_rows(cols[:, oth], mp, kp)
            q = (encode(mp[pre][None, :])[0] << np.int64(3 * (m - 1))) | encode(tail)   # prefix renamed too
            who = lookup(self.keys, self.idx, q)
            keep &= who >= r
            ties[j] = who == r
        cols = cols[keep]
        for j in ties:
            ties[j] = ties[j][keep]
        st["candidates_complete"] += len(cols)
        if len(cols) == 0:
            return empty
        # tie with j = the new point: relabellings that fix the new point and map p to p
        good = np.ones(len(cols), bool)
        auts = self.automorphisms(p)
        if auts:
            st["parents_with_automorphisms"] += 1
        for sigma, mp in auts:
            ts, _ = rename_rows(cols[:, sigma], mp, k)
            good &= ~lex_less(ts, cols)
        V = np.concatenate([np.tile(p, (len(cols), 1)), cols], axis=1)
        # other ties (canon(v - j) = p): try every relabelling that puts j last
        for j, tj in ties.items():
            for row in np.nonzero(tj & good)[0]:
                st["tie_checks"] += 1
                R, _ = rename_rows(V[row][self.tie_maps[j]])
                if lex_less(R, V[row]).any():
                    good[row] = False
        V = V[good]
        st["children"] += len(V)
        if len(V) > 1:
            V = V[np.lexsort(V.T[::-1])]
        return V


# ---------------------------------------------------------------------------
# 4. worker task and run
# ---------------------------------------------------------------------------

_CACHE = {}


def _load_gen(rundir, n):
    key = (rundir, n)
    if key not in _CACHE:
        Lv = np.load(os.path.join(rundir, "table", "Lv.npy"), mmap_mode="r")
        keys = np.load(os.path.join(rundir, "table", "keys.npy"), mmap_mode="r")
        idx = np.load(os.path.join(rundir, "table", "idx.npy"), mmap_mode="r")
        _CACHE.clear()
        _CACHE[key] = Gen(np.asarray(Lv), keys, idx, n)
    return _CACHE[key]


def task_gen_chunk(rundir, n, ci, start, end):
    """Children of members start..end-1; writes chunks/cXXXXX.txt.gz then cXXXXX.json (atomic)."""
    t0 = time.perf_counter()
    G = _load_gen(rundir, n)
    G.stats = collections.Counter()
    per = []
    lines = []
    for r in range(start, end):
        V = G.children(r)
        per.append(len(V))
        lines.extend(to_strings(V))
    cd = os.path.join(rundir, "chunks")
    raw = U.list_text(lines).encode("ascii")
    U.atomic_write_bytes(os.path.join(cd, "c%05d.txt.gz" % ci), U.gz_bytes(raw, 6))
    info = {"chunk": ci, "start": start, "end": end, "count": len(lines), "per_parent": per,
            "content_sha256": hashlib.sha256(raw).hexdigest(), "t": time.perf_counter() - t0,
            "stats": dict(G.stats)}
    U.atomic_write_json(os.path.join(cd, "c%05d.json" % ci), info)
    return {"status": "ok", "count": len(lines), "t": info["t"]}


def _gen_worker_main(conn, extra_path, memcfg=None):
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    import p03_core as C
    C.TASKS["p05_gen_chunk"] = task_gen_chunk
    C._worker_main(conn, extra_path, memcfg)


def make_pool(W):
    import p03_core as C

    class GenPool(C.Pool):
        def _start(self, w):
            parent, child = self.mp.Pipe()
            p = self.mp.Process(target=_gen_worker_main, args=(child, self.here, C.memory_config()), daemon=True)
            p.start()
            child.close()
            self.workers[w] = {"proc": p, "conn": parent, "task": None, "t0": None, "limit": None}
    return GenPool(W, HERE)


def chunk_ranges(M, chunk):
    return [(ci, s, min(M, s + chunk)) for ci, s in enumerate(range(0, M, chunk))]


def generate(input_path, rundir, workers=1, ram_gb=7.0, chunk=None, name=None, controls=None, inproc=False, quiet=False,
             header_tag="P05 T1"):
    """Run (or resume) a generation; returns (output path, content hash, count)."""
    chk = U.Checks()
    os.makedirs(os.path.join(rundir, "table"), exist_ok=True)
    os.makedirs(os.path.join(rundir, "chunks"), exist_ok=True)
    L = U.read_list(input_path)
    if not L:
        raise Fatal("empty input list")
    Llen = len(L[0])
    if any(len(s) != Llen for s in L) or any(ch not in "012345" for s in L for ch in s):
        raise Fatal("input patterns must be digit strings 0..5 of equal length")
    m = npoints(Llen)
    n = m + 1
    if 3 * comb(m, 2) > 63:
        raise Fatal("n = %d is not supported: a packed (n-1)-point vector needs %d bits > 63 (see P05_report.md, T1(h))"
                    % (n, 3 * comb(m, 2)))
    if L != sorted(L) or len(set(L)) != len(L):
        L = sorted(set(L))
        print("  (input sorted / duplicates removed: %d patterns)" % len(L))
    in_hash = U.list_hash(L)
    name = name or "C%d" % n
    print("  input: %s  (%d patterns of %d points; list content SHA-256 %s)" % (input_path, len(L), m, in_hash))
    cfgp = os.path.join(rundir, "config.json")
    if os.path.exists(cfgp):
        cfg = json.load(open(cfgp, encoding="ascii"))
        if cfg["input_content_sha256"] != in_hash:
            raise Fatal("the run folder %s belongs to another input list; use another --out" % rundir)
    else:
        cfg = {"input_content_sha256": in_hash, "n": n, "input_path": os.path.abspath(input_path),
               "chunk": chunk or max(1, min(200, len(L) // 400 + 1)), "name": name}
        U.atomic_write_json(cfgp, cfg)
    chunk = cfg["chunk"]
    # ---- table (built once, saved) ----
    tdir = os.path.join(rundir, "table")
    tinfo = os.path.join(tdir, "table.json")
    t0 = time.time()
    if os.path.exists(tinfo) and json.load(open(tinfo))["input_content_sha256"] == in_hash:
        ti = json.load(open(tinfo))
        print("  relabelling table T_%d: reused (%d keys)" % (m, ti["n_keys"]))
    else:
        Lv = to_arr(L)
        keys, idx = build_table(Lv, m)
        np.save(os.path.join(tdir, "Lv.npy.tmp.npy"), Lv)
        U.replace_retry(os.path.join(tdir, "Lv.npy.tmp.npy"), os.path.join(tdir, "Lv.npy"))
        np.save(os.path.join(tdir, "keys.npy.tmp.npy"), keys)
        U.replace_retry(os.path.join(tdir, "keys.npy.tmp.npy"), os.path.join(tdir, "keys.npy"))
        np.save(os.path.join(tdir, "idx.npy.tmp.npy"), idx)
        U.replace_retry(os.path.join(tdir, "idx.npy.tmp.npy"), os.path.join(tdir, "idx.npy"))
        ti = {"input_content_sha256": in_hash, "n_keys": int(len(keys)), "t_build_s": time.time() - t0,
              "bytes": int(keys.nbytes + idx.nbytes + Lv.nbytes)}
        U.atomic_write_json(tinfo, ti)
        print("  relabelling table T_%d built: %d members x %d relabellings -> %d distinct keys, %.1f MB, %.1f s"
              % (m, len(L), factorial(m), len(keys), ti["bytes"] / 1e6, ti["t_build_s"]))
    # ---- chunks ----
    ranges = chunk_ranges(len(L), chunk)
    cd = os.path.join(rundir, "chunks")
    done = lambda ci: os.path.exists(os.path.join(cd, "c%05d.json" % ci)) and os.path.exists(os.path.join(cd, "c%05d.txt.gz" % ci))
    todo = [x for x in ranges if not done(x[0])]
    print("  %d chunks of up to %d parents; already done: %d" % (len(ranges), chunk, len(ranges) - len(todo)))
    tg = time.time()
    if todo:
        if inproc or workers <= 1:
            for k, (ci, s, e) in enumerate(todo):
                task_gen_chunk(rundir, n, ci, s, e)
                if not quiet and (k + 1) % max(1, len(todo) // 10) == 0:
                    print("    %d / %d chunks (%s)" % (k + 1, len(todo), U.fmt_h(time.time() - tg)))
                    sys.stdout.flush()
        else:
            import p03_core as C
            C.set_memory_budget(ram_gb * 1024.0, workers)
            tasks = [("c%05d" % ci, "p05_gen_chunk", {"rundir": rundir, "n": n, "ci": ci, "start": s, "end": e}, 7200.0)
                     for ci, s, e in todo]
            nd = [0]
            errs = []
            peak = [0.0, 0.0]
            def on_result(tid, res):
                nd[0] += 1
                peak[0] = max(peak[0], float(res.get("peak_mb", 0) or 0))
                peak[1] = max(peak[1], float(res.get("rss_end_mb", 0) or 0))
                if res.get("status") != "ok":
                    errs.append((tid, res.get("status"), res.get("error")))
            def prog():
                el = time.time() - tg
                print("    [%s] %d / %d chunks; elapsed %s; ETA %s" % (time.strftime("%H:%M"), nd[0], len(todo), U.fmt_h(el),
                                                                     U.fmt_h(el / max(1, nd[0]) * (len(todo) - nd[0]))))
                sys.stdout.flush()
            pool = make_pool(min(workers, len(todo)))
            try:
                pool.run(tasks, on_result, progress_every=60.0, progress_fn=prog)
            finally:
                pool.close()
            if errs:
                raise Fatal("%d chunk tasks failed, e.g. %s" % (len(errs), errs[0]))
            print("  workers: largest memory at the end of a task %.0f MB; pool samples %.0f MB; reported peak %.0f MB"
                  " (on Linux a spawned worker's reported peak includes its parent's); killed %d"
                  % (peak[1], pool.mem_max, peak[0], pool.restarts))
    print("  generation: %s wall this session" % U.fmt_h(time.time() - tg))
    try:
        import p03_core as C
        print("  peak memory of this (main) process: %.0f MB" % C.peak_rss_mb())
    except Exception:
        pass
    # ---- merge ----
    allc, per, stats = [], [], collections.Counter()
    for ci, s, e in ranges:
        info = json.load(open(os.path.join(cd, "c%05d.json" % ci), encoding="ascii"))
        txt = U.read_text(os.path.join(cd, "c%05d.txt.gz" % ci))
        if hashlib.sha256(txt.encode("ascii")).hexdigest() != info["content_sha256"] or info["start"] != s or info["end"] != e:
            raise Fatal("chunk %d is damaged; delete chunks/c%05d.* and run again" % (ci, ci))
        lines = [x for x in txt.split("\n") if x]
        allc.extend(lines)
        per.extend(info["per_parent"])
        stats.update(info.get("stats", {}))
    chk.check(len(per) == len(L), "per-parent counts for all %d parents" % len(L))
    chk.check(sum(per) == len(allc), "sum of per-parent counts = %d children" % len(allc))
    chk.check(allc == sorted(allc) and len(set(allc)) == len(allc), "the children are sorted and distinct")
    chk.check(all(len(x) == comb(n, 2) for x in allc), "every child has %d entries" % comb(n, 2))
    outp = os.path.join(rundir, name + ".txt.gz")
    # the same format as P03's C6.txt.gz: three '#' header lines, then one pattern per line (LF), gzip mtime 0
    stem = os.path.splitext(os.path.basename(input_path))[0]
    hdr = ["# %s: %d-point CGMs (<= 6 colours) all of whose %d-point sub-patterns are in %s (%s)"
           % (name, n, m, stem, header_tag),
           "# %s SHA-256: %s" % (os.path.basename(input_path), U.content_hash(input_path)),
           "# count: %d" % len(allc)]
    h = U.write_list(outp, hdr + allc)
    print("  %s: %d patterns   %s" % (os.path.basename(outp), len(allc), U.hash_line(outp)))
    print("  (pattern lines only, without the 3 header lines: content SHA-256 %s)" % U.list_hash(allc))
    bycol = collections.Counter(int(max(x)) + 1 for x in allc)
    print("  by number of colours: %s" % dict(sorted(bycol.items())))
    print("  pruning statistics: %s" % dict(sorted(stats.items())))
    pp = os.path.join(rundir, "perparent%d.tsv" % n)
    U.atomic_write_bytes(pp, ("parent\tchildren\n" + "".join("%s\t%d\n" % (a, b) for a, b in zip(L, per))).encode("ascii"))
    dist = collections.Counter(per)
    print("  per-parent child counts: %d parents with 0 children; max %d; full table in %s (%s)"
          % (dist.get(0, 0), max(per) if per else 0, os.path.basename(pp), U.hash_line(pp)))
    print("  distribution (children: parents): %s" % dict(sorted(dist.items())))
    withc = [(a, b) for a, b in zip(L, per) if b]
    print("  parents with at least one child (%d), as parent:count:" % len(withc))
    for i in range(0, len(withc), 6):
        print("    " + "  ".join("%s:%d" % x for x in withc[i:i + 6]))
    if controls:
        if os.path.basename(controls) == "controls7.txt" and U.content_hash(controls) != U.CONTROLS7_CONTENT_SHA256:
            raise Fatal("controls7.txt has content hash %s, expected %s" % (U.content_hash(controls), U.CONTROLS7_CONTENT_SHA256))
        cl = U.read_list(controls)
        sc = set(allc)
        miss = [c for c in cl if c not in sc]
        print("  controls: %s (%d patterns, %s)" % (controls, len(cl), U.hash_line(controls)))
        if not chk.check(not miss, "every control pattern is in the output (%d missing)" % len(miss)):
            print("  FATAL: missing controls, e.g. %s" % miss[:5])
            raise Fatal("%d control patterns are missing from the output" % len(miss))
    if chk.fails:
        raise Fatal("; ".join(chk.fails))
    return outp, h, len(allc), per, stats


def status(rundir):
    cfgp = os.path.join(rundir, "config.json")
    if not os.path.exists(cfgp):
        print("no generation run in %s" % rundir)
        return 0
    cfg = json.load(open(cfgp))
    cd = os.path.join(rundir, "chunks")
    nd = len([f for f in os.listdir(cd) if f.endswith(".json")]) if os.path.isdir(cd) else 0
    print("generation run in %s: n = %d, %d chunks finished; output %s" %
          (rundir, cfg["n"], nd, "present" if os.path.exists(os.path.join(rundir, cfg["name"] + ".txt.gz")) else "not yet written"))
    return 0


def main():
    ap = argparse.ArgumentParser(description="P05 T1: generate level n from L_{n-1}")
    ap.add_argument("--input", help="the list L_{n-1} (one canonical pattern per line)")
    ap.add_argument("--out", required=True, help="run folder (resumable)")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--chunk", type=int, default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--controls", default=None, help="file of patterns that MUST be in the output (fatal check)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--header-tag", default="P05 T1", help="tag in the first header line (P03 used 'P03 T2')")
    a = ap.parse_args()
    rundir = os.path.abspath(a.out)
    if a.status:
        return status(rundir)
    if not a.input:
        print(__doc__)
        return 0
    os.makedirs(rundir, exist_ok=True)
    U.start_log(os.path.join(rundir, "p05_gen.log"))
    U.env_record("p05_gen.py  (Erdos #132, worker prompt P05, task T1)")
    U.set_low_priority()
    t0 = time.time()
    try:
        outp, h, cnt, per, stats = generate(a.input, rundir, a.workers, a.ram_gb, a.chunk, a.name, a.controls,
                                             header_tag=a.header_tag)
    except Fatal as e:
        print("RESULT: FAIL " + str(e))
        return 1
    except KeyboardInterrupt:
        print("interrupted; run the same command again to continue")
        print("RESULT: FAIL interrupted")
        return 130
    print("  total wall time %s" % U.fmt_h(time.time() - t0))
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
