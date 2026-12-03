# -*- coding: utf-8 -*-
"""
p05_l6_analysis.py   (Erdos #132, worker prompt P05, task T3)  --  discrepancy-analysis toolkit for level 6

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
After the level-6 run (p04_rank6.py) has finished, this script reads its
output files and answers: "how does our kept list L6 compare with
Szollosi-Ostergard's 20,229, and what could explain a difference?"
It only READS the P04 folder; everything it writes goes into P05\\analysis6\\
(or P05\\analysis6_pilot\\ for the pilot).  One process, a few minutes, no
python-flint, no heavy computation, nothing is killed or kept by it.

  1. It checks the CONTENT hashes of status6.tsv, L6.txt, kills6.txt.gz and
     L6_labels.tsv against the values recorded in summary6.json, and checks
     that the labels in status6.tsv agree with the lists and with the counts in
     summary6.json.  Any mismatch: RESULT: FAIL (nothing else is reported).
  2. (a) Counts by label and by number of colours; kept vs SzO's 20,229.
  3. (b) Time profile of our certified kills: for T = 1, 10, 60, 120 s, how many
     kills needed more than T seconds, measured three ways
       (i)   total pipeline time (pass 1 + pass 2)            [status6.tsv]
       (ii)  our Q-stage time (Buchberger over Q, deciding pass) [res6\\ records]
       (iii) the mod-p Groebner time (deciding pass)            [res6\\ records]
     and |L6| + (that number) next to 20,229.  This is WEAK evidence at best:
     SzO used CoCoALib on other hardware and report no time limits.
  4. (c) The design of an independent second certificate path (text only) and a
     seeded random sample of 200 kills for it (written to a file).
  5. (d) The possible explanations of a difference and, for each, the test
     that separates it from the others.
Outputs: p05_l6_analysis.log, p05_l6_analysis.json, p05_l6_analysis.md,
second_path_sample200.txt, undecided6.txt (the T2 targets, E1-constant ones first).

Commands (Anaconda Prompt, env c7, in the P05 folder) -- ONLY after the level-6 run has ended:
    python p05_l6_analysis.py                    the full run in ..\\P04
    python p05_l6_analysis.py --pilot            the pilot in ..\\P04\\pilot
    python p05_l6_analysis.py --p04dir PATH      any other P04 run folder
Test mode (only status6.tsv and summary6.json available, e.g. the Windows pilot files):
    python p05_l6_analysis.py --status6 FILE --summary6 FILE --partial
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, json, time, argparse, collections, random, gzip

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p05_util as U

SZO_L6 = U.SZO_L[6]             # 20,229 (SzO Table 9, "#CGM up to (5)", n = 6)
N_C6 = U.SZO_C[6]               # 537,230
T_MAIN = (1.0, 10.0, 60.0, 120.0)
T_GRID = (0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 7.5, 10.0, 15.0, 20.0, 30.0, 45.0, 60.0, 90.0, 120.0, 180.0, 300.0)
SAMPLE_SEED, SAMPLE_N = 20261130, 200
LABELS = ("KILL_CERT", "SURV_PROVED_Q", "SURV_3PRIMES", "UNDECIDED")


class Fail(Exception):
    pass


def fnum(s):
    return None if s in ("-", "", None) else float(s)


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

COLS = ("pattern", "colours", "label", "decided_in_pass", "pass1_status", "pass1_time_s", "pass2_status",
        "pass2_time_s", "E1_over_Q")


class Row(tuple):
    """One status6.tsv line, only the columns used here (compact: 537,230 rows fit in ~200 MB)."""
    __slots__ = ()
    def __getitem__(self, k):
        return tuple.__getitem__(self, COLS.index(k) if isinstance(k, str) else k)


def read_status6(path):
    hdr = None
    rows = []
    opener = gzip.open if path.endswith(".gz") else open
    I = sys.intern
    with opener(path, "rb") as f:
        for raw in f:
            l = raw.decode("ascii").rstrip("\r\n")
            if not l:
                continue
            fl = l.split("\t")
            if hdr is None:
                hdr = fl
                missing = [c for c in COLS if c not in hdr]
                if missing:
                    raise Fail("status6.tsv lacks the columns %s" % missing)
                pos = [hdr.index(c) for c in COLS]
                continue
            if len(fl) != len(hdr):
                raise Fail("status6.tsv: a line has %d fields instead of %d" % (len(fl), len(hdr)))
            rows.append(Row(I(fl[i]) if j >= 2 else fl[i] for j, i in enumerate(pos)))
    return hdr, rows


def read_res6(d):
    """{pattern: record} for pass 1 (c*.jsonl.gz) and pass 2 (q*.jsonl.gz)."""
    R1, R2 = {}, {}
    nfiles = [0, 0]
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".jsonl.gz"):
            continue
        tgt = R1 if fn.startswith("c") else R2 if fn.startswith("q") else None
        if tgt is None:
            continue
        nfiles[0 if tgt is R1 else 1] += 1
        with gzip.open(os.path.join(d, fn), "rb") as f:
            for raw in f:
                line = raw.strip()
                if line:
                    o = json.loads(line)
                    r = o["r"]
                    # keep only what is used (537,230 full records would need about 1 GB)
                    tgt[o["p"]] = {"status": sys.intern(str(r.get("status"))),
                                   "t_q": float(r.get("t_q", 0.0) or 0.0), "t_modp": float(r.get("t_modp", 0.0) or 0.0)}
    return R1, R2, nfiles


# ---------------------------------------------------------------------------
# the analysis
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="P05 T3: level-6 discrepancy analysis (read-only on P04)")
    ap.add_argument("--p04dir", default=None, help="P04 run folder (default ..\\P04, or ..\\P04\\pilot with --pilot)")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--status6", default=None, help="test mode: a status6.tsv file")
    ap.add_argument("--summary6", default=None, help="test mode: a summary6.json file")
    ap.add_argument("--partial", action="store_true",
                    help="allow missing files (L6.txt, kills6.txt.gz, L6_labels.tsv, res6\\); for tests only")
    ap.add_argument("--out", default=None, help="output folder (default P05\\analysis6 or analysis6_pilot)")
    ap.add_argument("--tag", default=None, help="label for this analysis in the outputs")
    ap.add_argument("--debug-full-szo", type=int, default=None, help=argparse.SUPPRESS)   # sandbox test of the full-run branch
    a = ap.parse_args()

    p04 = a.p04dir or os.path.join(HERE, "..", "P04", "pilot" if a.pilot else "")
    p04 = os.path.abspath(p04)
    st_path = a.status6 or os.path.join(p04, "status6.tsv")
    sm_path = a.summary6 or os.path.join(p04, "summary6.json")
    out = os.path.abspath(a.out or os.path.join(HERE, "analysis6_pilot" if a.pilot else "analysis6"))
    os.makedirs(out, exist_ok=True)
    U.start_log(os.path.join(out, "p05_l6_analysis.log"))
    U.env_record("p05_l6_analysis.py  (Erdos #132, worker prompt P05, task T3)", with_packages=True)
    chk = U.Checks()
    res = {"tag": a.tag, "p04dir": p04, "status6": st_path, "summary6": sm_path, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        run(a, p04, st_path, sm_path, out, chk, res)
    except Fail as e:
        chk.check(False, str(e))
    res["result"] = chk.result_line()
    U.atomic_write_json(os.path.join(out, "p05_l6_analysis.json"), res)
    print("\n  outputs in %s" % out)
    print(chk.result_line())
    return 0 if not chk.fails else 1


def run(a, p04, st_path, sm_path, out, chk, res):
    print("\n" + "=" * 72)
    print("1. INPUT FILES AND HASH CHECKS (read-only; nothing in P04 is changed)")
    print("=" * 72)
    print("  P04 folder: %s" % p04)
    if not os.path.exists(st_path) or not os.path.exists(sm_path):
        raise Fail("status6.tsv or summary6.json not found (%s, %s)" % (st_path, sm_path))
    S = json.load(open(sm_path, encoding="ascii"))
    mode = S.get("mode", "?")
    global SZO_L6
    if a.debug_full_szo is not None:          # TEST ONLY: treat a pilot as a full run against a fake reference count
        mode, SZO_L6 = "full", a.debug_full_szo
        print("  DEBUG TEST: treated as a full run, reference count replaced by %d (sandbox test only)" % SZO_L6)
    print("  summary6.json: mode %s, finished %s, %s" % (mode, S.get("finished"), U.hash_line(sm_path)))
    res["mode"] = mode
    want = {"status6.tsv": (st_path, S.get("status6_content_sha256")),
            "L6.txt": (os.path.join(p04, "L6.txt"), S.get("L6_content_sha256")),
            "kills6.txt.gz": (os.path.join(p04, "kills6.txt.gz"), S.get("kills_content_sha256")),
            "L6_labels.tsv": (os.path.join(p04, "L6_labels.tsv"), S.get("L6_labels_content_sha256"))}
    have = {}
    missing = []
    for name, (path, h) in want.items():
        if not os.path.exists(path):
            missing.append(name)
            print("  %-14s not available" % name)
            continue
        ch = U.content_hash(path)
        have[name] = path
        chk.check(ch == h, "%-14s content SHA-256 %s %s summary6.json" % (name, ch, "=" if ch == h else "!="))
    if missing and not a.partial:
        raise Fail("missing files: %s (use --partial only for tests)" % ", ".join(missing))
    if chk.fails:
        raise Fail("content hashes do not match summary6.json -- stop (are these the final files?)")
    hdr, rows = read_status6(st_path)
    lab = {r["pattern"]: r["label"] for r in rows}
    N = len(rows)
    cnt = collections.Counter(lab.values())
    chk.check(dict(cnt) == dict(S.get("labels", {})),
              "label counts in status6.tsv = summary6.json: %s" % dict(sorted(cnt.items())))
    chk.check(N == S.get("n_patterns"), "status6.tsv has %d patterns = summary6.json n_patterns" % N)
    chk.check(all(int(r["colours"]) == int(max(r["pattern"])) + 1 for r in rows), "colour column = largest colour + 1 in every row")
    chk.check(len(set(lab)) == N and [r["pattern"] for r in rows] == sorted(lab), "patterns distinct and sorted")
    kept = sorted(p for p, L in lab.items() if L != "KILL_CERT")
    kills = sorted(p for p, L in lab.items() if L == "KILL_CERT")
    chk.check(len(kept) == S.get("kept"), "kept = %d = summary6.json 'kept'" % len(kept))
    if "L6.txt" in have:
        chk.check(U.read_list(have["L6.txt"]) == kept, "L6.txt = the patterns of status6.tsv not labelled KILL_CERT")
    if "kills6.txt.gz" in have:
        chk.check(U.read_list(have["kills6.txt.gz"]) == kills, "kills6.txt.gz = the patterns labelled KILL_CERT")
    if mode == "full" and a.debug_full_szo is None:
        chk.check(N == N_C6, "full run: status6.tsv covers all 537,230 patterns of C6")
    if chk.fails:
        raise Fail("status6.tsv is not consistent with the lists / summary6.json")
    for f in ("controls_killed",):
        chk.check(S.get(f, 0) == 0, "summary6.json: %s = %s" % (f, S.get(f)))
    print("  red flags recorded by p04_rank6.py: %d" % S.get("n_red_flags", 0))
    res["n_red_flags"] = S.get("n_red_flags", 0)
    res["hash_checks"] = {k: U.content_hash(v) for k, v in have.items()}
    res["missing_files"] = missing

    # per-stage records
    R1, R2 = {}, {}
    resdir = os.path.join(p04, "res6")
    if os.path.isdir(resdir):
        R1, R2, nf = read_res6(resdir)
        print("  res6\\: %d pass-1 chunk files (%d records), %d pass-2 chunk files (%d records)" % (nf[0], len(R1), nf[1], len(R2)))
        chk.check(set(R1) == set(lab), "every status6 pattern has exactly one pass-1 record in res6\\")
        p2set = {r["pattern"] for r in rows if r["pass2_status"] != "-"}
        chk.check(set(R2) == p2set, "pass-2 records in res6\\ = the %d patterns with a pass-2 status" % len(p2set))
        bad = [r["pattern"] for r in rows if R1.get(r["pattern"], {}).get("status") != r["pass1_status"]
               or (r["pass2_status"] != "-" and R2.get(r["pattern"], {}).get("status") != r["pass2_status"])]
        chk.check(not bad, "statuses in res6\\ agree with status6.tsv (%d disagreements)" % len(bad))
        if chk.fails:
            raise Fail("res6\\ records are not consistent with status6.tsv")
    else:
        print("  res6\\ not available: measures (ii) and (iii) of section 3 are skipped")
        if not a.partial:
            raise Fail("res6\\ folder not found")
    have_res = bool(R1)

    # ---------------------------------------------------------------- (a)
    print("\n" + "=" * 72)
    print("2. (a) COUNTS")
    print("=" * 72)
    full = (mode == "full")
    print("  patterns: %d%s" % (N, "" if full else "   (PILOT: a strided sample, NOT the level-6 result)"))
    for L in LABELS:
        print("    %-14s %8d" % (L, cnt.get(L, 0)))
    print("  kept |L6| = %d" % len(kept))
    diff = len(kept) - SZO_L6
    if full:
        print("  SzO Table 9 (#CGM up to (5), n = 6): %d ;  difference ours - SzO = %+d  (%s)"
              % (SZO_L6, diff, "we keep FEWER" if diff < 0 else "we keep MORE" if diff > 0 else "EQUAL"))
    else:
        sc = N_C6 / float(N)
        print("  pilot share kept: %.2f %% (SzO overall: %.2f %%); naive x%.1f extrapolation: %.0f (not a result)"
              % (100.0 * len(kept) / N, 100.0 * SZO_L6 / N_C6, sc, len(kept) * sc))
    bycol = collections.defaultdict(collections.Counter)
    for r in rows:
        bycol[int(r["colours"])][r["label"]] += 1
    print("\n    colours |  patterns |  KILL_CERT |   kept | PROVED_Q | 3PRIMES | UNDECIDED")
    for k in sorted(bycol):
        c = bycol[k]
        t = sum(c.values())
        print("    %7d | %9d | %10d | %6d | %8d | %7d | %9d" % (k, t, c["KILL_CERT"], t - c["KILL_CERT"],
                                                              c["SURV_PROVED_Q"], c["SURV_3PRIMES"], c["UNDECIDED"]))
    und = [r for r in rows if r["label"] == "UNDECIDED"]
    und_e1 = sorted(r["pattern"] for r in und if r["E1_over_Q"] == "kill")
    und_other = sorted(r["pattern"] for r in und if r["E1_over_Q"] != "kill")
    print("\n  UNDECIDED: %d (E1 over Q found a constant: %d; other: %d)" % (len(und), len(und_e1), len(und_other)))
    U.write_list(os.path.join(out, "undecided6.txt"), und_e1 + und_other)
    print("  undecided6.txt written (T2 targets; the E1-constant ones first): %s"
          % U.hash_line(os.path.join(out, "undecided6.txt")))
    res["counts"] = {"n": N, "labels": dict(cnt), "kept": len(kept), "szo_L6": SZO_L6, "diff_vs_szo": diff if full else None,
                     "by_colours": {str(k): dict(v) for k, v in bycol.items()},
                     "undecided_e1_constant": len(und_e1), "undecided_other": len(und_other)}

    # ---------------------------------------------------------------- (b)
    print("\n" + "=" * 72)
    print("3. (b) TIME PROFILE OF THE CERTIFIED KILLS (weak evidence only)")
    print("=" * 72)
    killrows = [r for r in rows if r["label"] == "KILL_CERT"]
    metrics = collections.OrderedDict()
    metrics["total"] = [(fnum(r["pass1_time_s"]) or 0.0) + (fnum(r["pass2_time_s"]) or 0.0) for r in killrows]
    if have_res:
        tq, tm = [], []
        for r in killrows:
            p = r["pattern"]
            rec = R2[p] if r["decided_in_pass"] == "2" else R1[p]
            tq.append(float(rec.get("t_q", 0.0) or 0.0))
            tm.append(float(rec.get("t_modp", 0.0) or 0.0))
        metrics["q_stage"] = tq
        metrics["modp"] = tm
    names = {"total": "(i) total pipeline time, pass 1 + pass 2",
             "q_stage": "(ii) our Q-stage time (Buchberger over Q, deciding pass)",
             "modp": "(iii) mod-p Groebner time (deciding pass; time to reach the constant)"}
    nk, nkept = len(killrows), len(kept)
    prof = {}
    for m, xs in metrics.items():
        xs_sorted = sorted(xs, reverse=True)
        grid = {}
        for T in sorted(set(T_GRID) | set(T_MAIN)):
            grid[T] = sum(1 for x in xs if x > T)
        print("\n  %s:" % names[m])
        print("     T (s) | kills slower than T | |L6| + that | vs %d%s" % (SZO_L6, "" if full else "   (pilot: raw counts)"))
        for T in T_MAIN:
            v = nkept + grid[T]
            print("    %6.0f | %19d | %11d | %+d" % (T, grid[T], v, v - SZO_L6))
        need = SZO_L6 - nkept
        tmatch = None
        if full and 0 < need <= nk:
            tmatch = xs_sorted[need - 1]
            print("    -> |L6| + (kills slower than T) = %d exactly when T is just below %.3f s (the %d-th slowest kill)."
                  % (SZO_L6, tmatch, need))
        elif full and need <= 0:
            print("    -> |L6| >= %d already: no time limit can explain a deficit (there is none)." % SZO_L6)
        elif full:
            print("    -> even counting every kill, |L6| + kills < %d" % SZO_L6)
        qs = [xs_sorted[int(q * (nk - 1))] for q in (0.0, 0.01, 0.1, 0.5)] if nk else []
        if qs:
            print("    slowest kill %.3f s; 99th percentile %.3f s; 90th %.3f s; median %.3f s" % (qs[0], qs[1], qs[2], qs[3]))
        prof[m] = {"grid": {str(T): grid[T] for T in grid}, "L6_plus": {str(T): nkept + grid[T] for T in grid},
                   "t_match": tmatch, "max": qs[0] if qs else None, "p99": qs[1] if qs else None,
                   "p90": qs[2] if qs else None, "median": qs[3] if qs else None}
        if m == "total":
            # which colour classes are the slow kills in?
            slow = collections.Counter(int(r["colours"]) for r, x in zip(killrows, xs) if x > 10.0)
            print("    kills slower than 10 s by number of colours: %s" % dict(sorted(slow.items())))
            prof[m]["slow10_by_colours"] = {str(k): v for k, v in slow.items()}
    if not have_res:
        print("\n  (ii) and (iii): res6\\ records not available in this test, skipped.")
    print("""
  How to read this (WEAK evidence at best):
  - If SzO kept every system their computation did not finish within some time limit,
    their count would be |L6| + (our kills that are 'hard' for THEIR engine).  We can only
    measure hardness for OUR engines; CoCoALib (SzO's ref. [1]) on their hardware orders
    systems differently, and SzO report no time limits at all.
  - So a T with |L6| + (kills slower than T) close to 20,229 is consistent with the
    'time-limit' hypothesis but does not show it; and no such T does not refute it.
  - (iii) is the closest we have to an engine-independent hardness measure: a mod-p
    Groebner computation of the same system, no certificate bookkeeping.""")
    res["time_profile"] = prof

    # ---------------------------------------------------------------- (c)
    print("\n" + "=" * 72)
    print("4. (c) DESIGN: an independent second certificate path for a sample of kills")
    print("=" * 72)
    rng = random.Random(SAMPLE_SEED)
    samp = sorted(rng.sample(kills, min(SAMPLE_N, len(kills)))) if kills else []
    U.write_list(os.path.join(out, "second_path_sample200.txt"), samp)
    print("  seeded random sample of %d kills (seed %d) written to second_path_sample200.txt: %s"
          % (len(samp), SAMPLE_SEED, U.hash_line(os.path.join(out, "second_path_sample200.txt"))))
    print(DESIGN_C)
    res["second_path_sample"] = {"seed": SAMPLE_SEED, "n": len(samp), "content_sha256": U.list_hash(samp)}

    # ---------------------------------------------------------------- (d)
    print("\n" + "=" * 72)
    print("5. (d) POSSIBLE EXPLANATIONS AND THE TESTS THAT SEPARATE THEM")
    print("=" * 72)
    if full and diff < 0:
        print("  Our |L6| = %d is BELOW %d by %d.  Every one of our kills has a certificate verified by the"
              " pure checker, and every condition we impose is necessary for a planar configuration (P04 §7)." % (nkept, SZO_L6, -diff))
        print(EXPL_BELOW)
    elif full and diff > 0:
        n_dec = cnt.get("SURV_PROVED_Q", 0)
        print("  Our |L6| = %d is ABOVE %d by %d.  We keep %d undecided and %d 3-prime survivors; %d are proved survivors."
              % (nkept, SZO_L6, diff, cnt.get("UNDECIDED", 0), cnt.get("SURV_3PRIMES", 0), n_dec))
        print(EXPL_ABOVE % {"ndec": n_dec, "szo": SZO_L6,
                            "cmp": "ABOVE" if n_dec > SZO_L6 else "not above"})
    elif full:
        print("  Our |L6| equals 20,229.  Equal counts do not prove equal lists; see (b) below.")
        print(EXPL_BELOW)
    else:
        print("  PILOT: no comparison with 20,229 is made.  The list below is what the full run will print.")
        print(EXPL_BELOW)

    # ---------------------------------------------------------------- markdown
    md = []
    md.append("# Level-6 discrepancy analysis (%s)\n" % ("FULL RUN" if full else "PILOT -- not the level-6 result"))
    md.append("Generated by p05_l6_analysis.py (AI-generated code, Claude/Anthropic), %s. Source folder: `%s`.\n"
              % (res["time"], p04))
    md.append("| label | count |\n|---|---|")
    for L in LABELS:
        md.append("| %s | %d |" % (L, cnt.get(L, 0)))
    md.append("| **kept (L6)** | **%d** |" % nkept)
    if full:
        md.append("| SzÖ Table 9 | 20,229 |\n| difference (ours − SzÖ) | %+d |" % diff)
    md.append("\n**Kills slower than T, and |L6| + that number** (weak evidence; our engines, not SzÖ's):\n")
    short = {"total": "(i) total pass 1+2", "q_stage": "(ii) Q stage", "modp": "(iii) mod p"}
    head = "| T (s) | " + " | ".join(short[m] for m in metrics) + " |"
    md.append(head)
    md.append("|---|" + "---|" * len(metrics))
    for T in T_MAIN:
        md.append("| %.0f | " % T + " | ".join("%d → %d" % (prof[m]["grid"][str(T)], prof[m]["L6_plus"][str(T)]) for m in metrics) + " |")
    if full:
        md.append("\nT at which |L6| + slow kills = 20,229 exactly: " +
                  "; ".join("%s: %s" % (m, ("%.3f s" % prof[m]["t_match"]) if prof[m]["t_match"] is not None else "none")
                            for m in metrics))
    md.append("\nUNDECIDED: %d (E1 constant: %d). Second-path sample: %d kills (seed %d)." % (len(und), len(und_e1), len(samp), SAMPLE_SEED))
    U.atomic_write_bytes(os.path.join(out, "p05_l6_analysis.md"), ("\n".join(md) + "\n").encode("utf-8"))
    print("\n  p05_l6_analysis.md written")


DESIGN_C = """
  Goal: test the possibility that OUR kills are unsound (a checker bug, or an encoding of
  the system that is stronger than planar realisability) with code that shares nothing
  with the first path.

  Formulation 2 (recommended): Cayley-Menger / principal-minor system.
    For a symmetric matrix the rank equals the size of its largest non-singular PRINCIPAL
    submatrix (any field).  So rank C <= 2 iff every principal minor of order 3, 4, 5
    vanishes, i.e. iff the Cayley-Menger determinants of all 4-, 5- and 6-point subsets
    vanish (CM(S u {b}) = +-det C_S).  Generators: the 15 + 6 + 1 = 22 CM determinants
    built directly from the squared distances (bordered matrices, no base point), colour 0
    normalised to 1, and the same Rabinowitsch product.  Its zero set equals ours, so by
    the Nullstellensatz it kills EXACTLY the same patterns -- but the polynomials, the
    construction code and the certificates are different.
  Engine 2: Buchberger over Q in a different code path (or Singular/msolve in WSL if the
    orchestrator approves installing them); certificates in the "cof" or "chain" format.
  Checker 2: a new pure-Python checker that rebuilds the CM determinants by its own
    Laplace expansion of the bordered matrices (no code from p03_cert_check.py).
  Alternative formulation: pinned isotropic coordinates (z, w) = (x+iy, x-iy),
    points 0 and 1 pinned at 0 and (1, 1); (z_i - z_j)(w_i - w_j) = d(colour).  Also
    equivalent over C (complex orthogonal group acts transitively on vectors of norm 1),
    but P02 found it slower.
  Cost estimate [CONJECTURE]: see P05_report.md, section T3(c) (sandbox measurements on
    a small sample); the run on 200 kills is planned at under 2 h on Bakeas's PC.
  Expected outcome if our kills are sound: every sampled kill is either re-certified
    by path 2 or path 2 runs out of time (undecided).  A complete Groebner basis WITHOUT
    a constant in path 2 for a pattern we killed would be a contradiction: stop and report."""

EXPL_BELOW = """
  (a) SzO kept systems WITHOUT a solution (e.g. aborted or time-limited computations;
      Prop. 12 is applied as "keep unless the basis is {1}").
      Tests: section 3 (weak); T4(b): if (a) holds and SzO decided level 7 exactly, our
      FULLY decided |L7| = 4,667 and C8 from it has 1,565 members.  Also our |C7| should
      then be at most SzO's 14,732 when our L6 is contained in theirs.
  (b) The two C6 lists differ although both have 537,230 members.
      Tests: an independent second generation path for C6 (P08: other canonical form,
      closure generation), the Burnside count (done in P03), the reference generator of
      P05 T1(e); a C6 difference would also show up at level 7 (|C7|, |L7| vs Table 9).
  (c) Our kills are unsound: a checker bug, or our system is stronger than planar
      realisability.
      Tests: section 4 (independent second certificate path on 200 sampled kills); the
      341 controls (never killed) and controls7 at level 7; the formulation audit
      (P04 §7); T4(a) shows unsolvability is hereditary, so an unsound level-6 kill of a
      pattern that extends to a solvable 7-point pattern would make our fully decided
      |L7| SMALLER than 4,667.
  (d) Something else: e.g. an extra filter in SzO that is not stated in Prop. 12, a typo
      in Table 9, a different colour bound.
      Test: re-read SzO Sec. 3-4 for any further rule; compare levels 7 and 8; ask nobody
      outside the project (no public action) unless the orchestrator decides so."""

EXPL_ABOVE = """
  We keep MORE than SzO.  Possible explanations:
  (a') SzO decided systems that we could not (UNDECIDED / SURV_3PRIMES): consistent if
       |L6| - UNDECIDED - SURV_3PRIMES <= 20,229.  Test: T2 (recertify the UNDECIDED).
  (b') Proved survivors: %(ndec)d is %(cmp)s 20,229.  If it is ABOVE, SzO killed systems
       that have a solution (or flint's Groebner basis is wrong, or the C6 lists differ).
       Test: exact solution points or verified Groebner bases for a sample of our proved
       survivors; second generation path.
  (c') The C6 lists differ (as in (b) of the 'below' case)."""


if __name__ == "__main__":
    sys.exit(main())
