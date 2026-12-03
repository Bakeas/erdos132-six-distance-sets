# -*- coding: utf-8 -*-
"""
p05_engine.py  --  engine-side code for P05 T2 (Erdos #132, worker project): a stronger certifier

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What is in here (plain words)
-----------------------------
A pattern is KILLED only by a certificate that the separate pure checker
p03_cert_check.py accepts.  How the certificate was found does not matter for
soundness.  This module finds certificates in new ways for the systems that
the P04 run could not decide:

1. TRACE-GUIDED REPLAY (the main new method).
   (a) Run our Buchberger algorithm MODULO A PRIME p (fast: no coefficient
       growth) and record, for every new basis element, how it was made:
       which S-pair (i, j), and the exact sequence of basis elements it was
       divided by.  When the computation reaches a nonzero constant, keep only
       the elements that the constant depends on (usually a few dozen out of
       hundreds).
   (b) Redo ONLY those steps over the rationals Q, in the same order, with the
       same divisors (exact python-flint arithmetic).  Every replayed element is
       an explicit combination of the input equations, whatever the prime was.
   (c) If the last replayed element is a nonzero constant, write the whole
       computation as a chain certificate (the unchanged P03 routine
       p03_core.chain_certificate_json) and let the checker judge it.
   For a "good" prime (almost every prime) the replay over Q follows the mod-p
   computation exactly [PROVED-HERE in P05_report.md, T2]; for a bad prime the
   last element may fail to be constant -- then we simply try another method.
   Soundness never depends on the prime: only the checker decides.
2. DIRECT Buchberger over Q (the P03 engine, unchanged) with other settings:
   sugar or normal pair selection, inter-reduced inputs or not, the full
   Rabinowitsch product (RAB) or a small sub-product (RABQ).  Gebauer-Moller
   criteria are always on.
3. The worker-pool task 'p05_recert' that tries these methods in a fixed
   order within a time budget, and checks the certificate with
   p03_cert_check.py inside the worker.  The run script then has every
   certificate re-checked by p05_verify_recert.py, a separate program.

Nothing here uses floating-point numbers to decide anything.
"""

import sys, os, time, json, gzip, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_core as C            # unchanged copy of the P03 engine (content hash checked by the scripts)

PRIMES = (2305843009213693951, 4611686018427387847, 9223372036854775783)   # 2^61-1, 2^62-57, 2^63-25
CERT_TEXT_CAP = 600_000_000      # give up on a certificate text above this many bytes (memory safety)

# The methods, in the order they are tried.  (name, kind, strategy, reduce_inputs, factor mode, prime index)
METHODS = (
    ("replay-normal-RAB",    "replay", "normal", False, "RAB",  0),
    ("replay-normal-RABQ",   "replay", "normal", False, "RABQ", 0),
    ("replay-normal-RAB-p2", "replay", "normal", False, "RAB",  1),
    ("replay-sugar-RAB",     "replay", "sugar",  False, "RAB",  0),
    ("q-normal-RAB",         "direct", "normal", False, "RAB",  None),
    ("q-sugar-reduced-RAB",  "direct", "sugar",  True,  "RAB",  None),
)
METHOD_NAMES = tuple(m[0] for m in METHODS)


class _Deadline(Exception):
    pass


# ---------------------------------------------------------------------------
# 1. Buchberger modulo p that records the divisor sequence of every reduction
# ---------------------------------------------------------------------------

class TraceBuchberger(C.Buchberger):
    """p03_core.Buchberger (same pair handling, same Gebauer-Moller update, same
    stop at the first nonzero constant) with one change: every reduction records
    the sequence of basis indices it divided by.  Used modulo a prime only.
    Trace records keep the P03 shapes:
       ('G', input index, scale, {}, [(None, None, scale)])          (inputs not reduced)
       ('G', input index, 1, {}, [idx, idx, ...])                    (inputs reduced)
       ('S', i, j, mi, mj, 1, {}, [idx, idx, ...])
    and the final record ends with the divisor sequence as well."""

    def _reduce(self, h):
        G = self.G
        order = self.active
        dl = self.deadline
        seq = []
        while True:
            changed = False
            for idx in order:
                if h.is_zero():
                    break
                if dl is not None and time.perf_counter() > dl:
                    raise C._CapReached()
                self._ncalls += 1
                if self._ncalls % 256 == 0 and C.current_rss_mb() - self._rss0 > C.MEM_CAP_MB:
                    raise C._MemCapReached()
                q, r = divmod(h, G[idx])
                if q.is_zero():
                    continue
                seq.append(idx)
                h = r
                changed = True
            if not changed or h.is_zero():
                break
        if not h.is_zero():
            h = h * (h.leading_coefficient() ** -1)
        self._last_ops = seq
        return h, 1, {}


def _int_refs(ops):
    return [x for x in ops if isinstance(x, int)]


def dependency_set(B):
    """Basis indices the final constant depends on (through S-pairs and divisions)."""
    def refs(rec):
        r = _int_refs(rec[-1])
        if rec[0] == "S":
            r += [rec[1], rec[2]]
        return r
    need, stack = set(), refs(B.final)
    while stack:
        t = stack.pop()
        if t in need:
            continue
        need.add(t)
        stack.extend(refs(B.trace[t]))
    return sorted(need)


def modp_trace(pstr, factors, strategy, reduce_inputs, prime, time_cap):
    """Run TraceBuchberger mod prime on {minors, 1 + u*Q} (Q = full product if factors is None)."""
    ctx, descs, polys = C.build_system(pstr, "p", prime, factors=factors)
    B = TraceBuchberger(ctx, polys, "p", time_cap=time_cap, strategy=strategy, reduce_inputs=reduce_inputs)
    st = B.run()
    return B, st


# ---------------------------------------------------------------------------
# 2. replay over Q
# ---------------------------------------------------------------------------

class ReplayResult:
    """Duck-typed stand-in for a finished p03_core.Buchberger, as needed by
    p03_core.chain_certificate_json: attributes status, final, trace, ctx."""
    def __init__(self, ctx, trace, final):
        self.status = "kill"
        self.ctx = ctx
        self.trace = trace
        self.final = final


def replay_over_Q(pstr, factors, B, deadline=None):
    """Redo over Q exactly the steps of the mod-p trace B that the final constant
    depends on.  Returns (ReplayResult, descs, info) if the last element is a
    nonzero constant, else (None, None, info) with info['why'].
    Every element produced here lies in the ideal over Q by construction
    (an S-combination or a division remainder of earlier elements), whatever
    happened modulo p; the checker re-verifies all of it from scratch."""
    ctx, descs, polys = C.build_system(pstr, "Q", factors=factors)
    helper = C.Buchberger(ctx, polys, "Q")          # only for its _content_scale (primitive integer form)
    need = dependency_set(B)
    E, trace = {}, {}
    info = {"need": len(need), "basis_modp": len(B.G), "lm_mismatch": 0, "max_terms": 0}
    rss0 = C.current_rss_mb()
    n_ops = [0]

    def tick():
        n_ops[0] += 1
        if deadline is not None and time.perf_counter() > deadline:
            raise _Deadline()
        if n_ops[0] % 32 == 0 and C.current_rss_mb() - rss0 > C.MEM_CAP_MB:
            raise C._MemCapReached()

    def reduce_seq(h, seq, ops):
        for idx in seq:
            tick()
            q, r = divmod(h, E[idx])
            if q.is_zero():
                continue                  # (only possible for a bad prime; harmless)
            h = r
            sc = 1
            if not h.is_zero():
                sc = helper._content_scale(h)
                if sc != 1:
                    h = h * sc
            ops.append((idx, q, sc))
        if not h.is_zero():
            sc = helper._content_scale(h)
            if sc != 1:
                h = h * sc
                ops.append((None, None, sc))
        return h

    def build(rec):
        if rec[0] == "G":
            f = polys[rec[1]]
            sc = helper._content_scale(f)
            ops = [(None, None, sc)]
            h = reduce_seq(f * sc, _int_refs(rec[-1]), ops)
            return h, ("G", rec[1], sc, {}, ops)
        i, j = rec[1], rec[2]
        Li = tuple(int(e) for e in E[i].monoms()[0])
        Lj = tuple(int(e) for e in E[j].monoms()[0])
        if Li != B.LM[i] or Lj != B.LM[j]:
            info["lm_mismatch"] += 1      # bad prime: still sound, the result may just not be constant
        L = C._lcm(Li, Lj)
        mi = ctx.term(exp_vec=tuple(a - b for a, b in zip(L, Li)), coeff=1) * E[j].leading_coefficient()
        mj = ctx.term(exp_vec=tuple(a - b for a, b in zip(L, Lj)), coeff=1) * E[i].leading_coefficient()
        S = mi * E[i] - mj * E[j]
        ops = []
        h = reduce_seq(S, _int_refs(rec[-1]), ops)
        return h, ("S", i, j, mi, mj, 1, {}, ops)

    for t in need:
        h, rec = build(B.trace[t])
        if h.is_zero():
            info["why"] = "a replayed element is zero over Q (bad prime)"
            return None, None, info
        E[t] = h
        trace[t] = rec
        info["max_terms"] = max(info["max_terms"], len(h))
    h, fin = build(B.final)
    if not (h.is_constant() and not h.is_zero()):
        info["why"] = "the replayed final element is not a nonzero constant (%d terms)" % len(h)
        return None, None, info
    return ReplayResult(ctx, trace, fin), descs, info


# ---------------------------------------------------------------------------
# 3. one method, and the task that tries all methods
# ---------------------------------------------------------------------------

def run_method(pstr, method, deadline, small_factors_cache):
    """Try one method until the deadline (time.perf_counter() value).
    Returns dict with 'status' in {'cert', 'no_kill', 'cap', 'fail'} and, for 'cert', 'cert' (text)."""
    name, kind, strategy, reduce_inputs, fmode, pidx = method
    t0 = time.perf_counter()
    out = {"method": name}
    left = lambda: max(0.001, deadline - time.perf_counter())
    try:
        if fmode == "RAB":
            factors = None
        else:
            if "f" not in small_factors_cache:
                fac, ntests = C.find_small_factor_set(pstr, time_cap=2.0, deadline=min(deadline, time.perf_counter() + 30.0))
                small_factors_cache["f"] = [tuple(f) for f in fac]
            factors = small_factors_cache["f"]
            out["factors"] = [list(f) for f in factors]
        if kind == "replay":
            prime = PRIMES[pidx]
            B, st = modp_trace(pstr, factors, strategy, reduce_inputs, prime, left())
            out["t_modp"] = time.perf_counter() - t0
            out["modp_status"] = st
            if st != "kill":
                out["status"] = "no_kill" if st == "gb_complete" else "cap"
                return out
            t1 = time.perf_counter()
            R, descs, info = replay_over_Q(pstr, factors, B, deadline)
            out["t_replay"] = time.perf_counter() - t1
            out.update({"need": info["need"], "basis_modp": info["basis_modp"], "lm_mismatch": info["lm_mismatch"],
                        "max_terms": info["max_terms"]})
            if R is None:
                out["status"] = "fail"
                out["why"] = info.get("why")
                return out
        else:
            ctx, descs, polys = C.build_system(pstr, "Q", factors=factors)
            BQ = C.Buchberger(ctx, polys, "Q", time_cap=left(), strategy=strategy, reduce_inputs=reduce_inputs)
            st = BQ.run()
            out["t_q"] = time.perf_counter() - t0
            out["q_status"] = st
            if st != "kill":
                out["status"] = "no_kill" if st == "gb_complete" else "cap"
                return out
            R = BQ
        if time.perf_counter() > deadline:
            raise _Deadline()
        t2 = time.perf_counter()
        txt, nterms, maxbits, nsteps = C.chain_certificate_json(pstr, descs, R)
        out["t_cert"] = time.perf_counter() - t2
        if len(txt) > CERT_TEXT_CAP:
            out["status"] = "fail"
            out["why"] = "certificate text too large (%d bytes)" % len(txt)
            return out
        out.update({"status": "cert", "cert": txt, "cert_steps": nsteps, "cert_terms": nterms, "cert_bits": maxbits})
        return out
    except (_Deadline, C._CapReached):
        out["status"] = "cap"
        return out
    except (C._MemCapReached, MemoryError):
        out["status"] = "cap_mem"
        return out
    finally:
        out["t"] = time.perf_counter() - t0


def task_p05_recert(pstr, budget, methods=None, method_cap=None, check=True, stop_if_proper=True):
    """Worker task: try the methods in order within `budget` seconds in total
    (each method at most `method_cap` seconds, default: whatever is left).
    The first certificate is checked HERE with p03_cert_check.py (a separate
    module with no shared code); it is returned gzip-compressed together with
    the SHA-256 of its text.  The run script has it checked again by
    p05_verify_recert.py, a separate program, before it counts."""
    import p03_cert_check
    t0 = time.perf_counter()
    end = t0 + budget
    names = methods or METHOD_NAMES
    tried = []
    cache = {}
    res = {"pattern": pstr, "status": "undecided"}
    for m in METHODS:
        if m[0] not in names:
            continue
        if time.perf_counter() >= end:
            break
        dl = end if method_cap is None else min(end, time.perf_counter() + method_cap)
        r = run_method(pstr, m, dl, cache)
        txt = r.pop("cert", None)
        tried.append(r)
        if r["status"] == "cert":
            raw = txt.encode("ascii")
            res["cert_sha256"] = hashlib.sha256(raw).hexdigest()
            res["cert_bytes"] = len(raw)
            g = gzip.compress(raw + b"\n", compresslevel=6, mtime=0)
            res["cert_gz"] = g
            res["cert_gz_bytes"] = len(g)
            res["method"] = r["method"]
            res["cert_steps"] = r.get("cert_steps")
            if check:
                tc = time.perf_counter()
                ok, msg = p03_cert_check.verify_certificate_text(txt)
                res["t_check"] = time.perf_counter() - tc
                res["cert_ok"] = bool(ok)
                res["check_msg"] = msg
                res["status"] = "cert_ok" if ok else "cert_rejected"
            else:
                res["status"] = "cert_unchecked"
            break
        if r.get("modp_status") == "gb_complete" and r["method"].startswith("replay") and "RABQ" not in r["method"]:
            # A complete Groebner basis WITHOUT a constant modulo p for the FULL system: then 1 is not in the
            # ideal mod p, and also not for any sub-product Q (more solutions); over Q, 1 can only be in the
            # ideal if p divides the certificate's denominator.  So the pattern is almost surely a survivor:
            # stop here and keep it (keeping is always sound).
            res["modp_proper"] = True
            if stop_if_proper:
                res["status"] = "modp_proper"
                break
    res["tried"] = tried
    res["t"] = time.perf_counter() - t0
    return res


C.TASKS["p05_recert"] = task_p05_recert


# ---------------------------------------------------------------------------
# 4. the pool (P03's pool; its workers also know the P05 tasks)
# ---------------------------------------------------------------------------

def _p05_worker_main(conn, extra_path, memcfg=None):
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    C._worker_main(conn, extra_path, memcfg)


class Pool5(C.Pool):
    """p03_core.Pool (spawn start, per-task hard timeouts, memory limits, low
    priority) whose workers have imported this module (so 'p05_recert' exists)."""
    def _start(self, w):
        parent, child = self.mp.Pipe()
        p = self.mp.Process(target=_p05_worker_main, args=(child, self.here, C.memory_config()), daemon=True)
        p.start()
        child.close()
        self.workers[w] = {"proc": p, "conn": parent, "task": None, "t0": None, "limit": None}

    def terminate_all(self):
        for W in self.workers:
            try:
                W["proc"].terminate()
            except Exception:
                pass
        for W in self.workers:
            try:
                W["proc"].join(3)
            except Exception:
                pass
