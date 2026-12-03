# -*- coding: utf-8 -*-
"""
p04_rank6.py   (Erdos #132, worker prompt P04, task T1)  --  level-6 certified rank stage

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
Input: C6.txt.gz from P03 (537,230 six-point colour patterns; its CONTENT hash
must be 8f8e8379...0aba).  For every pattern it asks: "can these distance
equalities happen in the plane, even with complex numbers?"  A pattern is
thrown away ("killed") only with an algebraic proof (a certificate) that a
separate, tiny checker program accepts.  Everything else is kept.

The run has passes; ONE command runs them in order, and the SAME command
continues after any interruption (crash, Ctrl+C, power cut, reboot):

  pass 0  the 341 exact planar control patterns (they must never be killed;
          a killed control stops everything at once).
  pass 1  all 537,230 patterns with the P03 pipeline E2, 10 s budget each.
  pass 2  the patterns pass 1 could not decide (no kill and no complete
          basis mod p, or a time/memory cap), with a 120 s budget each.
          If that would push the whole run over 40 hours, the budget is lowered
          automatically and the log says so.
  pass 3  the independent re-check: p04_verify6.py (it uses only the
          checker p03_cert_check.py) re-checks every stored certificate,
          regenerates recipe-only certificates, and recomputes the kill list
          and L6.  Its content hashes must equal this script's.
  pass 4  survivor audit: Groebner bases modulo two more primes for every kept
          pattern, and python-flint's Buchberger over Q (30 s cap) on a fixed
          random sample of 1,000 kept patterns (on all of them if that is
          projected to take at most 8 h).
Final outputs (in this folder): L6.txt, kills6.txt.gz, status6.tsv,
L6_labels.tsv, certs6\\, recipes6.jsonl, summary6.json, and a final report in
the log comparing the counts with Szollosi-Ostergard Table 9 (537,230 -> 20,229).

Commands (Anaconda Prompt, env c7, in the P04 folder):
    python p04_rank6.py --pilot           pilot: 2 chunks (1,000 patterns), all passes,
                                          in the sub-folder pilot\\, about 10-15 minutes
    python p04_rank6.py --status          progress and ETA (read-only; safe while a job runs)
    python p04_rank6.py --pilot --status  the same for the pilot
    python p04_rank6.py --go              the FULL run (1-2 days) -- ONLY after the
                                          orchestrator says GO.  Same command to resume.
Options: --workers N (default 7), --ram-gb G (default 7, total for all workers),
         --fresh (pilot only: delete pilot\\ and start again).
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, argparse, random, collections, subprocess, shutil, gzip, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p04_engine as E
C = E.C

# ---------------------------------------------------------------------------
# parameters (decisions of the orchestrator, P04)
# ---------------------------------------------------------------------------
P1_BUDGET, P1_HARD = 10.0, 60.0          # pass 1: total budget per system; hard kill of the worker
P2_BUDGET, P2_HARD_EXTRA = 120.0, 180.0  # pass 2: budget; hard kill at budget + 180 s
CAP_SMALL = 2.0                          # each mod-p test of the factor search (as in P03)
P4_MODP_CAP, P4_MODP_HARD = 15.0, 60.0   # pass 4a: per prime
P4_E1_CAP, P4_E1_SAMPLE, P4_E1_SEED = 30.0, 1000, 20261129
P4_E1_ALL_MAX_H = 8.0
TOTAL_MAX_H = 40.0                       # hard rule: all passes together <= 40 h
S3_THRESHOLD = 300000                    # bytes (gzip size) above which S3 stores a recipe
S1_MARGIN_GB, S3_MARGIN_GB, DISK_STOP_GB = 30.0, 20.0, 10.0
# storage projections from p03_bench6 on Bakeas's PC (1,164 kills, gzip -6), upper 95% bounds
P03_S1_GB, P03_S1_HI_GB = 47.2, 54.8
P03_S3_GB, P03_S3_HI_GB = 12.9, 14.5
PASS2_MEAN_MODEL_S = 60.0                # P03 bench on Bakeas's PC: mean time of the systems that need pass 2
PASS2_CHUNK = 50
PROGRESS_EVERY = 120.0
GOOD_P1 = ("kill", "kept_gb_complete")   # pass-1 outcomes that are final

LABELS = ("KILL_CERT", "SURV_PROVED_Q", "SURV_3PRIMES", "UNDECIDED")


class Fatal(Exception):
    pass


def fmt_h(sec):
    if sec != sec or sec is None:
        return "?"
    if sec < 3600:
        return "%.0f min" % (sec / 60.0)
    return "%.1f h" % (sec / 3600.0)


def boot_ci(xs, B=2000, seed=1):
    """Bootstrap 95% interval of the mean (statistics only, never a decision about a pattern)."""
    if not xs:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(xs)
    vals = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
    return vals[int(0.025 * B)], vals[int(0.975 * B)]


def slim(res):
    """The fields of a pipeline result that are kept on disk."""
    keep = ("status", "t", "wall", "t_modp", "t_small", "t_q", "t_cert", "t_check", "modp_status", "modp_steps",
            "q_status", "q_steps", "factors", "small_tests", "cert_steps", "cert_terms", "cert_bits", "cert_bytes",
            "cert_gz_bytes", "cert_sha256", "cert_ok", "check_msg", "task_mem_mb", "peak_mb", "error")
    return {k: res[k] for k in keep if k in res}


def task_time(r):
    """Seconds one system occupied a worker (for projections only)."""
    return max(float(r.get("t", 0.0) or 0.0), float(r.get("wall", 0.0) or 0.0))


# ---------------------------------------------------------------------------
# per-chunk journal: crash-safe record of finished systems
# ---------------------------------------------------------------------------

class ChunkJournal:
    """journal/<name>.res.jsonl : one JSON line per finished system (flushed at once);
    journal/<name>.certs.gzs  : the certificates (one gzip member each), written
                                BEFORE the line that refers to them.
    A crash can leave a half-written last line or member; both are cut off when
    the journal is opened again, so at most the systems in flight are lost.
    finalize(): certs6/<name>.jsonl.gz and res6/<name>.jsonl.gz are put in place
    atomically (the results file last: it marks the chunk as finished)."""

    def __init__(self, rundir, name, members):
        self.name = name
        self.members = set(members)
        jd = os.path.join(rundir, "journal")
        os.makedirs(jd, exist_ok=True)
        self.res_path = os.path.join(jd, name + ".res.jsonl")
        self.gz_path = os.path.join(jd, name + ".certs.gzs")
        self.final_res = os.path.join(rundir, "res6", name + ".jsonl.gz")
        self.final_certs = os.path.join(rundir, "certs6", name + ".jsonl.gz")
        if not os.path.exists(self.gz_path) and os.path.exists(self.final_certs) and not os.path.exists(self.final_res):
            E.replace_retry(self.final_certs, self.gz_path)      # crash between the two renames of finalize()
        self.done = {}
        self.dropped = 0
        gz_size = os.path.getsize(self.gz_path) if os.path.exists(self.gz_path) else 0
        end_ok = 0
        if os.path.exists(self.res_path):
            with open(self.res_path, "rb") as f:
                data = f.read()
            cut = data.rfind(b"\n") + 1
            if cut < len(data):                          # half-written last line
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
                        continue                         # e.g. garbage left by a power cut
                    p, rec = obj.get("p"), obj.get("r")
                    if p not in self.members or not isinstance(rec, dict):
                        continue
                    if "gz_off" in rec:
                        if rec["gz_off"] + rec["gz_len"] > gz_size:
                            self.dropped += 1
                            continue                     # its certificate did not reach the disk: redo it
                        # The certificate must decompress to exactly the text whose SHA-256 was recorded
                        # (after a power cut a file can contain zeros or garbage).  Otherwise: redo it.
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
        if gz_size > end_ok:                             # bytes of a certificate whose line was never written
            with open(self.gz_path, "ab") as f:
                pass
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
        # the certificate members must tile the journal file exactly; otherwise copy them
        spans = sorted((r["gz_off"], r["gz_len"]) for r in self.done.values() if "gz_off" in r)
        pos, tiled = 0, True
        for off, ln in spans:
            if off != pos:
                tiled = False
                break
            pos += ln
        if tiled and pos == os.path.getsize(self.gz_path):
            E.replace_retry(self.gz_path, self.final_certs)
        else:
            with open(self.gz_path, "rb") as f:
                buf = b"".join((f.seek(off), f.read(ln))[1] for off, ln in spans)
            E.atomic_write_bytes(self.final_certs, buf)
            os.remove(self.gz_path)
        lines = []
        for p in sorted(self.done):
            rec = dict(self.done[p])
            rec.pop("gz_off", None)
            rec.pop("gz_len", None)
            lines.append(json.dumps({"p": p, "r": rec}, separators=(",", ":"), sort_keys=True))
        E.atomic_write_bytes(self.final_res, E.gz_bytes(E.list_text(lines).encode("ascii")))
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


# compact per-pattern record kept in memory (537,230 full records would need about 1 GB)
Rec = collections.namedtuple("Rec", "status modp ttime t_check t_modp t_qc gz steps nfac stored")


def compact(r):
    I = sys.intern
    st = r.get("status")
    return Rec(I(st) if st else None, I(r["modp_status"]) if r.get("modp_status") else None, task_time(r),
               float(r.get("t_check", 0.0) or 0.0), float(r.get("t_modp", 0.0) or 0.0),
               float(r.get("t_q", 0.0) or 0.0) + float(r.get("t_cert", 0.0) or 0.0),
               int(r.get("cert_gz_bytes", 0) or 0) if st == "kill" else 0,
               int(r.get("cert_steps", 0) or 0) if st == "kill" else 0,
               len(r["factors"]) if st == "kill" and r.get("factors") is not None else -1,
               I(r["stored"]) if r.get("stored") else None)


def read_results(path, full=False):
    """{pattern: Rec} (or the full records) of a finished res6 chunk file."""
    out = {}
    for line in E.content_bytes(path).decode("ascii").split("\n"):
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
        self.pilot = bool(args.pilot)
        self.rundir = os.path.join(HERE, "pilot") if self.pilot else HERE
        self.W = max(1, args.workers)
        self.ram_gb = args.ram_gb
        self.redflags = []
        self.p03dir = os.path.abspath(args.p03dir)
        self.c6path = os.path.join(self.p03dir, "C6.txt.gz")
        self.ctrlpath = os.path.join(self.p03dir, "controls6.txt")
        self.path = lambda *a: os.path.join(self.rundir, *a)

    # ----- small helpers -----
    def ledger_add(self, label, sec):
        p = self.path("times.json")
        d = json.load(open(p)) if os.path.exists(p) else {}
        d[label] = d.get(label, 0.0) + sec
        E.atomic_write_json(p, d)

    def ledger(self):
        p = self.path("times.json")
        return json.load(open(p)) if os.path.exists(p) else {}

    def heartbeat(self, info):
        info = dict(info, pid=os.getpid(), heartbeat=time.time(), heartbeat_text=time.strftime("%Y-%m-%d %H:%M:%S"))
        E.atomic_write_json(self.path("progress.json"), info)

    def disk_check(self):
        free = E.free_disk_gb(self.rundir)
        if 0 <= free < DISK_STOP_GB:
            raise Fatal("free disk space is %.1f GB (< %.0f GB): stopping cleanly; free some space and run the same command again"
                        % (free, DISK_STOP_GB))
        return free

    # ----- setup -----
    def acquire_lock(self):
        lock = self.path("run.lock")
        if os.path.exists(lock):
            try:
                info = json.load(open(lock))
                hb = json.load(open(self.path("progress.json"))).get("heartbeat", 0) if os.path.exists(self.path("progress.json")) else 0
                alive = False
                try:
                    import psutil
                    alive = psutil.pid_exists(int(info.get("pid", -1)))
                except Exception:
                    alive = True
                if alive and time.time() - max(hb, info.get("time", 0)) < 300:
                    raise Fatal("another p04_rank6.py seems to be running in %s (pid %s). If not, delete %s"
                                % (self.rundir, info.get("pid"), lock))
            except Fatal:
                raise
            except Exception:
                pass
            print("  (an old lock file was found; the previous run is not active any more -- taking over)")
        E.atomic_write_json(lock, {"pid": os.getpid(), "time": time.time()})

    def release_lock(self):
        try:
            os.remove(self.path("run.lock"))
        except Exception:
            pass

    def load_inputs(self):
        print("\n" + "=" * 72)
        print("INPUT")
        print("=" * 72)
        if not os.path.exists(self.c6path):
            raise Fatal("C6.txt.gz not found at %s (use --p03dir)" % self.c6path)
        print("  C6.txt.gz: %s" % E.hash_line(self.c6path))
        ch = E.content_hash(self.c6path)
        if ch != E.C6_CONTENT_SHA256:
            raise Fatal("C6 content hash %s differs from the expected %s" % (ch, E.C6_CONTENT_SHA256))
        print("  [OK]   C6 content hash = %s (the orchestrator's value)" % E.C6_CONTENT_SHA256)
        C6 = E.read_list(self.c6path)
        if len(C6) != E.N_C6 or C6 != sorted(C6) or len(set(C6)) != len(C6):
            raise Fatal("C6 must have 537,230 distinct sorted patterns (found %d)" % len(C6))
        print("  [OK]   |C6| = 537,230, sorted, no duplicates")
        for extra in ("L5.txt", "certs_n5.jsonl.gz"):
            pth = os.path.join(self.p03dir, extra)
            if os.path.exists(pth):
                print("  %s: %s" % (extra, E.hash_line(pth)))
        if not os.path.exists(self.ctrlpath):
            raise Fatal("controls6.txt not found at %s" % self.ctrlpath)
        controls = [l.split()[0] for l in open(self.ctrlpath, encoding="ascii") if l.strip()]
        print("  controls6.txt: %s ; %d control patterns" % (E.hash_line(self.ctrlpath), len(controls)))
        s6 = set(C6)
        if len(controls) != 341 or not all(c in s6 for c in controls):
            raise Fatal("expected 341 control patterns, all in C6")
        print("  [OK]   341 positive-control patterns, all in C6")
        for nm in ("p03_core.py", "p03_cert_check.py"):
            a, b = os.path.join(HERE, nm), os.path.join(self.p03dir, nm)
            if os.path.exists(b):
                same = E.content_hash(a) == E.content_hash(b)
                print("  %s in P04 is %s the P03 copy" % (nm, "identical to" if same else "DIFFERENT from"))
                if not same:
                    self.redflags.append("%s differs from the P03 copy" % nm)
        self.C6 = C6
        self.controls = controls
        self.ctrlset = set(controls)
        self.chunks = [("c%04d" % j, C6[j::E.NCHUNK]) for j in range(E.NCHUNK)]
        if self.pilot:
            self.chunks = [self.chunks[j] for j in E.PILOT_CHUNKS]
        if self.args.debug_limit:
            self.chunks = [(n, m[:self.args.debug_limit]) for n, m in self.chunks]
            print("  DEBUG: each chunk limited to its first %d patterns (sandbox testing only)" % self.args.debug_limit)
        self.universe = sorted(p for _, m in self.chunks for p in m)
        print("  chunks: %d fixed chunks of C6 (chunk j = every 1075th pattern of the sorted list, starting at j)"
              % E.NCHUNK)
        if self.pilot:
            print("  PILOT: chunks %s -> %d patterns (%d of them positive controls)"
                  % (", ".join(n for n, _ in self.chunks), len(self.universe), sum(1 for p in self.universe if p in self.ctrlset)))

    def storage_need(self):
        """Projected storage (GB, upper bounds) for S1 and S3: P03 bench values,
        or the pilot's projection if it is larger."""
        s1, s3 = P03_S1_HI_GB, P03_S3_HI_GB
        src = "P03 bench on this PC (upper 95% bounds)"
        pj = os.path.join(HERE, "pilot", "pilot_projection.json")
        if os.path.exists(pj):
            try:
                d = json.load(open(pj))
                s1 = max(s1, d["storage"]["S1_hi_gb"])
                s3 = max(s3, d["storage"]["S3_hi_gb"])
                src = "max of the P03 bench and the pilot (upper 95% bounds)"
            except Exception:
                pass
        return s1, s3, src

    def choose_policy(self, verbose=True):
        free = E.free_disk_gb(HERE)
        s1, s3, src = self.storage_need()
        if free >= s1 + S1_MARGIN_GB:
            pol = "S1"
        elif free >= s3 + S3_MARGIN_GB:
            pol = "S3"
        else:
            pol = None
        if verbose:
            print("  storage need, %s: S1 (keep all certificates) %.1f GB, S3 (recipes above 300 KB) %.1f GB" % (src, s1, s3))
            print("  free disk space on this drive: %.1f GB  -> rule: S1 if free >= S1 + %.0f GB; S3 if free >= S3 + %.0f GB"
                  % (free, S1_MARGIN_GB, S3_MARGIN_GB))
            print("  -> storage policy for the FULL run: %s" % (pol or "NONE (not enough disk space: the full run would refuse to start)"))
        return pol, free, s1, s3

    def load_config(self):
        cfgp = self.path("run_config.json")
        hashes = E.code_hashes()
        if os.path.exists(cfgp):
            cfg = json.load(open(cfgp))
            changed = [k for k in E.RECIPE_CODE_FILES + ("p04_rank6.py", "p03_cert_check.py")
                       if cfg["code_sha256"].get(k) != hashes.get(k)]
            if changed and not self.args.allow_code_change:
                raise Fatal("code files changed since this run started (%s). Results of different code versions must "
                            "not be mixed. Use --allow-code-change only if the orchestrator says so." % ", ".join(changed))
            if changed:
                print("  WARNING: code changed since the run started (%s); continuing because of --allow-code-change" % changed)
                cfg.setdefault("code_changes", []).append({"time": time.time(), "files": changed, "new": hashes})
                E.atomic_write_json(cfgp, cfg)
            print("  resuming: run_config.json found (started %s, storage policy %s)" % (cfg["started_text"], cfg["policy"]))
            return cfg
        if self.pilot:
            pol = "S3"
            print("  PILOT stores certificates with policy S3 (recipes above 300 KB), so that the recipe path is")
            print("  tested on this PC too.  The policy the FULL run would choose on this disk:")
            self.choose_policy()
        else:
            if not os.path.exists(os.path.join(HERE, "pilot", "summary6.json")):
                print("  WARNING: no finished pilot found in pilot\\ (the orchestrator asked for the pilot first)")
            pol, free, s1, s3 = self.choose_policy()
            if self.args.debug_policy:
                pol = self.args.debug_policy
                print("  DEBUG: storage policy forced to %s (sandbox testing only)" % pol)
            if pol is None:
                raise Fatal("not enough free disk space even for S3 (%.1f GB free, need %.1f + %.0f GB)" % (free, s3, S3_MARGIN_GB))
        import flint
        cfg = {"mode": "pilot" if self.pilot else "full", "nchunk": E.NCHUNK,
               "pilot_chunks": list(E.PILOT_CHUNKS) if self.pilot else None,
               "debug_limit": self.args.debug_limit,
               "policy": pol, "s3_threshold_bytes": S3_THRESHOLD,
               "c6_path": self.c6path, "c6_content_sha256": E.C6_CONTENT_SHA256,
               "controls_path": self.ctrlpath, "code_sha256": hashes, "python_flint": flint.__version__,
               "params": {"P1_BUDGET": P1_BUDGET, "P1_HARD": P1_HARD, "P2_BUDGET": P2_BUDGET, "CAP_SMALL": CAP_SMALL,
                          "AUDIT_PRIMES": list(E.AUDIT_PRIMES), "TRIAGE_PRIME": E.TRIAGE_PRIME},
               "started": time.time(), "started_text": time.strftime("%Y-%m-%d %H:%M:%S"),
               "workers_at_start": self.W}
        E.atomic_write_json(cfgp, cfg)
        return cfg

    # ----- pipeline passes (0, 1, 2) -----
    def pipe_kw(self, budget):
        return {"budget": budget, "cap_modp": budget, "cap_small": CAP_SMALL, "cap_q": budget}

    def make_recipe(self, p, res, budget, passno):
        import flint
        return {"pattern": p, "factors": res.get("factors"), "cert_sha256": res["cert_sha256"],
                "cert_bytes": res.get("cert_bytes"), "cert_gz_bytes": res.get("cert_gz_bytes"),
                "cert_steps": res.get("cert_steps"), "engine": E.ENGINE_TAG,
                "q_stage": {"field": "Q", "strategy": "normal", "reduce_inputs": False,
                            "certificate": "p03_core.chain_certificate_json"},
                "triage_prime": E.TRIAGE_PRIME, "params": dict(self.pipe_kw(budget)), "pass": passno,
                "code_sha256": {k: self.cfg["code_sha256"].get(k) for k in E.RECIPE_CODE_FILES},
                "python_flint": flint.__version__}

    def pass0(self):
        print("\n" + "=" * 72)
        print("PASS 0  the 341 positive controls (exact planar sets: must NEVER be killed)")
        print("=" * 72)
        donep = self.path("pass0_done.json")
        if os.path.exists(donep):
            d = json.load(open(donep))
            print("  already done: %s" % d["outcomes"])
            if d.get("modp_kill"):
                self.redflags.append("mod-p triage said 'kill' for %d controls" % d["modp_kill"])
            return
        ckp = E.open_checkpoint(self.path("pass0_controls.jsonl"))
        todo = [p for p in self.controls if p not in ckp.done]
        self.heartbeat({"pass": "pass0", "done": len(self.controls) - len(todo), "total": len(self.controls)})
        t0 = time.time()
        if todo:
            kw = self.pipe_kw(P1_BUDGET)
            tasks = [(p, "p04_pipe", dict(kw, pstr=p), P1_HARD) for p in todo]
            pool = E.Pool4(min(self.W, len(todo)), HERE)
            def on_result(tid, res):
                res.pop("cert_gz", None)
                ckp.add(tid, slim(res))
                if res.get("status") == "kill":
                    raise Fatal("POSITIVE CONTROL %s WAS KILLED -- this must never happen; stop and report" % tid)
            try:
                pool.run(tasks, on_result, progress_every=PROGRESS_EVERY,
                         progress_fn=lambda: print("    pass 0: %d / %d controls" % (len(ckp.done), len(self.controls))))
            finally:
                pool.terminate_all()
        ckp.close()
        self.ledger_add("pass0", time.time() - t0)
        out = collections.Counter(r.get("status") for p, r in ckp.done.items() if p in self.ctrlset)
        print("  outcomes: %s" % dict(sorted(out.items())))
        nk = sum(1 for p in self.controls if ckp.done[p].get("status") == "kill")
        nmk = sum(1 for p in self.controls if ckp.done[p].get("modp_status") == "kill")
        if nk:
            raise Fatal("%d positive controls were killed" % nk)
        print("  [OK]   no positive control was killed")
        if nmk:
            self.redflags.append("mod-p triage said 'kill' for %d controls" % nmk)
            print("  [RED FLAG] mod-p triage said 'kill' for %d controls (not a kill, but it should not happen)" % nmk)
        else:
            print("  [OK]   the mod-p triage never said 'kill' for a control")
        E.atomic_write_json(donep, {"outcomes": dict(out), "modp_kill": nmk, "time": time.time() - t0})

    def pipeline_pass(self, label, passno, chunks, budget, hard, total_systems):
        """Run the pipeline on every system of the given chunks that is not done yet."""
        todo = [(n, m) for n, m in chunks if not os.path.exists(self.path("res6", n + ".jsonl.gz"))]
        done_chunks = len(chunks) - len(todo)
        # Journals are opened lazily (only the few chunks in flight are open at any time: Windows allows
        # only about 500 open files per process).  Chunks interrupted earlier have a journal file already.
        journals = {}
        jdir = self.path("journal")
        for n, m in todo:
            if os.path.exists(os.path.join(jdir, n + ".res.jsonl")) or os.path.exists(os.path.join(jdir, n + ".certs.gzs")):
                J = ChunkJournal(self.rundir, n, m)
                if J.complete():
                    J.finalize()
                    done_chunks += 1
                else:
                    journals[n] = J
        size_of = {n: len(m) for n, m in chunks}
        finished = lambda n: os.path.exists(self.path("res6", n + ".jsonl.gz"))
        done_count = lambda: (sum(size_of[n] for n, _ in chunks if finished(n))
                              + sum(len(J.done) for J in journals.values()))
        start_done = done_count()
        print("  %s: %d systems in %d chunks; already done: %d systems (%d chunks finished)"
              % (label, total_systems, len(chunks), start_done, done_chunks))
        order = [(n, m) for n, m in todo if not finished(n)]
        if not order:
            return
        policy = self.cfg["policy"]
        kw = self.pipe_kw(budget)
        def gen():
            for n, m in order:
                J = journals.get(n)
                if J is None:
                    if finished(n):
                        continue
                    J = ChunkJournal(self.rundir, n, m)
                    if J.complete():
                        J.finalize()
                        continue
                    journals[n] = J
                for p in m:
                    if p not in J.done:
                        yield n, p
        it = gen()
        retry = collections.deque()
        attempts = collections.Counter()
        st = collections.Counter()
        stats = {"n": 0, "tcheck": 0.0, "regen": 0.0, "p2": 0, "kept": 0, "recipes": 0, "gz_full": 0}
        t_sess = time.time()
        hist = collections.deque()
        last_tick = [time.time()]

        def next_task():
            if retry:
                return retry.popleft()
            try:
                n, p = next(it)
            except StopIteration:
                return None
            return (json.dumps([n, p]), "p04_pipe", dict(kw, pstr=p), hard)

        def on_result(tid, res):
            n, p = json.loads(tid)
            s = res.get("status")
            if s == "error" and attempts[p] < 2:
                attempts[p] += 1
                retry.append((tid, "p04_pipe", dict(kw, pstr=p), hard))
                return
            gz = res.pop("cert_gz", None)
            rec = slim(res)
            rec["pass"] = passno
            if s == "kill":
                if not res.get("cert_ok"):
                    raise Fatal("internal error: kill without an accepted certificate (%s)" % p)
                if p in self.ctrlset:
                    raise Fatal("POSITIVE CONTROL %s WAS KILLED -- this must never happen; stop and report" % p)
                if policy == "S3" and len(gz) > S3_THRESHOLD:
                    rec["stored"] = "recipe"
                    rec["recipe"] = self.make_recipe(p, res, budget, passno)
                    gz = None
                    stats["recipes"] += 1
                    stats["regen"] += float(res.get("t_q", 0)) + float(res.get("t_cert", 0)) + float(res.get("t_check", 0))
                else:
                    rec["stored"] = "full"
                    stats["gz_full"] += len(gz)
                stats["tcheck"] += float(res.get("t_check", 0.0))
            else:
                if s == "kept_cert_rejected" and gz is not None:
                    os.makedirs(self.path("rejected6"), exist_ok=True)
                    E.atomic_write_bytes(self.path("rejected6", p + ".jsonl.gz"), gz)
                    print("  [RED FLAG] the checker rejected the certificate of %s: %s (kept; saved in rejected6\\)"
                          % (p, res.get("check_msg")))
                gz = None
                if s == "kept_gb_complete":
                    stats["kept"] += 1
                else:
                    stats["p2"] += 1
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
            hist.append((now, d))
            while hist and now - hist[0][0] > 600:
                hist.popleft()
            self.ledger_add(label, now - last_tick[0])
            last_tick[0] = now
            r_sess = (d - start_done) / max(1e-9, now - t_sess)
            r_rec = (d - hist[0][1]) / (now - hist[0][0]) if len(hist) > 1 and now - hist[0][0] > 30 else r_sess
            rem = total_systems - d
            eta = rem / r_rec if r_rec > 0 else float("nan")
            rest = self.projected_rest(label, stats, d)
            free = self.disk_check()
            print("  [%s %s] %s: %d / %d (%.1f%%)  rate %.2f/s (last 10 min %.2f/s)  ETA this pass %s | all passes ~%s"
                  " | this session: %s | free disk %.0f GB"
                  % (time.strftime("%H:%M"), label, label, d, total_systems, 100.0 * d / max(1, total_systems), r_sess, r_rec,
                     fmt_h(eta), fmt_h(eta + rest), dict(sorted(st.items())), free))
            sys.stdout.flush()
            self.heartbeat({"pass": label, "done": d, "total": total_systems, "rate_per_s": r_rec,
                            "eta_pass_s": eta, "eta_total_s": eta + rest, "outcomes_this_session": dict(st),
                            "free_disk_gb": free})

        self.heartbeat({"pass": label, "done": start_done, "total": total_systems})
        pool = E.Pool4(max(1, min(self.W, total_systems - start_done)), HERE)
        try:
            pool.run_stream(next_task, on_result, PROGRESS_EVERY, progress)
        finally:
            pool.terminate_all()
            for J in journals.values():
                J.close()
            self.ledger_add(label, time.time() - last_tick[0])
        print("  %s: session finished in %s wall: %s (killed workers %d, recycled %d, largest worker memory %.0f MB)"
              % (label, fmt_h(time.time() - t_sess), dict(sorted(st.items())), pool.restarts, pool.recycled, pool.mem_max))

    def projected_rest(self, label, stats, done):
        """Rough time (s) still needed AFTER the current pass (for the ETA line only)."""
        if label == "pass2":
            # passes 3 and 4 were projected from the pass-1 data when pass 2 started
            pj = getattr(self, "p2proj", None) or {}
            return float(pj.get("pass3", 0.0)) + float(pj.get("pass4", 0.0))
        N = len(self.universe)
        n = max(1, stats["n"])
        rest = stats["p2"] / n * N * PASS2_MEAN_MODEL_S / self.W
        rest += (stats["tcheck"] / n * N * 1.25 + stats["regen"] / n * N) / self.W
        rest += (stats["kept"] / n * N * 0.5 + P4_E1_SAMPLE * 2.0) / self.W
        return rest

    def pass1(self):
        print("\n" + "=" * 72)
        print("PASS 1  E2 pipeline, budget %.0f s per system (hard limit %.0f s), %d workers" % (P1_BUDGET, P1_HARD, self.W))
        print("=" * 72)
        if os.path.exists(self.path("pass1_done.json")):
            print("  already done")
            return
        self.pipeline_pass("pass1", 1, self.chunks, P1_BUDGET, P1_HARD, len(self.universe))
        missing = [n for n, _ in self.chunks if not os.path.exists(self.path("res6", n + ".jsonl.gz"))]
        if missing:
            raise Fatal("pass 1 incomplete (%d chunks missing)" % len(missing))
        E.atomic_write_json(self.path("pass1_done.json"), {"time": time.time(), "wall_s": self.ledger().get("pass1", 0)})

    def load_all_results(self, prefix):
        """{pattern: Rec} for all finished chunk files c*/q* (cached)."""
        d = self.path("res6")
        files = sorted(fn for fn in os.listdir(d) if fn.startswith(prefix) and fn.endswith(".jsonl.gz")) if os.path.isdir(d) else []
        key = (prefix, len(files))
        cache = getattr(self, "_rcache", {})
        if key in cache:
            return cache[key]
        self.heartbeat({"pass": "reading results (%s)" % prefix})
        R = {}
        for fn in files:
            R.update(read_results(os.path.join(d, fn)))
        cache = {k: v for k, v in cache.items() if k[0] != prefix}
        cache[key] = R
        self._rcache = cache
        return R

    def load_recipes(self):
        """All recipe records, sorted by pattern (streamed: only recipes are kept)."""
        d = self.path("res6")
        out = []
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.endswith(".jsonl.gz"):
                for line in E.content_bytes(os.path.join(d, fn)).decode("ascii").split("\n"):
                    if line and '"recipe"' in line:
                        obj = json.loads(line)
                        if obj["r"].get("status") == "kill" and obj["r"].get("stored") == "recipe":
                            out.append(obj["r"]["recipe"])
        return sorted(out, key=lambda r: r["pattern"])

    def estimates_after_pass1(self, R1, todo2):
        """(pass 3 s, pass 4 s) projections from pass-1 data (for the 40 h rule).
        Pass 4a (two more primes) is estimated from each system's own pass-1 mod-p time:
        2 primes x that time, capped at the pass-4a cap; a system whose pass-1 mod-p
        stage was itself stopped by a cap counts with the full cap.  Pass 4b counts the
        E1 sample with every system using its full cap (E1 on ALL kept systems is
        decided later, with its own 8 h and 40 h checks)."""
        kills = [r for r in R1.values() if r.status == "kill"]
        t3 = (sum(r.t_check for r in kills) * 1.25
              + sum(r.t_qc + r.t_check for r in kills if r.stored == "recipe")) / self.W
        def t4a(r):
            if r.modp in ("kill", "gb_complete"):
                return 2 * min(P4_MODP_CAP, r.t_modp)
            return 2 * P4_MODP_CAP
        kept = [r for r in R1.values() if r.status == "kept_gb_complete"]
        t4 = (sum(t4a(r) for r in kept) + sum(t4a(R1[p]) for p in todo2) + P4_E1_SAMPLE * P4_E1_CAP) / self.W
        return t3, t4

    def pass2(self):
        print("\n" + "=" * 72)
        print("PASS 2  systems pass 1 could not decide, budget up to %.0f s" % P2_BUDGET)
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
            t3, t4 = self.estimates_after_pass1(R1, todo)
            B = P2_BUDGET
            worst2 = len(todo) * (B + 15.0) / self.W
            total = t1 + worst2 + t3 + t4
            print("  pass 1 took %s wall; %d systems go to pass 2: %s" % (fmt_h(t1), len(todo), dict(sorted(why.items()))))
            print("  projection: pass 2 at most %s (every system using its full %.0f s), pass 3 ~%s, pass 4 at most ~%s"
                  " -> total at most %s (rule: <= %.0f h)" % (fmt_h(worst2), B, fmt_h(t3), fmt_h(t4), fmt_h(total), TOTAL_MAX_H))
            if total > TOTAL_MAX_H * 3600 and todo:
                B = max(10.0, (TOTAL_MAX_H * 3600 - t1 - t3 - t4) * self.W / len(todo) - 15.0)
                B = min(B, P2_BUDGET)
                print("  [NOTE] the 40 h rule requires a smaller pass-2 budget: %.0f s per system (instead of %.0f s)" % (B, P2_BUDGET))
            E.atomic_write_json(lp, {"patterns": todo, "budget": B, "reasons": dict(why),
                                     "projection_s": {"pass1": t1, "pass2_worst": len(todo) * (B + 15.0) / self.W,
                                                      "pass3": t3, "pass4": t4}})
        L = json.load(open(lp))
        todo, B = L["patterns"], L["budget"]
        self.p2proj = L.get("projection_s")
        print("  %d systems, budget %.0f s each (hard limit %.0f s)" % (len(todo), B, B + P2_HARD_EXTRA))
        if todo:
            chunks = [("q%04d" % (i // PASS2_CHUNK), todo[i:i + PASS2_CHUNK]) for i in range(0, len(todo), PASS2_CHUNK)]
            self.pipeline_pass("pass2", 2, chunks, B, B + P2_HARD_EXTRA, len(todo))
            missing = [n for n, _ in chunks if not os.path.exists(self.path("res6", n + ".jsonl.gz"))]
            if missing:
                raise Fatal("pass 2 incomplete")
        E.atomic_write_json(self.path("pass2_done.json"), {"time": time.time(), "budget": B, "n": len(todo)})

    def final_pipeline_records(self):
        R = self.load_all_results("c")
        R2 = self.load_all_results("q")
        return R, R2

    def write_lists(self):
        print("\n" + "=" * 72)
        print("LISTS after passes 1-2 (this script's own result; pass 3 must reproduce them)")
        print("=" * 72)
        R1, R2 = self.final_pipeline_records()
        fin = dict(R1)
        fin.update(R2)
        if set(fin) != set(self.universe):
            raise Fatal("results do not cover the pattern list exactly")
        kills = sorted(p for p, r in fin.items() if r.status == "kill")
        kset = set(kills)
        L6 = [p for p in self.universe if p not in kset]
        recipes = self.load_recipes()
        if [r["pattern"] for r in recipes] != [p for p in kills if fin[p].stored == "recipe"]:
            raise Fatal("recipe records do not match the recipe-only kills")
        hk = E.write_list(self.path("kills6.txt.gz"), kills)
        hl = E.write_list(self.path("L6.txt"), L6)
        raw = "".join(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n" for r in recipes)
        E.atomic_write_bytes(self.path("recipes6.jsonl"), raw.encode("ascii"))
        print("  kills6.txt.gz : %d patterns   %s" % (len(kills), E.hash_line(self.path("kills6.txt.gz"))))
        print("  L6.txt        : %d patterns   %s" % (len(L6), E.hash_line(self.path("L6.txt"))))
        print("  recipes6.jsonl: %d recipes    %s" % (len(recipes), E.hash_line(self.path("recipes6.jsonl"))))
        nfull = sum(1 for p in kills if fin[p].stored == "full")
        gzb = sum(os.path.getsize(self.path("certs6", f)) for f in os.listdir(self.path("certs6"))) if os.path.isdir(self.path("certs6")) else 0
        print("  stored certificates: %d in certs6\\ (%.2f GB on disk); recipe-only: %d" % (nfull, gzb / 1e9, len(recipes)))
        bad = [p for p in kills if p in self.ctrlset]
        if bad:
            raise Fatal("controls in the kill list: %s" % bad[:3])
        E.atomic_write_json(self.path("lists_t1.json"), {"kills_content_sha256": hk, "L6_content_sha256": hl,
                                                          "n_kills": len(kills), "n_L6": len(L6), "n_recipes": len(recipes)})
        return fin

    def pass3(self):
        print("\n" + "=" * 72)
        print("PASS 3  independent re-check (p04_verify6.py, separate program; its own log: %s)"
              % os.path.join(os.path.basename(self.rundir) if self.pilot else ".", "p04_verify6.log"))
        print("=" * 72)
        t1 = json.load(open(self.path("lists_t1.json")))
        sp = self.path("verify6_summary.json")
        if not (os.path.exists(sp) and json.load(open(sp)).get("result") == "PASS"):
            cmd = [sys.executable, os.path.join(HERE, "p04_verify6.py"), "--dir", self.rundir,
                   "--workers", str(self.W), "--ram-gb", str(self.ram_gb)]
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
                raise Fatal("p04_verify6.py did not finish (exit code %s)" % proc.returncode)
        v = json.load(open(sp))
        print("  p04_verify6.py result: %s" % v.get("result"))
        print("  verified kills: %d (stored %d, from recipes %d); certificates failing: %d"
              % (v.get("n_kills", -1), v.get("n_stored_ok", -1), v.get("n_recipe_ok", -1), v.get("n_failed", -1)))
        ok_k = v.get("kills_content_sha256") == t1["kills_content_sha256"]
        ok_l = v.get("L6_content_sha256") == t1["L6_content_sha256"]
        print("  [%s]   kill list: pass 3 content hash %s %s this script's" % ("OK" if ok_k else "FAIL", v.get("kills_content_sha256"), "=" if ok_k else "!="))
        print("  [%s]   L6       : pass 3 content hash %s %s this script's" % ("OK" if ok_l else "FAIL", v.get("L6_content_sha256"), "=" if ok_l else "!="))
        if v.get("result") != "PASS" or not ok_k or not ok_l:
            raise Fatal("pass 3 (independent re-check) failed or disagrees -- stop and report")
        return v

    def pass4(self, fin):
        print("\n" + "=" * 72)
        print("PASS 4  survivor audit")
        print("=" * 72)
        L6 = E.read_list(self.path("L6.txt"))
        # (a) two more primes
        ck = E.open_checkpoint(self.path("pass4a.jsonl"))
        todo = [p for p in L6 if p not in ck.done]
        print("  (a) complete Groebner bases mod %d and mod %d (2^62-57, 2^63-25), cap %.0f s each, for all %d kept patterns;"
              " already done: %d" % (E.AUDIT_PRIMES[0], E.AUDIT_PRIMES[1], P4_MODP_CAP, len(L6), len(L6) - len(todo)))
        if todo:
            tasks = [(p, "p04_modp", {"pstr": p, "primes": list(E.AUDIT_PRIMES), "time_cap": P4_MODP_CAP}, P4_MODP_HARD)
                     for p in todo]
            pool = E.Pool4(min(self.W, len(todo)), HERE)
            tl = [time.time()]
            def prog():
                self.ledger_add("pass4", time.time() - tl[0]); tl[0] = time.time()
                print("  [%s pass4a] %d / %d" % (time.strftime("%H:%M"), len(ck.done), len(L6))); sys.stdout.flush()
                self.heartbeat({"pass": "pass4a", "done": len(ck.done), "total": len(L6)})
            try:
                pool.run(tasks, lambda tid, res: ck.add(tid, {k: res.get(k) for k in ("status", "modp", "t", "wall", "error")}),
                         progress_every=PROGRESS_EVERY, progress_fn=prog)
            finally:
                pool.terminate_all()
                self.ledger_add("pass4", time.time() - tl[0])
        ck.close()
        A = {p: ck.done[p] for p in L6}
        # (b) E1 over Q on a sample, then maybe on all
        ck2 = E.open_checkpoint(self.path("pass4b.jsonl"))
        sample = sorted(random.Random(P4_E1_SEED).sample(L6, min(P4_E1_SAMPLE, len(L6))))
        def run_e1(lst, what):
            todo = [p for p in lst if p not in ck2.done]
            print("  (b) E1 (python-flint Buchberger over Q, hard cap %.0f s) on %s: %d patterns, already done %d"
                  % (P4_E1_CAP, what, len(lst), len(lst) - len(todo)))
            if not todo:
                return
            tasks = [(p, "flint_naive", {"pstr": p}, P4_E1_CAP) for p in todo]
            pool = E.Pool4(min(self.W, len(todo)), HERE)
            tl = [time.time()]
            def prog():
                self.ledger_add("pass4", time.time() - tl[0]); tl[0] = time.time()
                print("  [%s pass4b] %d done" % (time.strftime("%H:%M"), len(ck2.done))); sys.stdout.flush()
                self.heartbeat({"pass": "pass4b", "done": len(ck2.done), "total": len(lst)})
            try:
                pool.run(tasks, lambda tid, res: ck2.add(tid, {k: res.get(k) for k in ("status", "t", "wall", "gb_len", "error", "task_mem_mb")}),
                         progress_every=PROGRESS_EVERY, progress_fn=prog)
            finally:
                pool.terminate_all()
                self.ledger_add("pass4", time.time() - tl[0])
        run_e1(sample, "the fixed random sample (seed %d)" % P4_E1_SEED)
        ts = [min(P4_E1_CAP, task_time(ck2.done[p])) if ck2.done[p].get("status") in ("kill", "gb_complete") else P4_E1_CAP
              for p in sample]
        mean = sum(ts) / max(1, len(ts))
        lo, hi = boot_ci(ts) if ts else (0, 0)
        proj_all = len(L6) * mean / self.W
        led = self.ledger()
        so_far = sum(led.get(k, 0.0) for k in ("pass0", "pass1", "pass2", "pass3", "pass4"))
        print("  E1 sample: %s ; mean %.2f s per pattern (95%% CI %.2f..%.2f) -> all %d kept patterns: %s wall"
              % (dict(collections.Counter(ck2.done[p].get("status") for p in sample)), mean, lo, hi, len(L6), fmt_h(proj_all)))
        dp = self.path("pass4_e1_decision.json")
        if os.path.exists(dp):                       # decided before an interruption: keep that decision
            all_ok = json.load(open(dp))["all"]
        else:
            all_ok = proj_all <= P4_E1_ALL_MAX_H * 3600 and so_far + proj_all <= TOTAL_MAX_H * 3600
            E.atomic_write_json(dp, {"all": all_ok, "proj_all_s": proj_all, "so_far_s": so_far})
        if len(sample) == len(L6):
            e1_scope = "all"
        elif all_ok:
            print("  -> within %.0f h (and the 40 h total): running E1 on ALL kept patterns" % P4_E1_ALL_MAX_H)
            run_e1(L6, "all kept patterns")
            e1_scope = "all"
        else:
            print("  -> above %.0f h (or the 40 h total): E1 is reported for the sample only" % P4_E1_ALL_MAX_H)
            e1_scope = "sample"
        ck2.close()
        B = dict(ck2.done)
        E.atomic_write_json(self.path("pass4_done.json"), {"time": time.time(), "e1_scope": e1_scope,
                                                          "e1_sample_mean_s": mean, "e1_proj_all_s": proj_all})
        return A, B, e1_scope, sample

    # ----- labels and outputs -----
    def labels_and_outputs(self, fin, R1c, R2, A, B):
        print("\n" + "=" * 72)
        print("LABELS AND OUTPUT FILES")
        print("=" * 72)
        self.heartbeat({"pass": "writing outputs"})
        P2s, P3s = str(E.AUDIT_PRIMES[0]), str(E.AUDIT_PRIMES[1])
        kset = set(E.read_list(self.path("kills6.txt.gz")))
        lab = {}
        flags = []
        e1_const = []
        hdr = ["pattern", "colours", "label", "decided_in_pass", "pass1_status", "pass1_time_s", "pass2_status", "pass2_time_s",
               "modp_2^61-1", "modp_2^62-57", "modp_2^63-25", "E1_over_Q", "E1_time_s", "cert_storage", "cert_gz_bytes",
               "cert_steps", "n_rab_factors", "control"]
        fmt = lambda x: "%.3f" % x
        tmp = self.path("status6.tsv.tmp")
        with open(tmp, "w", encoding="ascii", newline="\n") as fo:
            fo.write("\t".join(hdr) + "\n")
            for p in self.universe:
                r, r1, r2 = fin[p], R1c[p], R2.get(p)
                a = (A.get(p) or {}).get("modp") or {}
                b = B.get(p)
                m1 = r.modp
                m2 = a.get(P2s, [None])[0]
                m3 = a.get(P3s, [None])[0]
                bs = b.get("status") if b else None
                if p in kset:
                    L = "KILL_CERT"
                elif bs == "gb_complete":
                    L = "SURV_PROVED_Q"
                elif bs == "kill":
                    # flint says 1 is in the ideal over Q, but there is no checked certificate: never a kill
                    # (P04 rule), and certainly not a survivor either.
                    L = "UNDECIDED"
                    e1_const.append(p)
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
                for rr, wh in ((r1, "pass 1"), (r2, "pass 2")):
                    if rr is not None and rr.status == "kept_cert_rejected":
                        flags.append("the checker REJECTED the certificate made for %s in %s (pattern kept; see rejected6\\)" % (p, wh))
                lab[p] = L
                isk = r.status == "kill"
                fo.write("\t".join(str(x) for x in (
                    p, int(max(p)) + 1, L, 2 if r2 is not None else 1, r1.status, fmt(r1.ttime),
                    r2.status if r2 else "-", fmt(r2.ttime) if r2 else "-", m1 or "-", m2 or "-", m3 or "-",
                    bs or "-", fmt(task_time(b)) if b else "-", r.stored or "-", r.gz if isk else "-",
                    r.steps if isk else "-", r.nfac if isk and r.nfac >= 0 else "-", 1 if p in self.ctrlset else 0)) + "\n")
        E.replace_retry(tmp, self.path("status6.tsv"))
        L6 = E.read_list(self.path("L6.txt"))
        lt = "pattern\tcolours\tlabel\n" + "".join("%s\t%d\t%s\n" % (p, int(max(p)) + 1, lab[p]) for p in L6)
        E.atomic_write_bytes(self.path("L6_labels.tsv"), lt.encode("ascii"))
        print("  status6.tsv   : %d lines + header   %s" % (len(self.universe), E.hash_line(self.path("status6.tsv"))))
        print("  L6_labels.tsv : %d lines + header   %s" % (len(L6), E.hash_line(self.path("L6_labels.tsv"))))
        if flags:
            print("  %d red flags:" % len(flags))
        for f in flags[:20]:
            print("  [RED FLAG] " + f)
        if not flags:
            print("  [OK]   no contradictions between the certificates, the three primes and E1 over Q")
        self.redflags.extend(flags)
        self.e1_const = e1_const
        return lab

    def final_report(self, fin, lab, ver, e1_scope, sample):
        N = len(self.universe)
        cnt = collections.Counter(lab.values())
        bycol = collections.defaultdict(collections.Counter)
        for p in self.universe:
            bycol[int(max(p)) + 1][lab[p]] += 1
        kept = N - cnt["KILL_CERT"]
        print("\n" + "=" * 72)
        print("FINAL REPORT (level 6)%s" % ("  --  PILOT (2 chunks only; numbers are NOT the level-6 result)" if self.pilot else ""))
        print("=" * 72)
        print("  patterns tested: %d%s" % (N, "   (SzO Table 9, #CGM at n = 6: 537,230)" if not self.pilot else " (pilot)"))
        print("  KILL_CERT      : %7d   (certificate verified in pass 3)" % cnt["KILL_CERT"])
        print("  kept (|L6|)    : %7d   %s" % (kept, "(SzO Table 9, '#CGM up to (5)' at n = 6: 20,229; difference %+d)"
                                              % (kept - E.SZO_L6) if not self.pilot else ""))
        print("    SURV_PROVED_Q: %7d   (python-flint Buchberger over Q: complete basis, no constant)" % cnt["SURV_PROVED_Q"])
        print("    SURV_3PRIMES : %7d   (proper ideal mod 3 primes; heuristic, NOT a proof)" % cnt["SURV_3PRIMES"])
        print("    UNDECIDED    : %7d" % cnt["UNDECIDED"])
        print("  E1 over Q was run on: %s" % ("all kept patterns" if e1_scope == "all" else "the fixed sample of %d kept patterns" % len(sample)))
        print("\n  by number of colours:")
        print("    colours |  patterns |  KILL_CERT |   kept | PROVED_Q | 3PRIMES | UNDECIDED")
        for kk in sorted(bycol):
            c = bycol[kk]
            tot = sum(c.values())
            print("    %7d | %9d | %10d | %6d | %8d | %7d | %9d" % (kk, tot, c["KILL_CERT"], tot - c["KILL_CERT"], c["SURV_PROVED_Q"],
                                                                      c["SURV_3PRIMES"], c["UNDECIDED"]))
        uc = collections.Counter(fin[p].status for p in self.universe if lab[p] == "UNDECIDED")
        uc2 = collections.Counter(fin[p].modp for p in self.universe if lab[p] == "UNDECIDED")
        print("\n  UNDECIDED by final pipeline outcome: %s ; by mod-p triage: %s" % (dict(uc), dict(uc2)))
        e1c = getattr(self, "e1_const", [])
        print("  UNDECIDED where E1 over Q found a constant (1 in the ideal, but NO checked certificate, so kept): %d" % len(e1c))
        us = set(self.universe)
        cin = [p for p in self.controls if p in us]
        ck = [p for p in cin if lab[p] == "KILL_CERT"]
        print("  positive controls in this pattern list: %d, killed: %d  (pass 0 checked all 341)" % (len(cin), len(ck)))
        led = self.ledger()
        print("  wall time per pass on this PC: %s" % ", ".join("%s %s" % (kx, fmt_h(v)) for kx, v in sorted(led.items())))
        if not self.pilot and kept < E.SZO_L6:
            print("\n  WATCH ITEM: |L6| = %d is BELOW SzO's 20,229. Not interpreted here (P05). See the formulation audit"
                  " in P04_report.md." % kept)
        p2 = json.load(open(self.path("pass2_list.json")))
        summary = {"mode": "pilot" if self.pilot else "full", "n_patterns": N, "labels": dict(cnt), "kept": kept,
                   "szo_C6": E.N_C6, "szo_L6": E.SZO_L6, "by_colours": {str(kx): dict(v) for kx, v in bycol.items()},
                   "undecided_by_pipeline": dict(uc), "undecided_by_modp": {str(kx): v for kx, v in uc2.items()},
                   "undecided_e1_constant": len(e1c), "undecided_e1_constant_patterns": sorted(e1c)[:1000],
                   "controls_in_list": len(cin), "controls_killed": len(ck),
                   "lists": json.load(open(self.path("lists_t1.json"))), "verify6": ver,
                   "policy": self.cfg["policy"], "e1_scope": e1_scope, "wall_s": led, "red_flags": self.redflags[:200],
                   "n_red_flags": len(self.redflags), "code_sha256": self.cfg["code_sha256"],
                   "c6_content_sha256": E.C6_CONTENT_SHA256,
                   "pass2": {kx: v for kx, v in p2.items() if kx != "patterns"}, "pass2_n": len(p2["patterns"]),
                   "L6_content_sha256": E.content_hash(self.path("L6.txt")),
                   "kills_content_sha256": E.content_hash(self.path("kills6.txt.gz")),
                   "status6_content_sha256": E.content_hash(self.path("status6.tsv")),
                   "L6_labels_content_sha256": E.content_hash(self.path("L6_labels.tsv")),
                   "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
        E.atomic_write_json(self.path("summary6.json"), summary)
        print("  summary6.json written (%s)" % E.hash_line(self.path("summary6.json")))
        return summary, ck

    # ----- pilot projection -----
    def pilot_projection(self, fin, ver):
        print("\n" + "=" * 72)
        print("PILOT -> PROJECTION FOR THE FULL RUN (537,230 systems, %d workers on this PC)" % self.W)
        print("=" * 72)
        N, n, W = E.N_C6, len(self.universe), self.W
        R1 = self.load_all_results("c")
        R2 = self.load_all_results("q")
        led = self.ledger()
        t1s = [min(P1_HARD, r.ttime) for r in R1.values()]
        m1 = sum(t1s) / len(t1s)
        lo1, hi1 = boot_ci(t1s)
        p1_task = N * m1 / W
        p1_wall = N * led.get("pass1", 0.0) / n
        print("  pass 1: mean %.3f s per system (95%% CI %.3f..%.3f) -> %s (CI %s..%s); measured throughput -> %s"
              % (m1, lo1, hi1, fmt_h(p1_task), fmt_h(N * lo1 / W), fmt_h(N * hi1 / W), fmt_h(p1_wall)))
        P1 = max(p1_task, p1_wall)
        n2 = len(R2)
        f2 = n2 / n
        B = json.load(open(self.path("pass2_list.json")))["budget"]
        t2s = [min(B + P2_HARD_EXTRA, r.ttime) for r in R2.values()]
        m2 = sum(t2s) / len(t2s) if t2s else 0.0
        p2_pilot = N * f2 * m2 / W
        print("  pass 2: %d of %d pilot systems (%.2f%%) -> ~%d systems; pilot mean %.1f s per system -> %s"
              % (n2, n, 100 * f2, int(N * f2), m2, fmt_h(p2_pilot)))
        bench = os.path.join(self.p03dir, "p03_bench6_results.jsonl")
        p2_bench, fb = None, 0.0
        if os.path.exists(bench):
            recs = []
            for line in open(bench, encoding="ascii"):
                o = json.loads(line)
                if o["id"].startswith('["E2'):
                    recs.append(o["res"])
            und = []
            for r in recs:
                tb = r.get("t_modp", 0) + r.get("t_small", 0) + r.get("t_q", 0)
                if (r.get("status") == "kill" and tb <= P1_BUDGET) or (r.get("status") == "kept_gb_complete" and r.get("t_modp", 99) <= P1_BUDGET):
                    continue
                tt = sum(r.get(kx, 0) for kx in ("t_modp", "t_small", "t_q", "t_cert", "t_check"))
                und.append(tt if r.get("status") in GOOD_P1 else B + 15.0)
            if recs:
                fb = len(und) / len(recs)
                mb = sum(und) / len(und) if und else 0.0
                p2_bench = N * fb * mb / W
                print("          P03 bench data on this PC (%d systems, cap 60 s): %.2f%% need pass 2, mean %.1f s -> %s"
                      % (len(recs), 100 * fb, mb, fmt_h(p2_bench)))
        P2 = max(p2_pilot, p2_bench or 0.0)
        p2_worst = N * max(f2, fb) * (B + 15.0) / W
        print("          worst case (the larger fraction, every system using its full %.0f s): %s" % (B, fmt_h(p2_worst)))
        kills = [fin[p] for p in self.universe if fin[p].status == "kill"]
        chk_all = sum(r.t_check for r in kills)                       # checker time of EVERY kill (measured in the workers)
        chk_big = sum(r.t_check for r in kills if r.stored == "recipe")
        cpu_chk = float(ver.get("cpu_check_s", 0.0))                  # pass 3: stored certificates
        cpu_reg = float(ver.get("cpu_regen_s", 0.0))                  # pass 3: regenerate + check the recipes
        P3 = N / n * max(chk_all, cpu_chk + chk_big) * 1.1 / W        # S1: every certificate is stored and checked
        P3_s3 = N / n * (cpu_chk + cpu_reg) * 1.1 / W                 # S3: big ones regenerated first
        print("  pass 3: pilot checker CPU %.0f s for all %d certificates; this pilot's pass 3 (S3): %.0f s stored + %.0f s"
              " regenerating %d recipes -> full run S1: %s, S3: %s"
              % (chk_all, len(kills), cpu_chk, cpu_reg, int(ver.get("n_recipes", 0)), fmt_h(P3), fmt_h(P3_s3)))
        ckA, ckB = E.open_checkpoint(self.path("pass4a.jsonl")), E.open_checkpoint(self.path("pass4b.jsonl"))
        A, Bv = list(ckA.done.values()), list(ckB.done.values())
        ckA.close(); ckB.close()
        ta = sum(task_time(r) for r in A)
        tb = sum(min(P4_E1_CAP, task_time(r)) for r in Bv)
        P4a = N / n * ta / W
        P4b_all = N / n * tb / W
        P4 = P4a + min(P4b_all, P4_E1_ALL_MAX_H * 3600)
        print("  pass 4: (a) two primes %s; (b) E1 on all kept ~%s (run on all only if <= %.0f h)" % (fmt_h(P4a), fmt_h(P4b_all), P4_E1_ALL_MAX_H))
        gz = [float(r.gz) for r in kills]
        mgz = sum(gz) / max(1, len(gz))
        lo, hi = boot_ci(gz) if gz else (0, 0)
        kf = len(kills) / n
        s1, s1lo, s1hi = N * kf * mgz / 1e9, N * kf * lo / 1e9, N * kf * hi / 1e9
        g3 = [g if g <= S3_THRESHOLD else 1500.0 for g in gz]
        m3 = sum(g3) / max(1, len(g3))
        lo3, hi3 = boot_ci(g3) if g3 else (0, 0)
        s3, s3hi = N * kf * m3 / 1e9, N * kf * hi3 / 1e9
        print("\n  storage: %d kills in the pilot (%.2f%%), mean certificate %.0f KB (gzip)" % (len(kills), 100 * kf, mgz / 1e3))
        print("    S1 (all certificates): %.1f GB (95%% CI %.1f..%.1f GB)   [P03 bench: %.1f GB, upper %.1f GB]" % (s1, s1lo, s1hi, P03_S1_GB, P03_S1_HI_GB))
        print("    S3 (recipes above 300 KB): %.1f GB (upper %.1f GB)        [P03 bench: %.1f GB, upper %.1f GB]" % (s3, s3hi, P03_S3_GB, P03_S3_HI_GB))
        proj = {"pass1_s": P1, "pass1_task_s": p1_task, "pass1_wall_s": p1_wall, "pass2_s": P2, "pass2_worst_s": p2_worst,
                "pass2_bench_s": p2_bench, "pass3_S1_s": P3, "pass3_S3_s": P3_s3, "pass4_s": P4,
                "storage": {"S1_gb": s1, "S1_hi_gb": s1hi, "S3_gb": s3, "S3_hi_gb": s3hi}, "workers": W,
                "n_pilot": n, "time": time.time()}
        pol, free, need1, need3 = self.choose_policy()
        P3p = P3 if pol == "S1" else P3_s3
        tot = P1 + P2 + P3p + P4
        tot_worst = P1 + p2_worst + P3p + P4
        proj.update(policy=pol, total_s=tot, total_worst_s=tot_worst)
        E.atomic_write_json(self.path("pilot_projection.json"), proj)
        print("\n  PROJECTED FULL RUN on this PC (%d workers), storage policy %s:" % (W, pol))
        print("    pass 1 %s | pass 2 %s (worst case %s) | pass 3 %s | pass 4 %s" % (fmt_h(P1), fmt_h(P2), fmt_h(p2_worst), fmt_h(P3p), fmt_h(P4)))
        verdict = ("within the rule" if tot_worst <= TOTAL_MAX_H * 3600 else
                   ("within the rule (if needed, the pass-2 budget is lowered automatically)" if tot <= TOTAL_MAX_H * 3600
                    else "ABOVE the rule"))
        print("    TOTAL about %s  (with the pass-2 worst case: %s)   rule: <= %.0f h -> %s"
              % (fmt_h(tot), fmt_h(tot_worst), TOTAL_MAX_H, verdict))
        return proj, tot

    # ----- main -----
    def run(self):
        self.load_inputs()
        print("\n" + "=" * 72)
        print("SETUP")
        print("=" * 72)
        self.cfg = self.load_config()
        print("  run folder: %s" % self.rundir)
        print("  workers %d, RAM budget %.1f GB in total (per worker: hard limit %.0f MB, a task stops if it grows by %.0f MB)"
              % (self.W, self.ram_gb, self.mem["per_worker_mb"], self.mem["task_growth_cap_mb"]))
        print("  storage policy: %s (S3 threshold %d bytes gzip)" % (self.cfg["policy"], S3_THRESHOLD))
        print("  free disk: %.1f GB" % self.disk_check())
        self.pass0()
        self.pass1()
        self.pass2()
        fin = self.write_lists()
        ver = self.pass3()
        A, B, e1_scope, sample = self.pass4(fin)
        lab = self.labels_and_outputs(fin, self.load_all_results("c"), self.load_all_results("q"), A, B)
        summary, ck = self.final_report(fin, lab, ver, e1_scope, sample)
        if ck:
            raise Fatal("positive controls killed: %s" % ck[:3])
        if self.pilot:
            self.pilot_projection(fin, ver)
        return summary


def status_report(args):
    """--status: read the files on disk; never writes anything."""
    rundir = os.path.join(HERE, "pilot") if args.pilot else HERE
    P = lambda *a: os.path.join(rundir, *a)
    print("p04_rank6.py --status   (%s)   %s" % (rundir, time.strftime("%Y-%m-%d %H:%M:%S")))
    if not os.path.exists(P("run_config.json")):
        print("  no run has been started in this folder yet")
        print("RESULT: PASS (status report only; nothing was changed)")
        return 0
    cfg = json.load(open(P("run_config.json")))
    print("  mode %s, started %s, storage policy %s" % (cfg["mode"], cfg["started_text"], cfg["policy"]))
    nch = cfg["nchunk"]
    sizes = {"c%04d" % j: (E.N_C6 // nch + (1 if j < E.N_C6 % nch else 0)) for j in range(nch)}
    if cfg.get("pilot_chunks"):
        sizes = {"c%04d" % j: sizes["c%04d" % j] for j in cfg["pilot_chunks"]}
    total1 = sum(sizes.values())
    done1 = sum(s for n, s in sizes.items() if os.path.exists(P("res6", n + ".jsonl.gz")))
    jd = P("journal")
    inflight = 0
    if os.path.isdir(jd):
        for fn in os.listdir(jd):
            if fn.startswith("c") and fn.endswith(".res.jsonl"):
                with open(os.path.join(jd, fn), "rb") as f:
                    inflight += f.read().count(b"\n")
    passes = [("pass 0 (controls)", os.path.exists(P("pass0_done.json"))), ("pass 1", os.path.exists(P("pass1_done.json"))),
              ("pass 2", os.path.exists(P("pass2_done.json"))), ("pass 3", os.path.exists(P("verify6_summary.json"))),
              ("pass 4", os.path.exists(P("pass4_done.json"))), ("final report", os.path.exists(P("summary6.json")))]
    print("  finished: %s" % ", ".join(n for n, d in passes if d) if any(d for _, d in passes) else "  nothing finished yet")
    print("  pass 1: %d / %d systems done (%.1f%%)" % (done1 + inflight, total1, 100.0 * (done1 + inflight) / total1))
    if os.path.exists(P("pass2_list.json")):
        L = json.load(open(P("pass2_list.json")))
        n2 = len(L["patterns"])
        ch = [("q%04d" % (i // PASS2_CHUNK), min(PASS2_CHUNK, n2 - i)) for i in range(0, n2, PASS2_CHUNK)]
        d2 = sum(s for n, s in ch if os.path.exists(P("res6", n + ".jsonl.gz")))
        if os.path.isdir(jd):
            for fn in os.listdir(jd):
                if fn.startswith("q") and fn.endswith(".res.jsonl"):
                    with open(os.path.join(jd, fn), "rb") as f:
                        d2 += f.read().count(b"\n")
        print("  pass 2: %d / %d systems done (budget %.0f s)" % (d2, n2, L["budget"]))
    if os.path.exists(P("progress.json")):
        pr = json.load(open(P("progress.json")))
        age = time.time() - pr.get("heartbeat", 0)
        alive = None
        try:
            import psutil
            alive = psutil.pid_exists(int(pr.get("pid", -1)))
        except Exception:
            pass
        running = age < 600 and alive is not False and os.path.exists(P("run.lock"))
        print("  last progress update %s (%.0f s ago) -> the job is %s" % (pr.get("heartbeat_text"), age,
              "RUNNING" if running else "NOT running (finished, interrupted or stopped)"))
        if pr.get("rate_per_s"):
            print("  at that time: %s, %s / %s, rate %.2f systems/s, ETA this pass %s, ETA all passes ~%s"
                  % (pr.get("pass"), pr.get("done"), pr.get("total"), pr["rate_per_s"], fmt_h(pr.get("eta_pass_s")), fmt_h(pr.get("eta_total_s"))))
    if os.path.exists(P("times.json")):
        print("  wall time so far: %s" % ", ".join("%s %s" % (k, fmt_h(v)) for k, v in sorted(json.load(open(P("times.json"))).items())))
    cd = P("certs6")
    if os.path.isdir(cd):
        print("  certs6\\: %d files, %.2f GB; free disk %.1f GB" % (len(os.listdir(cd)), sum(os.path.getsize(os.path.join(cd, f)) for f in os.listdir(cd)) / 1e9, E.free_disk_gb(rundir)))
    if os.path.exists(P("summary6.json")):
        s = json.load(open(P("summary6.json")))
        print("  FINAL: labels %s, kept %d" % (s["labels"], s["kept"]))
    print("RESULT: PASS (status report only; nothing was changed)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="P04 level-6 certified rank stage")
    ap.add_argument("--pilot", action="store_true", help="pilot run on 2 chunks in the folder pilot\\")
    ap.add_argument("--go", action="store_true", help="the FULL run (only after the orchestrator says GO)")
    ap.add_argument("--status", action="store_true", help="print progress from the files on disk (read-only)")
    ap.add_argument("--fresh", action="store_true", help="pilot only: delete pilot\\ first")
    ap.add_argument("--workers", type=int, default=min(7, max(1, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--ram-gb", type=float, default=7.0)
    ap.add_argument("--p03dir", default=os.path.join(HERE, "..", "P03"))
    ap.add_argument("--allow-code-change", action="store_true")
    ap.add_argument("--debug-limit", type=int, default=0, help=argparse.SUPPRESS)   # sandbox testing only
    ap.add_argument("--debug-policy", default=None, choices=("S1", "S3"), help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.status:
        return status_report(args)
    if not args.pilot and not args.go:
        print(__doc__)
        print("Nothing was started. Use --pilot (now), --status, or --go (full run, only after the orchestrator says GO).")
        print("RESULT: FAIL nothing done (no mode chosen)")
        return 2
    if args.pilot and args.go:
        print("RESULT: FAIL choose either --pilot or --go")
        return 2
    rundir = os.path.join(HERE, "pilot") if args.pilot else HERE
    if args.fresh:
        if not args.pilot:
            print("RESULT: FAIL --fresh is only allowed with --pilot")
            return 2
        if os.path.isdir(rundir):
            shutil.rmtree(rundir)
    os.makedirs(rundir, exist_ok=True)
    logp = os.path.join(rundir, "p04_rank6_pilot.log" if args.pilot else "p04_rank6.log")
    E.start_log(logp)
    E.env_record("p04_rank6.py  (Erdos #132, worker prompt P04, task T1)  mode: %s" % ("PILOT" if args.pilot else "FULL RUN"))
    C.set_low_priority()
    R = Runner(args)
    R.mem = C.set_memory_budget(args.ram_gb * 1024, R.W)
    print("  log file: %s (appended on every start)" % logp)
    code = 1
    try:
        R.acquire_lock()
        with E.KeepAwake():
            R.run()
        if R.redflags:
            print("\nRed flags: %d" % len(R.redflags))
            for f in R.redflags[:10]:
                print("  - " + f)
            print("RESULT: FAIL red flags (see above; the outputs are complete and safe, but must be looked at)")
        else:
            if args.pilot:
                print("\nPILOT FINISHED. Do NOT start the full run (--go) until the orchestrator says GO.")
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
