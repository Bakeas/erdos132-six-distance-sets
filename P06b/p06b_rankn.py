# -*- coding: utf-8 -*-
"""
p06b_rankn.py   (Erdos #132, worker prompt P06b, task T1)  --  certified rank stage for ANY level n >= 7

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.
Generalised from p06_rank7.py (P06, unchanged): the same passes, labels, outputs, pilot,
projection, storage policy and safety rules, for --level n.

What this script does, in plain words
-------------------------------------
Input: gen<n>\\C<n>.txt.gz (the level-n candidates made from the verified list L_{n-1};
their content hashes are checked, see p06b_util.prev_list).  For every n-point pattern it
asks: "can these distance equalities happen in the plane, even with complex numbers?"
A pattern is thrown away ("killed") only with an algebraic proof (a certificate) that the
separate, tiny checker program p03_cert_check.py accepts.  Everything else is kept.  The
system is the same as at levels 6 and 7 (Szollosi-Ostergard Prop. 12 / eq. (5)): the
(n-1)x(n-1) matrix C with base point n-1, all its 3x3 minors, colour 0 = 1, and one
Rabinowitsch polynomial.

ONE command runs all passes; the SAME command continues after any interruption:
  pass 0  the exact planar control patterns (controls<n>.txt): a killed control, or a
          mod-p "kill" for a control, stops everything at once.
  pass 1  every pattern: mod-p triage (2^61-1), then the Q stage, budget 10 s.
          The Q stage tries up to three methods, EACH AS ITS OWN WORKER TASK with
          its own time limit: trace-guided replay with the full Rabinowitsch product
          (RAB), the same with a small sub-product (RABQ), and the P04 Q stage
          (Buchberger over Q with the sub-product).  The order comes from the pilot.
  pass 2  the patterns pass 1 could not decide, budget 120 s (lowered automatically
          if the whole run would take more than 40 hours); then one retry round with
          fewer workers (more memory each) for memory stops.
  pass 3  the independent re-check p06b_verifyn.py (only the checker and the standard
          library): every certificate, the recipes, the kill list and L<n>, and the
          heredity check (every (n-1)-point sub-pattern of every kept pattern is in L_{n-1}).
  pass 4  survivor audit: complete Groebner bases modulo two more primes, and
          python-flint's Buchberger over Q (E1), on the kept patterns.
  pilot only: pass M measures the three Q-stage methods on the same systems (time,
          certificate size) and recommends the order for the full run.
Outputs (in rank<n>\\, the pilot in pilot<n>\\): L<n>.txt, kills<n>.txt.gz, status<n>.tsv,
L<n>_labels.tsv, summary<n>.json (each with a content hash), certs<n>\\, res<n>\\,
recipes<n>.jsonl, and a final report in the log.

Commands (Anaconda Prompt, env c7, in the P06b folder):
    python p06b_rankn.py --level 8 --pilot     pilot: 2 fixed chunks (1/16 of C8) + all controls8,
                                               in pilot8\\ (policy S3, so recipes are tested too)
    python p06b_rankn.py --level 8 --status    progress (read-only); add --pilot for the pilot
    python p06b_rankn.py --level 8 --go        the FULL run -- ONLY after the orchestrator says GO.
                                               The same command resumes after any interruption.
Options: --workers N (default 7), --ram-gb G (default 7, all workers together),
         --order RAB-first|RABQ-first|P04-first (full run; default: the pilot's recommendation).
Level 7 is accepted only as a regression test (--level 7 --pilot reads the P06 inputs and must
reproduce the P06 pilot hashes); the real level-7 run is P06's.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, random, collections, subprocess, shutil, gzip, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
from p06b_util import Fatal

# ---------------------------------------------------------------------------
# parameters
# ---------------------------------------------------------------------------
NCHUNK = 32                              # chunk of a pattern = first 48 bits of SHA-256(pattern) mod 32
PILOT_CHUNKS = (0, 1)
P1_BUDGET = 10.0                         # pass 1: total budget per system (triage + methods)
P2_BUDGET = 120.0                        # pass 2
METHOD_WEIGHTS = (2.0, 1.0, 1.0)         # method 1 may use half of the remaining budget, method 2 half of the rest, ...
PM_CAP = 60.0                            # pilot pass M: cap per method (each method independently)
P4_MODP_CAP, P4_MODP_HARD = 15.0, 60.0
P4_E1_CAP, P4_E1_SAMPLE, P4_E1_SEED = 30.0, 1000, 20261130
P4_E1_ALL_MAX_H = 8.0
TOTAL_MAX_H = 40.0
S3_THRESHOLD = 300000                    # bytes (gzip): S3 stores a recipe for larger certificates
S1_MARGIN_GB, S3_MARGIN_GB, DISK_STOP_GB = 30.0, 20.0, 10.0
PASS2_CHUNK = 50
PROGRESS_EVERY = 120.0
GOOD_P1 = ("kill", "kept_gb_complete")
LABELS = ("KILL_CERT", "SURV_PROVED_Q", "SURV_3PRIMES", "UNDECIDED")
DEFAULT_ORDER = "RABQ-first"             # used if no pilot recommendation exists (sandbox tests only)
RECIPE_CODE_FILES = ("p03_core.py", "p05_engine.py", "p06_engine.py")
TINY = 300                               # a level with at most this many candidates may run --go without a pilot
# the accepted P06 level-7 pilot (sandbox 30 Nov and Windows 30 Nov 13:41, identical): the regression target of --level 7 --pilot
REG7 = {"kills": "c85c5a3a7fa1b5d95b187740f3f397afb8660003c337fdd912abfb37366a5f4d",
        "L": "dcb2124529a4d8c0df1e0aed518b3536a6d93e6efaa8e640a32007c567667564",
        "labels": "d78c494f3ed7cabfdad3bc57a33d8fe964588b6c354b682d89b2be6e3585d32d"}


def chunk_of(p):
    return int(hashlib.sha256(p.encode("ascii")).hexdigest()[:12], 16) % NCHUNK


def task_time(r):
    return max(float(r.get("t", 0.0) or 0.0), float(r.get("wall", 0.0) or 0.0))


# ---------------------------------------------------------------------------
# per-chunk journal (as in P04): crash-safe record of finished systems
# ---------------------------------------------------------------------------

class ChunkJournal:
    """journal/<name>.res.jsonl : one JSON line per finished system (flushed at once);
    journal/<name>.certs.gzs  : the certificates (one gzip member each), written BEFORE the
    line that refers to them.  A crash can leave a half-written last line or member; both
    are cut off when the journal is opened again, and every member is decompressed and
    compared with the SHA-256 in its line (a damaged one makes its system run again).
    finalize(): certs<n>/<name>.jsonl.gz and res<n>/<name>.jsonl.gz are put in place atomically
    (the results file last: it marks the chunk as finished)."""

    def __init__(self, rundir, name, members, n):
        self.name = name
        self.members = set(members)
        jd = os.path.join(rundir, "journal")
        os.makedirs(jd, exist_ok=True)
        self.res_path = os.path.join(jd, name + ".res.jsonl")
        self.gz_path = os.path.join(jd, name + ".certs.gzs")
        self.final_res = os.path.join(rundir, "res%d" % n, name + ".jsonl.gz")
        self.final_certs = os.path.join(rundir, "certs%d" % n, name + ".jsonl.gz")
        if not os.path.exists(self.gz_path) and os.path.exists(self.final_certs) and not os.path.exists(self.final_res):
            U.replace_retry(self.final_certs, self.gz_path)
        self.done = {}
        self.dropped = 0
        gz_size = os.path.getsize(self.gz_path) if os.path.exists(self.gz_path) else 0
        end_ok = 0
        if os.path.exists(self.res_path):
            with open(self.res_path, "rb") as f:
                data = f.read()
            cut = data.rfind(b"\n") + 1
            if cut < len(data):
                with open(self.res_path, "r+b") as f:
                    f.truncate(cut)
                data = data[:cut]
            fgz = open(self.gz_path, "rb") if gz_size else None
            try:
                for line in data.split(b"\n"):
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    p, rec = obj.get("p"), obj.get("r")
                    if p not in self.members or not isinstance(rec, dict):
                        continue
                    if "gz_off" in rec:
                        if rec["gz_off"] + rec["gz_len"] > gz_size:
                            self.dropped += 1
                            continue
                        fgz.seek(rec["gz_off"])
                        try:
                            raw = gzip.decompress(fgz.read(rec["gz_len"]))
                            good = raw.endswith(b"\n") and hashlib.sha256(raw[:-1]).hexdigest() == rec.get("cert_sha256")
                        except Exception:
                            good = False
                        if not good:
                            self.dropped += 1
                            continue
                    self.done[p] = rec
                    if "gz_off" in rec:
                        end_ok = max(end_ok, rec["gz_off"] + rec["gz_len"])
            finally:
                if fgz is not None:
                    fgz.close()
            if self.dropped:
                print("  (journal %s: %d finished systems had a missing or damaged certificate on disk; they are run again)"
                      % (name, self.dropped))
        if gz_size > end_ok:
            with open(self.gz_path, "r+b") as f:
                f.truncate(end_ok)
        self.fr = open(self.res_path, "ab")
        self.fg = open(self.gz_path, "ab")
        self.gz_pos = end_ok

    def complete(self):
        return len(self.done) == len(self.members)

    def add(self, p, rec, gz=None):
        if gz is not None:
            rec["gz_off"] = self.gz_pos
            rec["gz_len"] = len(gz)
            self.fg.write(gz)
            self.fg.flush()
            self.gz_pos += len(gz)
        self.fr.write((json.dumps({"p": p, "r": rec}, separators=(",", ":")) + "\n").encode("ascii"))
        self.fr.flush()
        self.done[p] = rec

    def finalize(self):
        for fh in (self.fg, self.fr):
            try:
                fh.flush()
                os.fsync(fh.fileno())
            except Exception:
                pass
            fh.close()
        os.makedirs(os.path.dirname(self.final_res), exist_ok=True)
        os.makedirs(os.path.dirname(self.final_certs), exist_ok=True)
        spans = sorted((r["gz_off"], r["gz_len"]) for r in self.done.values() if "gz_off" in r)
        pos, tiled = 0, True
        for off, ln in spans:
            if off != pos:
                tiled = False
                break
            pos += ln
        if tiled and pos == os.path.getsize(self.gz_path):
            U.replace_retry(self.gz_path, self.final_certs)
        else:
            with open(self.gz_path, "rb") as f:
                buf = b"".join((f.seek(off), f.read(ln))[1] for off, ln in spans)
            U.atomic_write_bytes(self.final_certs, buf)
            os.remove(self.gz_path)
        lines = []
        for p in sorted(self.done):
            rec = dict(self.done[p])
            rec.pop("gz_off", None)
            rec.pop("gz_len", None)
            lines.append(json.dumps({"p": p, "r": rec}, separators=(",", ":"), sort_keys=True))
        U.atomic_write_bytes(self.final_res, U.gz_bytes(U.list_text(lines).encode("ascii")))
        try:
            os.remove(self.res_path)
        except Exception:
            pass

    def close(self):
        for fh in (self.fg, self.fr):
            try:
                fh.close()
            except Exception:
                pass


Rec = collections.namedtuple("Rec", "status modp ttime t_check t_modp t_qc gz steps nfac stored method tried mem")


def compact(r):
    I = sys.intern
    st = r.get("status")
    steps = r.get("steps", [])
    tried = ";".join("%s:%s:%.1f" % (s.get("method"), s.get("status"), float(s.get("t") or s.get("wall") or 0)) for s in steps)
    mem = max([float(r.get("triage_mem_mb") or -1)] + [float(s.get("task_mem_mb") or -1) for s in steps])
    return Rec(I(st) if st else None, I(r["modp_status"]) if r.get("modp_status") else None, float(r.get("t_total", 0.0) or 0.0),
               float(r.get("t_check", 0.0) or 0.0), float(r.get("t_modp", 0.0) or 0.0),
               sum(float(s.get("t") or s.get("wall") or 0) for s in steps),
               int(r.get("cert_gz_bytes", 0) or 0) if st == "kill" else 0, int(r.get("cert_steps", 0) or 0) if st == "kill" else 0,
               len(r["factors"]) if st == "kill" and r.get("factors") is not None and r.get("method", "").find("RABQ") >= 0 else -1,
               I(r["stored"]) if r.get("stored") else None, I(r["method"]) if r.get("method") else None, tried, mem)


def read_results(path, full=False):
    out = {}
    for line in U.read_text(path).split("\n"):
        if line:
            obj = json.loads(line)
            out[obj["p"]] = obj["r"] if full else compact(obj["r"])
    return out


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------

class Runner:
    def __init__(self, args):
        self.args = args
        self.n = int(args.level)
        self.pilot = bool(args.pilot)
        self.rundir = os.path.abspath(args.rundir) if args.rundir else run_folder(self.n, self.pilot)
        self.W = max(1, args.workers)
        self.ram_gb = args.ram_gb
        self.redflags = []
        self.path = lambda *a: os.path.join(self.rundir, *a)
        n = self.n
        self.f = {"res": "res%d" % n, "certs": "certs%d" % n, "kills": "kills%d.txt.gz" % n, "L": "L%d.txt" % n,
                  "recipes": "recipes%d.jsonl" % n, "status": "status%d.tsv" % n, "labels": "L%d_labels.tsv" % n,
                  "summary": "summary%d.json" % n, "vsum": "verify%d_summary.json" % n,
                  "proj": "pilot_projection%d.json" % n}

    def ledger_add(self, label, sec):
        p = self.path("times.json")
        d = json.load(open(p)) if os.path.exists(p) else {}
        d[label] = d.get(label, 0.0) + sec
        U.atomic_write_json(p, d)

    def ledger(self):
        p = self.path("times.json")
        return json.load(open(p)) if os.path.exists(p) else {}

    def heartbeat(self, info):
        info = dict(info, pid=os.getpid(), heartbeat=time.time(), heartbeat_text=time.strftime("%Y-%m-%d %H:%M:%S"))
        U.atomic_write_json(self.path("progress.json"), info)

    def disk_check(self):
        free = U.free_disk_gb(self.rundir)
        if 0 <= free < DISK_STOP_GB:
            raise Fatal("free disk space is %.1f GB (< %.0f GB): stopping cleanly; free some space and run the same command again"
                        % (free, DISK_STOP_GB))
        return free

    def acquire_lock(self):
        lock = self.path("run.lock")
        if os.path.exists(lock):
            try:
                info = json.load(open(lock))
                hb = json.load(open(self.path("progress.json"))).get("heartbeat", 0) if os.path.exists(self.path("progress.json")) else 0
                try:
                    import psutil
                    alive = psutil.pid_exists(int(info.get("pid", -1)))
                except Exception:
                    alive = True
                if alive and time.time() - max(hb, info.get("time", 0)) < 300:
                    raise Fatal("another p06b_rankn.py seems to be running in %s (pid %s). If not, delete %s"
                                % (self.rundir, info.get("pid"), lock))
            except Fatal:
                raise
            except Exception:
                pass
            print("  (an old lock file was found; the previous run is not active any more -- taking over)")
        U.atomic_write_json(lock, {"pid": os.getpid(), "time": time.time()})

    def release_lock(self):
        try:
            os.remove(self.path("run.lock"))
        except Exception:
            pass

    # ----- inputs -----
    def load_inputs(self):
        print("\n" + "=" * 72)
        print("INPUT  (level %d)" % self.n)
        print("=" * 72)
        chk = self.chk
        n = self.n
        prev = U.prev_list(n, chk)
        print("  L_%d = %s: %d patterns, content SHA-256 %s" % (n - 1, prev["path"], prev["n"], prev["sha"]))
        print("    (%s)" % prev["source"])
        self.prev = prev
        self.l6path, self.l6_sha = prev["path"], prev["sha"]       # (names kept from P06: the list of the level below)
        self.c7path, hc, C7 = U.check_candidates(n, prev, chk, self.args.cands)
        print("  C%d.txt.gz: %s  (%s)" % (n, U.hash_line(self.c7path), self.c7path))
        self.c7_sha = hc
        self.ctrlpath, controls = U.load_controls(n, chk)
        s7 = set(C7)
        miss = [c for c in controls if c not in s7]
        if not chk.check(not miss, "all %d controls%d patterns are in C%d (%d missing)" % (len(controls), n, n, len(miss))):
            raise Fatal("a control pattern is missing from C%d -- the generator lost a REAL planar pattern; stop and report (%s)" % (n, miss[:3]))
        self.C7, self.controls, self.ctrlset = C7, controls, set(controls)
        groups = collections.defaultdict(list)
        for p in C7:
            groups[chunk_of(p)].append(p)
        self.chunks = [("c%04d" % j, groups.get(j, [])) for j in range(NCHUNK)]
        if self.pilot:
            self.chunks = [self.chunks[j] for j in PILOT_CHUNKS]
        if self.args.debug_limit:
            self.chunks = [(n, m[:self.args.debug_limit]) for n, m in self.chunks]
            print("  DEBUG: each chunk limited to its first %d patterns (sandbox testing only)" % self.args.debug_limit)
        self.universe = sorted(p for _, m in self.chunks for p in m)
        print("  chunks: %d (chunk of a pattern = first 48 bits of its SHA-256, mod %d; sizes %d..%d)"
              % (NCHUNK, NCHUNK, min(len(groups[j]) for j in range(NCHUNK)), max(len(groups[j]) for j in range(NCHUNK))))
        if self.pilot:
            print("  PILOT: chunks %s -> %d patterns (%d of them controls); pass 0 runs all %d controls"
                  % (", ".join(c for c, _ in self.chunks), len(self.universe), sum(1 for p in self.universe if p in self.ctrlset),
                     len(self.controls)))
        for nm in ("p03_core.py", "p03_cert_check.py", "p05_engine.py", "p06_engine.py"):
            a = os.path.join(HERE, nm)
            for other in ("P05", "P06"):
                b = os.path.join(HERE, "..", other, nm)
                if os.path.exists(b):
                    same = U.content_hash(a) == U.content_hash(b)
                    print("  %s in P06b is %s the %s copy" % (nm, "identical to" if same else "DIFFERENT from", other))
                    if not same:
                        raise Fatal("%s differs from the %s copy" % (nm, other))

    # ----- storage policy -----
    def storage_need(self, order=None):
        """Projected storage (upper 95% bounds) of the pilot for the given Q-stage order."""
        pj = os.path.join(run_folder(self.n, True), self.f["proj"])
        if os.path.exists(pj):
            d = json.load(open(pj))
            o = d.get("orders", {}).get(order or d.get("recommended_order"))
            if o:
                return o["S1_hi_gb"], o["S3_hi_gb"], "pilot, order %s (upper 95%% bounds)" % (order or d.get("recommended_order"))
            return d["storage"]["S1_hi_gb"], d["storage"]["S3_hi_gb"], "pilot (upper 95% bounds, recommended order)"
        return None, None, "no pilot"

    def choose_policy(self, verbose=True, s1=None, s3=None, order=None):
        free = U.free_disk_gb(HERE)
        if s1 is None:
            s1, s3, src = self.storage_need(order)
        else:
            src = "this pilot (upper 95% bounds)"
        if s1 is None:
            return None, free, s1, s3
        pol = "S1" if free >= s1 + S1_MARGIN_GB else ("S3" if free >= s3 + S3_MARGIN_GB else None)
        if verbose:
            print("  storage need, %s: S1 (keep all certificates) %.1f GB, S3 (recipes above 300 KB) %.1f GB" % (src, s1, s3))
            print("  free disk space on this drive: %.1f GB  -> rule: S1 if free >= S1 + %.0f GB; S3 if free >= S3 + %.0f GB"
                  % (free, S1_MARGIN_GB, S3_MARGIN_GB))
            print("  -> storage policy for the FULL run: %s" % (pol or "NONE (not enough disk space)"))
        return pol, free, s1, s3

    def load_config(self):
        cfgp = self.path("run_config.json")
        hashes = U.code_hashes()
        if os.path.exists(cfgp):
            cfg = json.load(open(cfgp))
            changed = [k for k in RECIPE_CODE_FILES + ("p06b_rankn.py", "p03_cert_check.py") if cfg["code_sha256"].get(k) != hashes.get(k)]
            if changed and not self.args.allow_code_change:
                raise Fatal("code files changed since this run started (%s). Results of different code versions must not be "
                            "mixed. Use --allow-code-change only if the orchestrator says so." % ", ".join(changed))
            if cfg["c7_content_sha256"] != self.c7_sha or cfg["l6_content_sha256"] != self.l6_sha or cfg.get("level") != self.n:
                raise Fatal("this run folder belongs to other inputs (level, C_n or L_{n-1} changed)")
            print("  resuming: run_config.json found (started %s, policy %s, Q-stage order %s)" % (cfg["started_text"], cfg["policy"], cfg["order"]))
            return cfg
        if self.pilot:
            pol = "S3"
            order = self.args.order or DEFAULT_ORDER
            print("  PILOT stores certificates with policy S3 (recipes above 300 KB), so that the recipe path is tested on")
            print("  this PC too.  The policy and Q-stage order for the FULL run are printed at the end (projection).")
        else:
            pj = os.path.join(run_folder(self.n, True), self.f["proj"])
            tiny = len(self.C7) <= TINY
            if not os.path.exists(pj) and not self.args.debug_policy and not tiny:
                raise Fatal("no finished pilot (pilot%d\\%s): run --pilot first" % (self.n, self.f["proj"]))
            if not os.path.exists(pj) and tiny:
                print("  no pilot: this level is tiny (|C%d| = %d <= %d), so the full run may start without one" % (self.n, len(self.C7), TINY))
            proj = json.load(open(pj)) if os.path.exists(pj) else {}
            order = self.args.order or proj.get("recommended_order") or DEFAULT_ORDER
            print("  Q-stage order: %s  (pilot recommendation: %s%s)" % (order, proj.get("recommended_order"),
                                                                          "; set by --order" if self.args.order else ""))
            pol, free, s1, s3 = self.choose_policy(order=order)
            if pol is None and tiny and not proj:
                pol = "S1" if free >= S1_MARGIN_GB else "S3"
                print("  storage policy for a tiny level without a pilot: %s (free disk %.1f GB)" % (pol, free))
            if self.args.debug_policy:
                pol = self.args.debug_policy
                print("  DEBUG: storage policy forced to %s (sandbox testing only)" % pol)
            if pol is None:
                raise Fatal("not enough free disk space for the projected storage (see above)")
        if order not in self.E.ORDERS:
            raise Fatal("unknown order %s" % order)
        import flint
        cfg = {"mode": "pilot" if self.pilot else "full", "level": self.n, "nchunk": NCHUNK, "chunk_rule": "sha256(pattern)[:12] hex mod nchunk",
               "pilot_chunks": list(PILOT_CHUNKS) if self.pilot else None, "debug_limit": self.args.debug_limit,
               "policy": pol, "order": order, "methods": list(self.E.ORDERS[order]), "s3_threshold_bytes": S3_THRESHOLD,
               "c7_path": self.c7path, "c7_content_sha256": self.c7_sha, "n_c7": len(self.C7),
               "l6_path": self.l6path, "l6_content_sha256": self.l6_sha, "controls_path": self.ctrlpath,
               "controls_content_sha256": U.content_hash(self.ctrlpath), "n_controls": len(self.controls),
               "prev_list_source": self.prev["source"],
               "code_sha256": hashes, "python_flint": flint.__version__,
               "params": {"P1_BUDGET": P1_BUDGET, "P2_BUDGET": P2_BUDGET, "METHOD_WEIGHTS": list(METHOD_WEIGHTS),
                          "TRIAGE_PRIME": self.E.TRIAGE_PRIME, "AUDIT_PRIMES": list(self.E.AUDIT_PRIMES)},
               "started": time.time(), "started_text": time.strftime("%Y-%m-%d %H:%M:%S"), "workers_at_start": self.W}
        U.atomic_write_json(cfgp, cfg)
        return cfg

    # ----- pipeline passes -----
    def make_job(self, key, p, budget):
        E = self.E
        return E.ChainJob(key, p, budget, self.cfg["methods"], METHOD_WEIGHTS, triage=True, stop_if_proper=False)

    def make_recipe(self, p, rec, passno):
        return {"pattern": p, "method": rec["method"], "factors": rec.get("factors"), "cert_sha256": rec["cert_sha256"],
                "cert_bytes": rec.get("cert_bytes"), "cert_gz_bytes": rec.get("cert_gz_bytes"), "cert_steps": rec.get("cert_steps"),
                "pass": passno, "code_sha256": {k: self.cfg["code_sha256"].get(k) for k in RECIPE_CODE_FILES},
                "python_flint": self.cfg["python_flint"], "certificate": "p03_core.chain_certificate_json via p05_engine.run_method"}

    def check_job_flags(self, job):
        """Red flags from one finished pipeline job."""
        for f in job.redflags:
            self.redflags.append(f)
            print("  [RED FLAG] " + f)
        if job.rec.get("modp_status") == "kill":
            for s in job.rec.get("steps", []):
                if s.get("method") == "replay-normal-RAB" and s.get("modp_status") == "gb_complete":
                    f = "%s: the triage mod 2^61-1 said kill, but the RAB replay mod the same prime found a complete basis" % job.p
                    self.redflags.append(f)
                    print("  [RED FLAG] " + f)

    def pass0(self):
        print("\n" + "=" * 72)
        print("PASS 0  the %d positive controls (exact planar sets: must NEVER be killed; mod p must never say kill)" % len(self.controls))
        print("=" * 72)
        donep = self.path("pass0_done.json")
        if os.path.exists(donep):
            print("  already done: %s" % json.load(open(donep))["outcomes"])
            return
        E = self.E
        ckp = os.path.join(self.rundir, "pass0_controls.jsonl")
        done = {}
        if os.path.exists(ckp):
            for line in open(ckp, "rb").read().split(b"\n"):
                if line.strip():
                    try:
                        o = json.loads(line)
                        done[o["p"]] = o["r"]
                    except Exception:
                        pass
        todo = [p for p in self.controls if p not in done]
        t0 = time.time()
        if todo:
            fh = open(ckp, "ab")
            def on_final(job):
                self.check_job_flags(job)
                if job.rec.get("status") == "kill":
                    raise Fatal("POSITIVE CONTROL %s WAS KILLED -- this must never happen; stop and report" % job.p)
                if job.rec.get("modp_status") == "kill":
                    raise Fatal("the mod-p triage said 'kill' for the POSITIVE CONTROL %s -- stop and report" % job.p)
                fh.write((json.dumps({"p": job.p, "r": job.rec}, separators=(",", ":")) + "\n").encode("ascii"))
                fh.flush()
                done[job.p] = job.rec
            pool = E.Pool6(min(self.W, len(todo)), HERE)
            try:
                E.run_jobs(pool, (self.make_job(p, p, P1_BUDGET) for p in todo), on_final, progress_every=PROGRESS_EVERY,
                           progress_fn=lambda: print("    pass 0: %d / %d controls" % (len(done), len(self.controls))))
            finally:
                pool.terminate_all()
                fh.close()
        self.ledger_add("pass0", time.time() - t0)
        out = collections.Counter(done[p].get("status") for p in self.controls)
        print("  outcomes: %s" % dict(sorted(out.items())))
        print("  [OK]   no positive control was killed; the mod-p triage never said 'kill' for a control")
        U.atomic_write_json(donep, {"outcomes": dict(out), "time": time.time() - t0})

    def pipeline_pass(self, label, passno, chunks, budget, total_systems, workers=None):
        E = self.E
        W = workers or self.W
        RES = self.f["res"]
        todo = [(n, m) for n, m in chunks if not os.path.exists(self.path(RES, n + ".jsonl.gz"))]
        done_chunks = len(chunks) - len(todo)
        journals = {}
        jdir = self.path("journal")
        for n, m in todo:
            if os.path.exists(os.path.join(jdir, n + ".res.jsonl")) or os.path.exists(os.path.join(jdir, n + ".certs.gzs")):
                J = ChunkJournal(self.rundir, n, m, self.n)
                if J.complete():
                    J.finalize()
                    done_chunks += 1
                else:
                    journals[n] = J
        size_of = {n: len(m) for n, m in chunks}
        finished = lambda n: os.path.exists(self.path(RES, n + ".jsonl.gz"))
        done_count = lambda: (sum(size_of[n] for n, _ in chunks if finished(n)) + sum(len(J.done) for J in journals.values()))
        start_done = done_count()
        print("  %s: %d systems in %d chunks; already done: %d systems (%d chunks finished)"
              % (label, total_systems, len(chunks), start_done, done_chunks))
        order = [(n, m) for n, m in todo if not finished(n)]
        if not order:
            return
        policy = self.cfg["policy"]
        st = collections.Counter()
        t_sess = time.time()
        last_tick = [time.time()]
        stats = {"n": 0}

        def jobs():
            for n, m in order:
                J = journals.get(n)
                if J is None:
                    if finished(n):
                        continue
                    J = ChunkJournal(self.rundir, n, m, self.n)
                    if J.complete():
                        J.finalize()
                        continue
                    journals[n] = J
                for p in m:
                    if p not in J.done:
                        job = self.make_job(json.dumps([n, p]), p, budget)
                        job.chunk = n
                        yield job

        def on_final(job):
            n, p = job.chunk, job.p
            rec = dict(job.rec)
            rec["pass"] = passno
            self.check_job_flags(job)
            gz = job.cert_gz
            s = rec.get("status")
            if s == "kill":
                if not rec.get("cert_ok"):
                    raise Fatal("internal error: kill without an accepted certificate (%s)" % p)
                if p in self.ctrlset:
                    raise Fatal("POSITIVE CONTROL %s WAS KILLED -- this must never happen; stop and report" % p)
                if policy == "S3" and len(gz) > S3_THRESHOLD:
                    rec["stored"] = "recipe"
                    rec["recipe"] = self.make_recipe(p, rec, passno)
                    gz = None
                else:
                    rec["stored"] = "full"
            else:
                gz = None
            st[s] += 1
            stats["n"] += 1
            J = journals[n]
            J.add(p, rec, gz)
            if J.complete():
                J.finalize()
                del journals[n]

        def progress():
            now = time.time()
            d = done_count()
            self.ledger_add(label, now - last_tick[0])
            last_tick[0] = now
            r = (d - start_done) / max(1e-9, now - t_sess)
            eta = (total_systems - d) / r if r > 0 else float("nan")
            free = self.disk_check()
            print("  [%s %s] %d / %d (%.1f%%)  rate %.2f/s  ETA this pass %s | this session: %s | free disk %.0f GB"
                  % (time.strftime("%H:%M"), label, d, total_systems, 100.0 * d / max(1, total_systems), r, U.fmt_h(eta),
                     dict(sorted(st.items())), free))
            sys.stdout.flush()
            self.heartbeat({"pass": label, "done": d, "total": total_systems, "rate_per_s": r, "eta_pass_s": eta,
                            "outcomes_this_session": dict(st), "free_disk_gb": free})

        self.heartbeat({"pass": label, "done": start_done, "total": total_systems})
        self.E.C.set_memory_budget(self.ram_gb * 1024.0, W)
        pool = E.Pool6(max(1, min(W, total_systems - start_done)), HERE)
        try:
            E.run_jobs(pool, jobs(), on_final, progress_fn=progress, progress_every=PROGRESS_EVERY)
        finally:
            pool.terminate_all()
            for J in journals.values():
                J.close()
            self.ledger_add(label, time.time() - last_tick[0])
            self.E.C.set_memory_budget(self.ram_gb * 1024.0, self.W)
        print("  %s: session finished in %s wall: %s (killed workers %d, recycled %d, largest worker memory %.0f MB)"
              % (label, U.fmt_h(time.time() - t_sess), dict(sorted(st.items())), pool.restarts, pool.recycled, pool.mem_max))
        self.mem_max = max(getattr(self, "mem_max", 0.0), pool.mem_max)
        mm = self.ledger().get("mem_max_mb", 0.0)
        d = json.load(open(self.path("times.json"))) if os.path.exists(self.path("times.json")) else {}
        d["mem_max_mb"] = max(mm, pool.mem_max)
        U.atomic_write_json(self.path("times.json"), d)

    def pass1(self):
        print("\n" + "=" * 72)
        print("PASS 1  triage + Q stage (%s), budget %.0f s per system, %d workers" % (" -> ".join(self.cfg["methods"]), P1_BUDGET, self.W))
        print("=" * 72)
        if os.path.exists(self.path("pass1_done.json")):
            print("  already done")
            return
        self.pipeline_pass("pass1", 1, self.chunks, P1_BUDGET, len(self.universe))
        if any(not os.path.exists(self.path(self.f["res"], n + ".jsonl.gz")) for n, _ in self.chunks):
            raise Fatal("pass 1 incomplete")
        U.atomic_write_json(self.path("pass1_done.json"), {"time": time.time(), "wall_s": self.ledger().get("pass1", 0)})

    def load_all_results(self, prefix):
        d = self.path(self.f["res"])
        files = sorted(fn for fn in os.listdir(d) if fn.startswith(prefix) and fn.endswith(".jsonl.gz")) if os.path.isdir(d) else []
        R = {}
        for fn in files:
            R.update(read_results(os.path.join(d, fn)))
        return R

    def load_recipes(self):
        d = self.path(self.f["res"])
        out = []
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.endswith(".jsonl.gz"):
                for line in U.read_text(os.path.join(d, fn)).split("\n"):
                    if line and '"recipe"' in line:
                        obj = json.loads(line)
                        if obj["r"].get("status") == "kill" and obj["r"].get("stored") == "recipe":
                            out.append(obj["r"]["recipe"])
        return out

    def final_records(self):
        R = self.load_all_results("c")
        R.update(self.load_all_results("q"))
        R.update(self.load_all_results("m"))
        return R

    def pass2(self):
        print("\n" + "=" * 72)
        print("PASS 2  systems pass 1 could not decide, budget up to %.0f s; then a memory retry round" % P2_BUDGET)
        print("=" * 72)
        if os.path.exists(self.path("pass2_done.json")):
            print("  already done")
            return
        lp = self.path("pass2_list.json")
        if not os.path.exists(lp):
            R1 = self.load_all_results("c")
            if len(R1) != len(self.universe):
                raise Fatal("pass-1 results incomplete (%d of %d)" % (len(R1), len(self.universe)))
            todo = sorted(p for p, r in R1.items() if r.status not in GOOD_P1)
            why = collections.Counter(R1[p].status for p in todo)
            t1 = self.ledger().get("pass1", 0.0)
            kills = [r for r in R1.values() if r.status == "kill"]
            t3 = sum(r.t_check for r in kills) * 1.25 / self.W
            kept = [r for r in R1.values() if r.status == "kept_gb_complete"]
            t4 = (2 * P4_MODP_CAP * (len(kept) + len(todo)) + (len(kept) + len(todo)) * P4_E1_CAP) / self.W
            B = P2_BUDGET
            worst2 = len(todo) * (B + 15.0) / self.W * 1.5
            total = t1 + worst2 + t3 + t4
            print("  pass 1 took %s wall; %d systems go to pass 2: %s" % (U.fmt_h(t1), len(todo), dict(sorted(why.items()))))
            print("  projection: pass 2 at most %s (every system using its full %.0f s, +50%% for the memory retry round),"
                  " pass 3 ~%s, pass 4 at most ~%s -> total at most %s (rule: <= %.0f h)"
                  % (U.fmt_h(worst2), B, U.fmt_h(t3), U.fmt_h(t4), U.fmt_h(total), TOTAL_MAX_H))
            if total > TOTAL_MAX_H * 3600 and todo:
                B = max(10.0, (TOTAL_MAX_H * 3600 - t1 - t3 - t4) * self.W / len(todo) / 1.5 - 15.0)
                B = min(B, P2_BUDGET)
                print("  [NOTE] the 40 h rule requires a smaller pass-2 budget: %.0f s per system" % B)
            U.atomic_write_json(lp, {"patterns": todo, "budget": B, "reasons": dict(why),
                                     "projection_s": {"pass1": t1, "pass2_worst": worst2, "pass3": t3, "pass4": t4}})
        L = json.load(open(lp))
        todo, B = L["patterns"], L["budget"]
        print("  %d systems, budget %.0f s each" % (len(todo), B))
        if todo:
            chunks = [("q%04d" % (i // PASS2_CHUNK), todo[i:i + PASS2_CHUNK]) for i in range(0, len(todo), PASS2_CHUNK)]
            self.pipeline_pass("pass2", 2, chunks, B, len(todo))
            if any(not os.path.exists(self.path(self.f["res"], n + ".jsonl.gz")) for n, _ in chunks):
                raise Fatal("pass 2 incomplete")
        # memory retry round: systems that are still not killed and had a memory stop in pass 2
        mp = self.path("pass2m_list.json")
        if not os.path.exists(mp):
            R2 = self.load_all_results("q")
            again = []
            for p in todo:
                r = R2[p]
                if r.status != "kill" and ("hard_mem" in r.tried or "cap_mem" in r.tried or r.status in ("kept_hard_mem",)):
                    again.append(p)
            U.atomic_write_json(mp, {"patterns": again, "budget": B, "workers": max(1, self.W // 3)})
        M = json.load(open(mp))
        if M["patterns"]:
            print("  MEMORY RETRY ROUND: %d systems had a memory stop; again with %d workers (%.1f GB each)"
                  % (len(M["patterns"]), M["workers"], self.ram_gb / M["workers"]))
            chunks = [("m%04d" % (i // PASS2_CHUNK), M["patterns"][i:i + PASS2_CHUNK]) for i in range(0, len(M["patterns"]), PASS2_CHUNK)]
            self.pipeline_pass("pass2m", 2, chunks, M["budget"], len(M["patterns"]), workers=M["workers"])
        U.atomic_write_json(self.path("pass2_done.json"), {"time": time.time(), "budget": B, "n": len(todo), "n_retry": len(M["patterns"])})

    def write_lists(self):
        print("\n" + "=" * 72)
        print("LISTS after passes 1-2 (this script's own result; pass 3 must reproduce them)")
        print("=" * 72)
        fin = self.final_records()
        if set(fin) != set(self.universe):
            raise Fatal("results do not cover the pattern list exactly")
        kills = sorted(p for p, r in fin.items() if r.status == "kill")
        kset = set(kills)
        L7 = [p for p in self.universe if p not in kset]
        recipes = sorted(self.load_recipes(), key=lambda r: r["pattern"])
        rp = {r["pattern"] for r in recipes}
        if sorted(rp) != sorted(p for p in kills if fin[p].stored == "recipe"):
            raise Fatal("recipe records do not match the recipe-only kills")
        F = self.f
        hk = U.write_list(self.path(F["kills"]), kills)
        hl = U.write_list(self.path(F["L"]), L7)
        raw = "".join(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n" for r in recipes)
        U.atomic_write_bytes(self.path(F["recipes"]), raw.encode("ascii"))
        print("  %-15s: %d patterns   %s" % (F["kills"], len(kills), U.hash_line(self.path(F["kills"]))))
        print("  %-15s: %d patterns   %s" % (F["L"], len(L7), U.hash_line(self.path(F["L"]))))
        print("  %-15s: %d recipes" % (F["recipes"], len(recipes)))
        nfull = sum(1 for p in kills if fin[p].stored == "full")
        cd = self.path(F["certs"])
        gzb = sum(os.path.getsize(os.path.join(cd, f)) for f in os.listdir(cd)) if os.path.isdir(cd) else 0
        print("  stored certificates: %d in %s\\ (%.2f GB on disk); recipe-only: %d" % (nfull, F["certs"], gzb / 1e9, len(recipes)))
        if [p for p in kills if p in self.ctrlset]:
            raise Fatal("controls in the kill list")
        U.atomic_write_json(self.path("lists_t1.json"), {"kills_content_sha256": hk, "L7_content_sha256": hl,
                                                          "n_kills": len(kills), "n_L7": len(L7), "n_recipes": len(recipes)})
        return fin

    def pass3(self):
        print("\n" + "=" * 72)
        print("PASS 3  independent re-check (p06b_verifyn.py, separate program; its own log: p06b_verifyn.log in the run folder)")
        print("=" * 72)
        t1 = json.load(open(self.path("lists_t1.json")))
        sp = self.path(self.f["vsum"])
        if not (os.path.exists(sp) and json.load(open(sp)).get("result") == "PASS"):
            cmd = [sys.executable, os.path.join(HERE, "p06b_verifyn.py"), "--dir", self.rundir, "--workers", str(self.W),
                   "--ram-gb", str(self.ram_gb)]
            print("  running: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd))
            sys.stdout.flush()
            t0 = time.time()
            last = time.time()
            proc = subprocess.Popen(cmd)
            try:
                while proc.poll() is None:
                    time.sleep(2.0)
                    if time.time() - last >= PROGRESS_EVERY:
                        self.ledger_add("pass3", time.time() - last)
                        last = time.time()
                        self.heartbeat({"pass": "pass3", "elapsed_s": time.time() - t0})
            except KeyboardInterrupt:
                try:
                    proc.wait(60)
                except Exception:
                    proc.kill()
                raise
            finally:
                self.ledger_add("pass3", time.time() - last)
            if proc.returncode == 130:
                raise KeyboardInterrupt()
            if not os.path.exists(sp):
                raise Fatal("p06b_verifyn.py did not finish (exit code %s)" % proc.returncode)
        v = json.load(open(sp))
        print("  p06b_verifyn.py result: %s" % v.get("result"))
        print("  verified kills: %s (stored %s, from recipes %s); certificates failing: %s; heredity check: %s"
              % (v.get("n_kills"), v.get("n_stored_ok"), v.get("n_recipe_ok"), v.get("n_failed"), v.get("heredity")))
        ok_k = v.get("kills_content_sha256") == t1["kills_content_sha256"]
        ok_l = v.get("L_content_sha256") == t1["L7_content_sha256"]
        self.chk.check(ok_k, "kill list: pass 3 content hash %s = this script's" % v.get("kills_content_sha256"))
        self.chk.check(ok_l, "L%d      : pass 3 content hash %s = this script's" % (self.n, v.get("L_content_sha256")))
        if v.get("result") != "PASS" or not ok_k or not ok_l:
            raise Fatal("pass 3 (independent re-check) failed or disagrees -- stop and report")
        return v

    def pass4(self):
        print("\n" + "=" * 72)
        print("PASS 4  survivor audit")
        print("=" * 72)
        E = self.E
        L7 = U.read_list(self.path(self.f["L"]))
        ck = self.open_ck("pass4a.jsonl")
        todo = [p for p in L7 if p not in ck]
        print("  (a) complete Groebner bases mod 2^62-57 and 2^63-25, cap %.0f s each, for all %d kept patterns; already done: %d"
              % (P4_MODP_CAP, len(L7), len(L7) - len(todo)))
        self.run_simple("pass4a.jsonl", ck, [(p, "p06_modp", {"pstr": p, "primes": list(E.AUDIT_PRIMES), "time_cap": P4_MODP_CAP}, P4_MODP_HARD)
                                             for p in todo], ("status", "modp", "t", "wall", "error"), "pass4a")
        A = {p: ck[p] for p in L7}
        ck2 = self.open_ck("pass4b.jsonl")
        sample = sorted(random.Random(P4_E1_SEED).sample(L7, min(P4_E1_SAMPLE, len(L7))))
        def run_e1(lst, what):
            todo = [p for p in lst if p not in ck2]
            print("  (b) E1 (python-flint Buchberger over Q, hard cap %.0f s) on %s: %d patterns, already done %d"
                  % (P4_E1_CAP, what, len(lst), len(lst) - len(todo)))
            self.run_simple("pass4b.jsonl", ck2, [(p, "flint_naive", {"pstr": p}, P4_E1_CAP) for p in todo],
                            ("status", "t", "wall", "gb_len", "error", "task_mem_mb"), "pass4b")
        run_e1(sample, "the fixed random sample (seed %d)" % P4_E1_SEED)
        ts = [min(P4_E1_CAP, task_time(ck2[p])) if ck2[p].get("status") in ("kill", "gb_complete") else P4_E1_CAP for p in sample]
        mean = sum(ts) / max(1, len(ts))
        proj_all = len(L7) * mean / self.W
        print("  E1 sample: %s ; mean %.2f s per pattern -> all %d kept patterns: %s wall"
              % (dict(collections.Counter(ck2[p].get("status") for p in sample)), mean, len(L7), U.fmt_h(proj_all)))
        dp = self.path("pass4_e1_decision.json")
        if os.path.exists(dp):
            all_ok = json.load(open(dp))["all"]
        else:
            so_far = sum(v for k, v in self.ledger().items() if k.startswith("pass"))
            all_ok = proj_all <= P4_E1_ALL_MAX_H * 3600 and so_far + proj_all <= TOTAL_MAX_H * 3600
            U.atomic_write_json(dp, {"all": all_ok, "proj_all_s": proj_all})
        if len(sample) == len(L7):
            scope = "all"
        elif all_ok:
            print("  -> within %.0f h: running E1 on ALL kept patterns" % P4_E1_ALL_MAX_H)
            run_e1(L7, "all kept patterns")
            scope = "all"
        else:
            print("  -> above %.0f h: E1 is reported for the sample only" % P4_E1_ALL_MAX_H)
            scope = "sample"
        U.atomic_write_json(self.path("pass4_done.json"), {"time": time.time(), "e1_scope": scope})
        return A, dict(ck2), scope, sample

    def open_ck(self, name):
        p = self.path(name)
        out = {}
        if os.path.exists(p):
            data = open(p, "rb").read()
            cut = data.rfind(b"\n") + 1
            if cut < len(data):
                with open(p, "r+b") as f:
                    f.truncate(cut)
                data = data[:cut]
            for line in data.split(b"\n"):
                if line:
                    try:
                        o = json.loads(line)
                        out[o["id"]] = o["res"]
                    except Exception:
                        pass
        return out

    def run_simple(self, name, ck, tasks, keep, label):
        if not tasks:
            return
        fh = open(self.path(name), "ab")
        tl = [time.time()]
        def on_result(tid, res):
            r = {k: res.get(k) for k in keep}
            ck[tid] = r
            fh.write((json.dumps({"id": tid, "res": r}, separators=(",", ":")) + "\n").encode("ascii"))
            fh.flush()
        def prog():
            self.ledger_add("pass4", time.time() - tl[0]); tl[0] = time.time()
            print("  [%s %s] %d done" % (time.strftime("%H:%M"), label, len(ck))); sys.stdout.flush()
            self.heartbeat({"pass": label, "done": len(ck)})
        pool = self.E.Pool6(min(self.W, len(tasks)), HERE)
        try:
            pool.run(tasks, on_result, progress_every=PROGRESS_EVERY, progress_fn=prog)
        finally:
            pool.terminate_all()
            fh.close()
            self.ledger_add("pass4", time.time() - tl[0])

    # ----- labels and outputs -----
    def labels_and_outputs(self, fin, A, B):
        print("\n" + "=" * 72)
        print("LABELS AND OUTPUT FILES")
        print("=" * 72)
        R1, R2, R2m = self.load_all_results("c"), self.load_all_results("q"), self.load_all_results("m")
        P2s, P3s = str(self.E.AUDIT_PRIMES[0]), str(self.E.AUDIT_PRIMES[1])
        kset = set(U.read_list(self.path(self.f["kills"])))
        lab, flags, e1c = {}, [], []
        hdr = ["pattern", "colours", "label", "decided_in_pass", "pass1_status", "pass1_time_s", "pass2_status", "pass2_time_s",
               "modp_2^61-1", "modp_2^62-57", "modp_2^63-25", "E1_over_Q", "E1_time_s", "cert_storage", "cert_gz_bytes",
               "cert_steps", "n_rab_factors", "control", "method", "methods_tried"]
        fmt = lambda x: "%.3f" % x
        tmp = self.path(self.f["status"] + ".tmp")
        with open(tmp, "w", encoding="ascii", newline="\n") as fo:
            fo.write("\t".join(hdr) + "\n")
            for p in self.universe:
                r, r1 = fin[p], R1[p]
                r2 = R2m.get(p) or R2.get(p)
                a = (A.get(p) or {}).get("modp") or {}
                b = B.get(p)
                m1, m2, m3 = r.modp, a.get(P2s, [None])[0], a.get(P3s, [None])[0]
                bs = b.get("status") if b else None
                if p in kset:
                    L = "KILL_CERT"
                elif bs == "gb_complete":
                    L = "SURV_PROVED_Q"
                elif bs == "kill":
                    L = "UNDECIDED"
                    e1c.append(p)
                elif m1 == "gb_complete" and m2 == "gb_complete" and m3 == "gb_complete":
                    L = "SURV_3PRIMES"
                else:
                    L = "UNDECIDED"
                if p not in kset:
                    ms = [m for m in (m1, m2, m3) if m in ("kill", "gb_complete")]
                    if bs == "kill" and "gb_complete" in ms:
                        flags.append("E1 over Q found a constant for %s, but a prime gives a complete basis without one" % p)
                    if "kill" in ms and "gb_complete" in ms:
                        flags.append("the primes disagree for %s: %s / %s / %s" % (p, m1, m2, m3))
                    if L == "SURV_PROVED_Q" and "kill" in ms:
                        flags.append("proved survivor %s, but a prime says kill" % p)
                lab[p] = L
                isk = r.status == "kill"
                fo.write("\t".join(str(x) for x in (
                    p, int(max(p)) + 1, L, 2 if r2 is not None else 1, r1.status, fmt(r1.ttime),
                    r2.status if r2 else "-", fmt(r2.ttime) if r2 else "-", m1 or "-", m2 or "-", m3 or "-",
                    bs or "-", fmt(task_time(b)) if b else "-", r.stored or "-", r.gz if isk else "-",
                    r.steps if isk else "-", r.nfac if isk and r.nfac >= 0 else "-", 1 if p in self.ctrlset else 0,
                    r.method or "-", r.tried or "-")) + "\n")
        F = self.f
        U.replace_retry(tmp, self.path(F["status"]))
        L7 = U.read_list(self.path(F["L"]))
        lt = "pattern\tcolours\tlabel\n" + "".join("%s\t%d\t%s\n" % (p, int(max(p)) + 1, lab[p]) for p in L7)
        U.atomic_write_bytes(self.path(F["labels"]), lt.encode("ascii"))
        print("  %-15s: %d lines + header   %s" % (F["status"], len(self.universe), U.hash_line(self.path(F["status"]))))
        print("  %-15s: %d lines + header   %s" % (F["labels"], len(L7), U.hash_line(self.path(F["labels"]))))
        for f in flags[:20]:
            print("  [RED FLAG] " + f)
        if not flags:
            print("  [OK]   no contradictions between the certificates, the three primes and E1 over Q")
        self.redflags.extend(flags)
        self.e1_const = e1c
        return lab

    def final_report(self, fin, lab, ver, scope, sample):
        N = len(self.universe)
        cnt = collections.Counter(lab.values())
        bycol = collections.defaultdict(collections.Counter)
        for p in self.universe:
            bycol[int(max(p)) + 1][lab[p]] += 1
        kept = N - cnt["KILL_CERT"]
        print("\n" + "=" * 72)
        n = self.n
        print("FINAL REPORT (level %d)%s" % (n, "  --  PILOT (2 chunks only; numbers are NOT the level-%d result)" % n if self.pilot else ""))
        print("=" * 72)
        print("  patterns tested: %d%s" % (N, "   (|C%d|; SzO Table 9, #CGM at n = %d: %s)" % (n, n, "{:,}".format(U.SZO_C[n]) if n in U.SZO_C else "-")
                                           if not self.pilot else " (pilot)"))
        print("  KILL_CERT      : %6d   (certificate verified in pass 3)" % cnt["KILL_CERT"])
        if n in U.SZO_L and not self.pilot:
            ref = "(SzO Table 9, '#CGM up to (5)' at n = %d: %s; difference %+d; not interpreted -- recertification first)" % (
                n, "{:,}".format(U.SZO_L[n]), kept - U.SZO_L[n])
        elif not self.pilot:
            ref = "(SzO Table 9 gives no '#CGM up to (5)' count at n = %d)" % n
        else:
            ref = ""
        print("  kept (|L%d|)    : %6d   %s" % (n, kept, ref))
        print("    SURV_PROVED_Q: %6d   (python-flint Buchberger over Q: complete basis, no constant)" % cnt["SURV_PROVED_Q"])
        print("    SURV_3PRIMES : %6d   (proper ideal mod 3 primes; heuristic, NOT a proof)" % cnt["SURV_3PRIMES"])
        print("    UNDECIDED    : %6d" % cnt["UNDECIDED"])
        print("  E1 over Q was run on: %s" % ("all kept patterns" if scope == "all" else "the fixed sample of %d kept patterns" % len(sample)))
        print("\n  by number of colours:")
        print("    colours |  patterns |  KILL_CERT |   kept | PROVED_Q | 3PRIMES | UNDECIDED")
        for kk in sorted(bycol):
            c = bycol[kk]
            tot = sum(c.values())
            print("    %7d | %9d | %10d | %6d | %8d | %7d | %9d" % (kk, tot, c["KILL_CERT"], tot - c["KILL_CERT"], c["SURV_PROVED_Q"],
                                                                      c["SURV_3PRIMES"], c["UNDECIDED"]))
        meth = collections.Counter(fin[p].method for p in self.universe if fin[p].status == "kill")
        uc = collections.Counter(fin[p].status for p in self.universe if lab[p] == "UNDECIDED")
        print("\n  kills by method: %s" % dict(meth))
        print("  UNDECIDED by final pipeline outcome: %s" % dict(uc))
        print("  UNDECIDED where E1 over Q found a constant (no checked certificate, so kept): %d" % len(self.e1_const))
        us = set(self.universe)
        cin = [p for p in self.controls if p in us]
        ck = [p for p in cin if lab[p] == "KILL_CERT"]
        print("  positive controls in this pattern list: %d, killed: %d  (pass 0 checked all %d)" % (len(cin), len(ck), len(self.controls)))
        led = self.ledger()
        print("  wall time per pass on this PC: %s" % ", ".join("%s %s" % (k, U.fmt_h(v)) for k, v in sorted(led.items()) if k.startswith("pass")))
        print("  largest worker memory: %.0f MB" % led.get("mem_max_mb", 0.0))
        p2 = json.load(open(self.path("pass2_list.json")))
        lists = json.load(open(self.path("lists_t1.json")))
        F = self.f
        summary = {"mode": "pilot" if self.pilot else "full", "level": n, "n_patterns": N, "labels": dict(cnt), "kept": kept,
                   "szo_C": U.SZO_C.get(n), "szo_L": U.SZO_L.get(n), "by_colours": {str(k): dict(v) for k, v in bycol.items()},
                   "kills_by_method": dict(meth), "undecided_by_pipeline": dict(uc), "undecided_e1_constant": len(self.e1_const),
                   "undecided_e1_constant_patterns": sorted(self.e1_const)[:1000], "controls_in_list": len(cin), "controls_killed": len(ck),
                   "lists": lists, "verify%d" % n: ver, "policy": self.cfg["policy"], "order": self.cfg["order"], "e1_scope": scope,
                   "wall_s": led, "red_flags": self.redflags[:200], "n_red_flags": len(self.redflags), "code_sha256": self.cfg["code_sha256"],
                   "C_content_sha256": self.c7_sha, "n_C": len(self.C7), "L_prev_content_sha256": self.l6_sha,
                   "L_prev_path": self.l6path,
                   "pass2": {k: v for k, v in p2.items() if k != "patterns"}, "pass2_n": len(p2["patterns"]),
                   "L%d_content_sha256" % n: U.content_hash(self.path(F["L"])), "kills_content_sha256": U.content_hash(self.path(F["kills"])),
                   "status%d_content_sha256" % n: U.content_hash(self.path(F["status"])),
                   "L%d_labels_content_sha256" % n: U.content_hash(self.path(F["labels"])), "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
        if n == 7 and self.pilot and not self.args.debug_limit:
            # REGRESSION TEST (P06b T1): the level-n code at n = 7 must reproduce the accepted P06 pilot exactly
            ref = {"kills": REG7["kills"], "L": REG7["L"], "labels": REG7["labels"]}
            got = {"kills": summary["kills_content_sha256"], "L": summary["L7_content_sha256"], "labels": summary["L7_labels_content_sha256"]}
            for k_ in ("kills", "L", "labels"):
                self.chk.check(got[k_] == ref[k_], "REGRESSION vs the P06 level-7 pilot: %s content hash %s %s %s..."
                               % (k_, got[k_][:16] + "...", "=" if got[k_] == ref[k_] else "!=", ref[k_][:16]))
            summary["regression_p06_pilot7"] = {k_: got[k_] == ref[k_] for k_ in got}
        U.atomic_write_json(self.path(F["summary"]), summary)
        print("  %s written (%s)" % (F["summary"], U.hash_line(self.path(F["summary"]))))
        for nm in (F["L"], F["kills"], F["status"], F["labels"]):
            h = U.content_hash(self.path(nm))
            with open(self.path(nm) + ".content.sha256", "w", encoding="ascii", newline="\n") as f:
                f.write("%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n" % (h, nm))
        return summary, ck

    # ----- pilot: method measurement and projection -----
    def passM(self, fin):
        print("\n" + "=" * 72)
        print("PASS M (pilot only)  the three Q-stage methods on the same systems: time and certificate size")
        print("=" * 72)
        E = self.E
        targets = sorted(p for p in self.universe if fin[p].modp == "kill")
        ckp = self.path("passM.jsonl")
        done = {}
        if os.path.exists(ckp):
            for line in open(ckp, "rb").read().split(b"\n"):
                if line.strip():
                    try:
                        o = json.loads(line)
                        done[o["p"]] = o["r"]
                    except Exception:
                        pass
        todo = [p for p in targets if p not in done]
        print("  %d pilot systems where the triage said kill; each method separately, cap %.0f s (hard %.0f s); already done %d"
              % (len(targets), PM_CAP, E.hard_limit(PM_CAP), len(targets) - len(todo)))
        t0 = time.time()
        if todo:
            fh = open(ckp, "ab")
            def on_final(job):
                for f in job.redflags:
                    self.redflags.append(f)
                    print("  [RED FLAG] " + f)
                fh.write((json.dumps({"p": job.p, "r": job.rec}, separators=(",", ":")) + "\n").encode("ascii"))
                fh.flush()
                done[job.p] = job.rec
            jobs = (E.ChainJob(p, p, PM_CAP, list(E.COMPARED), None, triage=False, stop_if_proper=False, keep_cert=False,
                               independent=True) for p in todo)
            pool = E.Pool6(min(self.W, len(todo)), HERE)
            try:
                def progM():
                    print("  [%s pass M] %d / %d" % (time.strftime("%H:%M"), len(done), len(targets)))
                    self.heartbeat({"pass": "passM", "done": len(done), "total": len(targets)})
                E.run_jobs(pool, jobs, on_final, progress_every=PROGRESS_EVERY, progress_fn=progM)
            finally:
                pool.terminate_all()
                fh.close()
            self.mem_max = max(getattr(self, "mem_max", 0.0), pool.mem_max)
        self.ledger_add("passM", time.time() - t0)
        return {p: done[p] for p in targets}

    def pilot_projection(self, fin, ver, M):
        print("\n" + "=" * 72)
        print("PILOT -> PROJECTION FOR THE FULL RUN (|C%d| = %d systems, %d workers on this PC)" % (self.n, len(self.C7), self.W))
        print("=" * 72)
        E = self.E
        N, n, W = len(self.C7), len(self.universe), self.W
        scale = N / max(1, n)
        led = self.ledger()
        # per method statistics on the same systems
        per = {m: {"ok": 0, "t": [], "gz": [], "bytes": [], "tcheck": [], "fail": collections.Counter()} for m in E.COMPARED}
        rows = []
        for p, r in M.items():
            st = {s["method"]: s for s in r.get("steps", [])}
            tf = float(st.get("replay-normal-RABQ", {}).get("t_factor") or 0.0)
            row = {}
            for m in E.COMPARED:
                s = st.get(m, {})
                t = float(s.get("t") or s.get("wall") or 0.0) + (tf if m == "q-normal-RABQ" else 0.0)
                ok = s.get("status") == "cert_ok"
                row[m] = (ok, t, int(s.get("cert_gz_bytes") or 0))
                per[m]["t"].append(t)
                if ok:
                    per[m]["ok"] += 1
                    per[m]["gz"].append(int(s.get("cert_gz_bytes") or 0))
                    per[m]["bytes"].append(int(s.get("cert_bytes") or 0))
                    per[m]["tcheck"].append(float(s.get("t_check") or 0))
                else:
                    per[m]["fail"][s.get("status")] += 1
            rows.append(row)
        print("  method                 certified  mean time   median gz   max gz     mean check   failures")
        for m in E.COMPARED:
            d = per[m]
            gz = sorted(d["gz"])
            print("  %-22s %4d/%-4d  %7.2f s  %8.0f KB  %8.0f KB  %7.2f s   %s"
                  % (m, d["ok"], len(M), sum(d["t"]) / max(1, len(d["t"])), (gz[len(gz) // 2] / 1e3) if gz else 0,
                     (gz[-1] / 1e3) if gz else 0, sum(d["tcheck"]) / max(1, len(d["tcheck"])), dict(d["fail"])))
        # orders: the first method in the order that certified, as in the pipeline (simulation)
        free = U.free_disk_gb(HERE)
        orders = {}
        for name, ms in E.ORDERS.items():
            T, G, G3, nk = [], [], [], 0
            for row in rows:
                t, g = 0.0, None
                for m in ms:
                    ok, tm, gz = row[m]
                    t += tm
                    if ok:
                        g = gz
                        break
                T.append(t)
                if g is not None:
                    nk += 1
                    G.append(g)
                    G3.append(g if g <= S3_THRESHOLD else 1500)
                else:
                    G.append(0); G3.append(0)
            lo, hi = U.boot_ci(G) if G else (0, 0)
            lo3, hi3 = U.boot_ci(G3) if G3 else (0, 0)
            o = {"kills_in_sample": nk, "qstage_cpu_s": sum(T) * scale, "qstage_wall_s": sum(T) * scale / W,
                 "S1_gb": sum(G) * scale / 1e9, "S1_hi_gb": hi * len(G) * scale / 1e9,
                 "S3_gb": sum(G3) * scale / 1e9, "S3_hi_gb": hi3 * len(G3) * scale / 1e9}
            o["fits_S1"] = free >= o["S1_hi_gb"] + S1_MARGIN_GB
            orders[name] = o
        print("\n  projected Q stage of the full run per order (pilot systems x %.1f; simulation with %.0f s per method):" % (scale, PM_CAP))
        print("  order        kills/sample  Q-stage wall   S1 storage (upper)   S3 storage (upper)   S1 fits the disk rule")
        for name, o in orders.items():
            print("  %-12s %5d/%-5d   %10s   %7.2f GB (%6.2f)   %7.2f GB (%6.2f)   %s"
                  % (name, o["kills_in_sample"], len(rows), U.fmt_h(o["qstage_wall_s"]), o["S1_gb"], o["S1_hi_gb"],
                     o["S3_gb"], o["S3_hi_gb"], "yes" if o["fits_S1"] else "no"))
        rank = sorted(orders, key=lambda k: (not orders[k]["fits_S1"], -orders[k]["kills_in_sample"],
                                             round(orders[k]["qstage_wall_s"] / 60.0), orders[k]["S1_gb"], k != DEFAULT_ORDER))
        rec = rank[0]
        if not rows:
            rec = DEFAULT_ORDER
            print("  -> no pilot system reached the Q stage (the triage never said kill), so pass M measured nothing:")
            print("     the full run keeps the default order %s" % rec)
        else:
            print("  -> recommended order for the full run: %s (rule: S1 must fit; then most kills within the caps; then the"
                  " shortest Q stage; then the least storage; ties: the default %s)" % (rec, DEFAULT_ORDER))
        # passes
        P1 = led.get("pass1", 0.0) * scale
        R2 = self.load_all_results("q")
        p2frac = len(R2) / max(1, n)
        B2 = json.load(open(self.path("pass2_list.json")))["budget"]
        P2 = (led.get("pass2", 0.0) + led.get("pass2m", 0.0)) * scale
        P2w = N * p2frac * (B2 + 15.0) / W * 1.5
        kills = [fin[p] for p in self.universe if fin[p].status == "kill"]
        chk_all = sum(r.t_check for r in kills)
        P3 = max(chk_all * scale * 1.25 / W, led.get("pass3", 0.0) * scale)     # checker CPU of all kills, or the measured pass 3
        ckA, ckB = self.open_ck("pass4a.jsonl"), self.open_ck("pass4b.jsonl")
        P4 = (sum(task_time(r) for r in ckA.values()) + sum(min(P4_E1_CAP, task_time(r)) for r in ckB.values())) * scale / W
        o = orders[rec]
        tot = P1 + P2 + P3 + P4
        totw = P1 + P2w + P3 + P4
        pol, free, s1, s3 = self.choose_policy(s1=o["S1_hi_gb"], s3=o["S3_hi_gb"])
        mem = max(getattr(self, "mem_max", 0.0), led.get("mem_max_mb", 0.0))
        print("\n  PROJECTED FULL RUN on this PC (%d workers), order %s, storage policy %s:" % (W, rec, pol))
        print("    pass 1 %s | pass 2 %s (worst case %s) | pass 3 %s | pass 4 %s" % (U.fmt_h(P1), U.fmt_h(P2), U.fmt_h(P2w), U.fmt_h(P3), U.fmt_h(P4)))
        print("    (pass 1 and pass 2 are measured with the pilot's order %s)" % self.cfg["order"])
        verdict = "within the rule" if totw <= TOTAL_MAX_H * 3600 else ("within the rule (pass-2 budget lowered if needed)"
                                                                         if tot <= TOTAL_MAX_H * 3600 else "ABOVE the rule")
        print("    TOTAL about %s (with the pass-2 worst case: %s)   rule: <= %.0f h -> %s" % (U.fmt_h(tot), U.fmt_h(totw), TOTAL_MAX_H, verdict))
        print("    memory: largest worker %.0f MB (per-worker limit %.0f MB with %.1f GB and %d workers)"
              % (mem, self.ram_gb * 1024 / W, self.ram_gb, W))
        rec_w = W
        if mem > 0.8 * self.ram_gb * 1024 / W:
            rec_w = max(1, int(self.ram_gb * 1024 / max(1.0, 1.5 * mem)))
            print("    -> the largest worker came close to its limit: recommended for the full run: --workers %d (%.1f GB each)"
                  % (rec_w, self.ram_gb / rec_w))
        else:
            print("    -> memory is fine with %d workers" % W)
        print("    cost rule: a run over 2 h needs the orchestrator's explicit approval -> %s"
              % ("ABOVE 2 h: ask first" if totw > 2 * 3600 else "below 2 h"))
        proj = {"recommended_order": rec, "orders": orders, "pilot_order": self.cfg["order"], "methods": {m: {
                    "certified": per[m]["ok"], "systems": len(M), "mean_t_s": sum(per[m]["t"]) / max(1, len(per[m]["t"])),
                    "gz_bytes_sum": sum(per[m]["gz"]), "gz_max": max(per[m]["gz"] or [0]), "text_bytes_max": max(per[m]["bytes"] or [0]),
                    "failures": dict(per[m]["fail"])} for m in E.COMPARED},
                "pass_s": {"pass1": P1, "pass2": P2, "pass2_worst": P2w, "pass3": P3, "pass4": P4}, "total_s": tot, "total_worst_s": totw,
                "storage": {"S1_gb": o["S1_gb"], "S1_hi_gb": o["S1_hi_gb"], "S3_gb": o["S3_gb"], "S3_hi_gb": o["S3_hi_gb"]},
                "policy": pol, "free_disk_gb": free, "workers": W, "mem_max_mb": mem, "n_pilot": n, "n_C": N, "level": self.n,
                "recommended_workers": rec_w, "above_2h": totw > 2 * 3600,
                "verdict_40h": verdict, "disk_rule": ("S1 fits (free >= S1 upper + 30 GB)" if pol == "S1" else
                                                      ("only S3 fits" if pol == "S3" else "NOTHING fits")), "time": time.time()}
        U.atomic_write_json(self.path(self.f["proj"]), proj)
        print("  %s written" % self.f["proj"])
        return proj

    def run(self):
        import p06_engine as E
        self.E = E
        self.chk = U.Checks()
        self.load_inputs()
        print("\n" + "=" * 72)
        print("SETUP")
        print("=" * 72)
        self.cfg = self.load_config()
        print("  run folder: %s" % self.rundir)
        print("  workers %d, RAM budget %.1f GB in total (per worker: hard limit %.0f MB, a task stops if it grows by %.0f MB)"
              % (self.W, self.ram_gb, self.mem["per_worker_mb"], self.mem["task_growth_cap_mb"]))
        print("  Q-stage methods, in this order: %s (each its own task; method 1 may use half of the remaining budget, ...)"
              % " -> ".join(self.cfg["methods"]))
        print("  storage policy: %s (S3 threshold %d bytes gzip); free disk %.1f GB" % (self.cfg["policy"], S3_THRESHOLD, self.disk_check()))
        self.pass0()
        self.pass1()
        self.pass2()
        fin = self.write_lists()
        ver = self.pass3()
        A, B, scope, sample = self.pass4()
        lab = self.labels_and_outputs(fin, A, B)
        summary, ck = self.final_report(fin, lab, ver, scope, sample)
        if ck:
            raise Fatal("positive controls killed: %s" % ck[:3])
        if self.pilot:
            M = self.passM(fin)
            self.pilot_projection(fin, ver, M)
        if self.chk.fails:
            raise Fatal("; ".join(self.chk.fails[:3]))
        return summary


def run_folder(n, pilot):
    return os.path.join(HERE, ("pilot%d" if pilot else "rank%d") % n)


def status_report(args):
    n = int(args.level)
    rundir = os.path.abspath(args.rundir) if args.rundir else run_folder(n, args.pilot)
    P = lambda *a: os.path.join(rundir, *a)
    print("p06b_rankn.py --level %d --status   (%s)   %s" % (n, rundir, time.strftime("%Y-%m-%d %H:%M:%S")))
    if not os.path.exists(P("run_config.json")):
        print("  no run has been started in this folder yet")
        print("RESULT: PASS (status report only; nothing was changed)")
        return 0
    cfg = json.load(open(P("run_config.json")))
    print("  mode %s, started %s, policy %s, order %s" % (cfg["mode"], cfg["started_text"], cfg["policy"], cfg["order"]))
    passes = [("pass 0", "pass0_done.json"), ("pass 1", "pass1_done.json"), ("pass 2", "pass2_done.json"),
              ("pass 3", "verify%d_summary.json" % n), ("pass 4", "pass4_done.json"), ("final report", "summary%d.json" % n)]
    print("  finished: %s" % (", ".join(n for n, f in passes if os.path.exists(P(f))) or "nothing yet"))
    rd = P("res%d" % n)
    nres = len([f for f in os.listdir(rd)]) if os.path.isdir(rd) else 0
    jd = P("journal")
    inflight = 0
    if os.path.isdir(jd):
        for fn in os.listdir(jd):
            if fn.endswith(".res.jsonl"):
                with open(os.path.join(jd, fn), "rb") as f:
                    inflight += f.read().count(b"\n")
    print("  finished chunk files: %d; systems in unfinished chunks: %d" % (nres, inflight))
    if os.path.exists(P("progress.json")):
        pr = json.load(open(P("progress.json")))
        age = time.time() - pr.get("heartbeat", 0)
        try:
            import psutil
            alive = psutil.pid_exists(int(pr.get("pid", -1)))
        except Exception:
            alive = None
        running = age < 600 and alive is not False and os.path.exists(P("run.lock"))
        print("  last progress update %s (%.0f s ago) -> the job is %s" % (pr.get("heartbeat_text"), age,
              "RUNNING" if running else "NOT running (finished, interrupted or stopped)"))
        if pr.get("rate_per_s"):
            print("  at that time: %s, %s / %s, rate %.2f systems/s, ETA this pass %s" % (pr.get("pass"), pr.get("done"), pr.get("total"),
                                                                                       pr["rate_per_s"], U.fmt_h(pr.get("eta_pass_s"))))
    if os.path.exists(P("summary%d.json" % n)):
        s = json.load(open(P("summary%d.json" % n)))
        print("  FINAL: labels %s, kept %d" % (s["labels"], s["kept"]))
    print("RESULT: PASS (status report only; nothing was changed)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="P06b certified rank stage for level n")
    ap.add_argument("--level", type=int, required=True, help="the level n (7 only as a regression test)")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="pilot only: delete pilot<n>\\ first")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--order", default=None, choices=("RAB-first", "RABQ-first", "P04-first"))
    ap.add_argument("--cands", default=None, help=argparse.SUPPRESS)       # test: another C_n file (its header must still name L_{n-1})
    ap.add_argument("--rundir", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--allow-code-change", action="store_true")
    ap.add_argument("--debug-limit", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--debug-policy", default=None, choices=("S1", "S3"), help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.level < 7 or args.level > 14:
        print("RESULT: FAIL --level must be between 7 and 14")
        return 2
    if args.status:
        return status_report(args)
    if not args.pilot and not args.go:
        print(__doc__)
        print("Nothing was started. Use --pilot, --status, or --go (full run, only after the orchestrator says GO).")
        print("RESULT: FAIL nothing done (no mode chosen)")
        return 2
    if args.pilot and args.go:
        print("RESULT: FAIL choose either --pilot or --go")
        return 2
    R = Runner(args)
    if args.fresh:
        if not args.pilot:
            print("RESULT: FAIL --fresh is only allowed with --pilot")
            return 2
        if os.path.isdir(R.rundir):
            shutil.rmtree(R.rundir)
    os.makedirs(R.rundir, exist_ok=True)
    logp = os.path.join(R.rundir, ("p06b_rank%d_pilot.log" if args.pilot else "p06b_rank%d.log") % args.level)
    U.start_log(logp)
    U.env_record("p06b_rankn.py --level %d  (Erdos #132, worker prompt P06b, task T1)  mode: %s" % (args.level, "PILOT" if args.pilot else "FULL RUN"))
    U.set_low_priority()
    code = 1
    try:
        bad = U.check_copies()
        if bad:
            raise Fatal("not the unchanged copies: %s" % bad)
        import p03_core as C
        R.mem = C.set_memory_budget(args.ram_gb * 1024, R.W)
        print("  log file: %s (appended on every start)" % logp)
        R.acquire_lock()
        with U.KeepAwake():
            R.run()
        if R.redflags:
            print("\nRed flags: %d" % len(R.redflags))
            for f in R.redflags[:10]:
                print("  - " + f)
            print("RESULT: FAIL red flags (see above; the outputs are complete and safe, but must be looked at)")
        else:
            if args.pilot:
                print("\nPILOT FINISHED. Do NOT start the full run (--go) until the orchestrator says GO (or the README allows it).")
            print("RESULT: PASS")
            code = 0
    except KeyboardInterrupt:
        print("\nInterrupted (Ctrl+C). Finished work is saved; only the systems that were running are lost.")
        print("Run the same command again to continue.")
        print("RESULT: FAIL interrupted - run the same command again to resume")
        code = 130
    except Fatal as e:
        print("\nFATAL: %s" % e)
        print("RESULT: FAIL %s" % e)
        code = 3
    finally:
        R.release_lock()
    return code


if __name__ == "__main__":
    sys.exit(main())
