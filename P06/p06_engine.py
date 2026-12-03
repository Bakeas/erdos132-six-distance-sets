# -*- coding: utf-8 -*-
"""
p06_engine.py  --  engine-side code for P06 (Erdos #132, worker project)

AI-generated (Claude, Anthropic), 30 Nov 2026.  Not reviewed by a human yet.

What is in here (plain words)
-----------------------------
A pattern is KILLED only by a certificate that the separate pure checker
p03_cert_check.py accepts (first in the worker, then again in a separate,
engine-free program).  How a certificate was found never matters for soundness.

This module reuses, unchanged, the P03 engine (p03_core.py) and the P05 engine
(p05_engine.py: trace-guided replay = Buchberger modulo a prime with a recorded
trace, then only the needed steps redone exactly over Q).  Both files are
byte-identical copies whose content hashes the scripts check.

New in P06:
1. EVERY METHOD IS ITS OWN WORKER TASK with its own time cap and its own hard
   limit (the pool kills the worker at the hard limit).  So a method that runs
   too long can no longer use up the time of the methods after it (this happened
   to 001023145143223 in P05 T2).  The runner records per method what happened.
2. Method chains: the runner (in the main process) decides the next method from
   the result of the previous one.  The Rabinowitsch sub-product found by the
   factor search (mod p, timing-dependent) is computed once per pattern and passed
   on to the later methods, and recorded, so certificates can be regenerated.
3. Tasks for the level-7 pipeline (mod-p triage, methods), the survivor audit
   (complete Groebner bases modulo extra primes; python-flint's Buchberger E1),
   and re-creation of a certificate from a recipe.
4. The pool: P03's spawn pool (per-task hard timeouts, memory limits, BELOW_NORMAL
   priority) with a streaming task feed (as P04), and a generic "job" runner.

Nothing here uses floating-point numbers to decide anything (times and memory
sizes are only measured).
"""

import sys, os, time, json, gzip, hashlib, collections

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p03_core as C            # unchanged P03 engine (content hash checked by the scripts)
import p05_engine as P5         # unchanged P05 engine (content hash checked by the scripts)

PRIMES = P5.PRIMES              # 2^61-1, 2^62-57, 2^63-25
TRIAGE_PRIME = C.TRIAGE_PRIME   # 2^61-1
AUDIT_PRIMES = (PRIMES[1], PRIMES[2])

# Methods: name -> P05 method tuple (name, kind, strategy, reduce_inputs, factor mode, prime index)
METHODS = {
    "replay-normal-RAB":     ("replay-normal-RAB",     "replay", "normal", False, "RAB",  0),
    "replay-normal-RABQ":    ("replay-normal-RABQ",    "replay", "normal", False, "RABQ", 0),
    "q-normal-RABQ":         ("q-normal-RABQ",         "direct", "normal", False, "RABQ", None),   # = the P04 Q stage
    "replay-normal-RABQ-p2": ("replay-normal-RABQ-p2", "replay", "normal", False, "RABQ", 1),
    "replay-normal-RABQ-p3": ("replay-normal-RABQ-p3", "replay", "normal", False, "RABQ", 2),
    "replay-sugar-RABQ":     ("replay-sugar-RABQ",     "replay", "sugar",  False, "RABQ", 0),
    "replay-normal-RAB-p2":  ("replay-normal-RAB-p2",  "replay", "normal", False, "RAB",  1),
    "replay-sugar-RAB":      ("replay-sugar-RAB",      "replay", "sugar",  False, "RAB",  0),
    "q-normal-RAB":          ("q-normal-RAB",          "direct", "normal", False, "RAB",  None),
    "q-sugar-reduced-RAB":   ("q-sugar-reduced-RAB",   "direct", "sugar",  True,  "RAB",  None),
}
# the three orders of the level-7 Q stage that the pilot compares (T2)
ORDERS = {
    "RAB-first":  ("replay-normal-RAB", "replay-normal-RABQ", "q-normal-RABQ"),
    "RABQ-first": ("replay-normal-RABQ", "replay-normal-RAB", "q-normal-RABQ"),
    "P04-first":  ("q-normal-RABQ", "replay-normal-RABQ", "replay-normal-RAB"),
}
COMPARED = ("replay-normal-RAB", "replay-normal-RABQ", "q-normal-RABQ")
# the recertifier's order (T0(b), T3) with relative time weights; unused time carries over
RECERT_ORDER = (("replay-normal-RABQ", 0.25), ("replay-normal-RABQ-p2", 0.10), ("replay-sugar-RABQ", 0.10),
                ("replay-normal-RAB", 0.15), ("replay-normal-RAB-p2", 0.10), ("replay-sugar-RAB", 0.10),
                ("q-normal-RABQ", 0.10), ("q-sugar-reduced-RAB", 0.10))
FACTOR_SEARCH_CAP = 30.0        # seconds for the mod-p factor search (as in P05), within the method's cap
CAP_SMALL = 2.0                 # each mod-p test of the factor search (as in P03/P04)


def gz_bytes(raw):
    return gzip.compress(raw, compresslevel=6, mtime=0)


# ---------------------------------------------------------------------------
# 1. worker tasks
# ---------------------------------------------------------------------------

def task_p06_triage(pstr, cap, prime=TRIAGE_PRIME):
    """Stage (a) of the P03/P04 pipeline: Buchberger modulo 2^61-1 on the FULL system
    (all minors + the full Rabinowitsch polynomial), sugar strategy, inter-reduced
    inputs (the P04 default).  TRIAGE ONLY: 'kill' here proves nothing."""
    t0 = time.perf_counter()
    ctx, descs, polys = C.build_system(pstr, "p", prime)
    B = C.Buchberger(ctx, polys, "p", time_cap=cap)
    st = B.run()
    return {"status": "ok", "modp_status": st, "modp_steps": B.steps, "t_modp": time.perf_counter() - t0,
            "ngens": len(polys), "t": time.perf_counter() - t0}


def task_p06_method(pstr, method, cap, factors=None, check=True, keep_cert=True):
    """ONE method on one pattern, with a cooperative deadline of `cap` seconds (the pool's
    hard limit is the backstop).  For RABQ methods the factor list is searched here if it
    is not given (mod p, at most FACTOR_SEARCH_CAP seconds inside the cap) and returned.
    status: cert_ok / cert_rejected / cert_unchecked (a certificate was found),
            no_kill (complete basis WITHOUT a constant: modulo p for a replay, over Q for direct),
            cap / cap_mem (stopped), fail (e.g. a bad prime for the replay), error."""
    t0 = time.perf_counter()
    m = METHODS[method]
    out = {"method": method, "cap": cap}
    cache = {}
    if m[4] == "RABQ":
        if factors is None:
            dl = min(t0 + cap, t0 + FACTOR_SEARCH_CAP)
            fac, ntests = C.find_small_factor_set(pstr, time_cap=CAP_SMALL, deadline=dl)
            factors = [list(f) for f in fac]
            out["t_factor"] = time.perf_counter() - t0
            out["factor_tests"] = ntests
            out["factors_found_here"] = True
        cache["f"] = [tuple(f) for f in factors]
        out["factors"] = [list(f) for f in factors]
    r = P5.run_method(pstr, m, t0 + cap, cache)
    txt = r.pop("cert", None)
    r.pop("factors", None)
    out.update(r)
    out["status"] = r.get("status")
    out["t"] = time.perf_counter() - t0
    if out["status"] == "cert":
        raw = txt.encode("ascii")
        out["cert_sha256"] = hashlib.sha256(raw).hexdigest()
        out["cert_bytes"] = len(raw)
        g = gz_bytes(raw + b"\n")
        out["cert_gz_bytes"] = len(g)
        if keep_cert:
            out["cert_gz"] = g
        if check:
            import p03_cert_check
            tc = time.perf_counter()
            ok, msg = p03_cert_check.verify_certificate_text(txt)
            out["t_check"] = time.perf_counter() - tc
            out["cert_ok"] = bool(ok)
            out["check_msg"] = str(msg)[:200]
            out["status"] = "cert_ok" if ok else "cert_rejected"
        else:
            out["status"] = "cert_unchecked"
        del txt, raw
    out["t"] = time.perf_counter() - t0
    return out


def task_p06_modp(pstr, primes, time_cap):
    """Complete Groebner basis of the FULL system modulo each prime (survivor audit).
    'gb_complete' = proper ideal mod p (heuristic, NOT a proof); 'kill' = 1 in the
    ideal mod p (NOT a proof of anything over Q).  Same as P04's task_p04_modp."""
    out = {"status": "ok", "modp": {}}
    t0 = time.perf_counter()
    for p in primes:
        t = time.perf_counter()
        st, steps = C._modp_status(pstr, None, time_cap, int(p))
        out["modp"][str(p)] = [st, steps, time.perf_counter() - t]
    out["t"] = time.perf_counter() - t0
    return out


C.TASKS["p06_triage"] = task_p06_triage
C.TASKS["p06_method"] = task_p06_method
C.TASKS["p06_modp"] = task_p06_modp
# "flint_naive" (E1: python-flint's Buchberger over Z, no internal limit; the pool's hard
# timeout stops it) is already registered by p03_core.


def regen_certificate(recipe, time_cap=3600.0):
    """Re-create a certificate from a recipe: the same method on the same pattern with the
    recorded Rabinowitsch factor list.  Deterministic: time and memory caps can only stop a
    run, never change its path (pairs are chosen with deterministic tie-breaks; the mod-p
    trace and the replay over Q are exact).  Returns (text or None, status, info)."""
    m = METHODS[recipe["method"]]
    cache = {}
    if m[4] == "RABQ":
        cache["f"] = [tuple(f) for f in recipe["factors"]]
    t0 = time.perf_counter()
    r = P5.run_method(recipe["pattern"], m, t0 + time_cap, cache)
    txt = r.pop("cert", None)
    info = {k: r.get(k) for k in ("status", "t", "cert_steps", "why")}
    return txt, r.get("status"), info


# ---------------------------------------------------------------------------
# 2. the pool: P03's pool + these tasks + a streaming task feed
# ---------------------------------------------------------------------------

def _p06_worker_main(conn, extra_path, memcfg=None):
    """Worker body: importing this module registered the P06 tasks in p03_core.TASKS;
    then P03's worker loop runs unchanged."""
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    C._worker_main(conn, extra_path, memcfg)


class Pool6(C.Pool):
    """p03_core.Pool (spawn start, per-task hard timeouts, memory limits, low priority)
    whose workers know the P06 tasks, with run_stream() (as P04's Pool4)."""

    def _start(self, w):
        parent, child = self.mp.Pipe()
        p = self.mp.Process(target=_p06_worker_main, args=(child, self.here, C.memory_config()), daemon=True)
        p.start()
        child.close()
        self.workers[w] = {"proc": p, "conn": parent, "task": None, "t0": None, "limit": None}

    def _send(self, w, t):
        tid, name, kw, lim = t
        try:
            self.workers[w]["conn"].send((tid, name, kw))
        except Exception:
            self._kill(w)
            self.workers[w]["conn"].send((tid, name, kw))
        W = self.workers[w]
        W["task"] = t
        W["t0"] = time.time()
        W["task_mem"] = -1.0
        W["mem_t"] = time.time()

    def run_stream(self, next_task, on_result, progress_every=120.0, progress_fn=None):
        """next_task() is called whenever a worker is free; it returns (task_id, task_name,
        kwargs, hard_timeout) or None.  The loop ends when no worker is busy and next_task()
        returns None.  on_result(task_id, result) runs in this process and may queue tasks."""
        from multiprocessing.connection import wait
        busy = 0
        last = time.time()
        while True:
            for w in range(self.n):
                if self.workers[w]["task"] is None:
                    t = next_task()
                    if t is None:
                        break
                    self._send(w, t)
                    busy += 1
            if busy == 0:
                break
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
                    res["task_mem_mb"] = max(W.get("task_mem", -1.0), res.get("rss_end_mb", -1.0))
                    W["task"] = None
                    busy -= 1
                    if res.get("recycle"):
                        self._kill(w, count=False)
                    on_result(tid, res)
                elif self._mem_check(w):
                    tid = W["task"][0]
                    el = time.time() - W["t0"]
                    tm = W.get("task_mem", -1.0)
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "hard_mem", "t": el, "wall": el, "task_mem_mb": tm})
                elif time.time() - W["t0"] > W["task"][3]:
                    tid = W["task"][0]
                    el = time.time() - W["t0"]
                    tm = W.get("task_mem", -1.0)
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "hard_timeout", "t": el, "wall": el, "task_mem_mb": tm})
                elif not W["proc"].is_alive():
                    tid = W["task"][0]
                    W["task"] = None
                    busy -= 1
                    self._kill(w)
                    on_result(tid, {"status": "error", "error": "worker died"})
            if progress_fn is not None and time.time() - last >= progress_every:
                last = time.time()
                progress_fn()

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


# ---------------------------------------------------------------------------
# 3. jobs: a pattern that needs several tasks one after the other
# ---------------------------------------------------------------------------

def task_time(r):
    """Seconds one task occupied a worker (measured; for budgets and projections only)."""
    return max(float(r.get("t", 0.0) or 0.0), float(r.get("wall", 0.0) or 0.0))


def hard_limit(cap):
    """The pool kills a task at its cap plus this margin."""
    return cap + max(30.0, cap)


METHOD_KEEP = ("method", "status", "t", "wall", "cap", "t_factor", "factor_tests", "factors", "t_modp", "modp_status",
               "t_replay", "t_q", "q_status", "t_cert", "t_check", "need", "basis_modp", "lm_mismatch", "why",
               "cert_steps", "cert_terms", "cert_bits", "cert_bytes", "cert_gz_bytes", "cert_sha256", "cert_ok",
               "check_msg", "task_mem_mb", "error")


def slim_method(res):
    return {k: res[k] for k in METHOD_KEEP if k in res}


class ChainJob:
    """Methods one after the other on one pattern (each its own task), within a total budget.
    weights[i] is the share of the REMAINING budget that method i may use relative to the
    methods after it (unused time carries over).  Stops at the first accepted certificate,
    or (stop_if_proper) when a replay of the FULL system finds a complete basis without a
    constant modulo p ('modp_proper': almost surely a survivor; keeping is always sound).
    Optional first step: the mod-p triage (pipeline mode)."""

    MIN_CAP = 0.5

    def __init__(self, key, pattern, budget, methods, weights=None, triage=False, factors=None,
                 stop_if_proper=True, keep_cert=True, independent=False, max_attempts=2):
        self.key = key
        self.p = pattern
        self.budget = float(budget)
        self.methods = list(methods)
        self.weights = list(weights) if weights else [1.0] * len(self.methods)
        self.triage = triage
        self.factors = factors
        self.stop_if_proper = stop_if_proper
        self.keep_cert = keep_cert
        self.independent = independent          # measurement mode: every method gets the full budget, no stop
        self.max_attempts = max_attempts
        self.used = 0.0
        self.i = -1 if triage else 0            # index of the current step (-1 = triage)
        self.attempts = collections.Counter()
        self.rec = {"pattern": pattern, "steps": []}
        self.cert_gz = None
        self.done = False
        self.redflags = []

    def _cap(self):
        if self.independent:
            return self.budget
        rem = self.budget - self.used
        w = self.weights[self.i] / max(1e-9, sum(self.weights[self.i:]))
        return rem * w if self.i < len(self.methods) - 1 else rem

    def task(self):
        """(task_name, kwargs, hard_limit) of the current step, or None if there is none."""
        if self.i == -1:
            cap = self.budget
            return ("p06_triage", {"pstr": self.p, "cap": cap}, hard_limit(cap))
        while self.i < len(self.methods):
            cap = self._cap()
            if cap < self.MIN_CAP:
                self.rec["steps"].append({"method": self.methods[self.i], "status": "skipped_no_budget", "t": 0.0})
                self.i += 1
                continue
            kw = {"pstr": self.p, "method": self.methods[self.i], "cap": cap, "keep_cert": self.keep_cert}
            if self.factors is not None:
                kw["factors"] = self.factors
            return ("p06_method", kw, hard_limit(cap))
        return None

    def first(self):
        return self.task()

    def _finish(self, status):
        self.rec["status"] = status
        self.rec["t_total"] = self.used
        self.done = True
        return None

    def feed(self, res):
        """Process the result of the current step; return the next task or None (finished)."""
        st = res.get("status")
        if st == "error" and self.attempts[self.i] < self.max_attempts - 1:
            self.attempts[self.i] += 1          # e.g. a worker died: the same step once more
            return self.task()
        self.used += task_time(res)
        if self.i == -1:
            ms = res.get("modp_status") or st
            self.rec["modp_status"] = ms
            self.rec["t_modp"] = float(res.get("t_modp", task_time(res)) or 0.0)
            self.rec["modp_steps"] = res.get("modp_steps")
            self.rec["triage_mem_mb"] = res.get("task_mem_mb")
            if ms != "kill":
                return self._finish("kept_" + str(ms))
            self.i = 0
            nxt = self.task()
            return nxt if nxt is not None else self._finish("kept_q_no_budget")
        s = slim_method(res)
        s.setdefault("method", self.methods[self.i])
        if "factors" in res and self.factors is None:
            self.factors = res["factors"]
            self.rec["factors"] = res["factors"]
            self.rec["t_factor"] = res.get("t_factor")
        self.rec["steps"].append(s)
        if st == "cert_rejected":
            self.redflags.append("the checker REJECTED the certificate of %s from %s: %s"
                                 % (self.p, s["method"], res.get("check_msg")))
        if st == "cert_ok" and not self.independent:
            self.cert_gz = res.get("cert_gz")
            for k in ("cert_sha256", "cert_bytes", "cert_gz_bytes", "cert_steps", "cert_terms", "cert_bits",
                      "t_check", "cert_ok", "check_msg"):
                if k in res:
                    self.rec[k] = res[k]
            self.rec["method"] = s["method"]
            self.rec["method_index"] = self.i
            if self.factors is not None and METHODS[s["method"]][4] == "RABQ":
                self.rec["factors"] = self.factors
            return self._finish("kill")
        if (self.stop_if_proper and not self.independent and res.get("modp_status") == "gb_complete"
                and METHODS[s["method"]][1] == "replay" and METHODS[s["method"]][4] == "RAB"):
            self.rec["modp_proper"] = True
            return self._finish("modp_proper")
        self.i += 1
        nxt = self.task()
        if nxt is None:
            last = self.rec["steps"][-1]["status"] if self.rec["steps"] else "none"
            return self._finish("kept_q_" + str(last) if not self.independent else "measured")
        return nxt


def run_jobs(pool, job_iter, on_final, progress_fn=None, progress_every=120.0):
    """Feed the pool from jobs.  job_iter yields ChainJob-like objects (attributes key, done;
    methods first() and feed(res) -> next task or None).  on_final(job) is called in this
    process when a job is finished (also for jobs that need no task at all)."""
    pending = collections.deque()
    active = {}
    it = iter(job_iter)

    def next_task():
        if pending:
            return pending.popleft()
        for job in it:
            t = job.first()
            if t is None:
                on_final(job)
                continue
            active[job.key] = job
            return (json.dumps([job.key, job.i]),) + tuple(t)
        return None

    def on_result(tid, res):
        key, _ = json.loads(tid)
        job = active[key]
        t = job.feed(res)
        if t is None:
            del active[key]
            on_final(job)
        else:
            pending.append((json.dumps([key, job.i]),) + tuple(t))

    pool.run_stream(next_task, on_result, progress_every, progress_fn)
    if active:
        raise RuntimeError("internal error: %d jobs left unfinished" % len(active))
