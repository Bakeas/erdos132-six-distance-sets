# -*- coding: utf-8 -*-
"""
p06b_regenn.py   (Erdos #132, worker prompt P06b)  --  re-create level-n certificates from recipes

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.
Copied from p06_regen7.py (P06, unchanged); nothing in it depends on the level.

What it does (plain words)
--------------------------
Under storage policy S3, a kill whose certificate is larger than 300 KB (gzip) is stored
as a RECIPE: the pattern, the method that found the certificate, the Rabinowitsch factor
list it used, the SHA-256 of the certificate text, the code hashes and the python-flint
version.  Every method is deterministic (time and memory caps can only stop it), so
running it again gives the same certificate text.  This program does exactly that, for
every recipe in a file, and writes the texts (one gzip member each).  It does NOT judge
them: p06b_verifyn.py checks every regenerated certificate with p03_cert_check.py and
compares its SHA-256 with the recipe.  p06b_verifyn.py starts this program by itself.

    python p06b_regenn.py --in RECIPES.jsonl --out CERTS.jsonl.gz [--log FILE] [--ram-mb M] [--time-cap S]
"""

import sys, os, time, json, argparse, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
import p06_engine as E
C = E.C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", default=None)
    ap.add_argument("--ram-mb", type=float, default=1024.0)
    ap.add_argument("--time-cap", type=float, default=3600.0, help="per recipe; can only stop a run, never change it")
    args = ap.parse_args()
    if args.log:
        U.start_log(args.log)
    U.env_record("p06b_regenn.py  (Erdos #132, P06b: regenerate certificates from recipes)", with_packages=False)
    U.set_low_priority()
    C.set_memory_budget(args.ram_mb, 1)
    recipes = [json.loads(l) for l in open(args.inp, encoding="ascii") if l.strip()]
    mine = {k: U.content_hash(os.path.join(HERE, k)) for k in ("p03_core.py", "p05_engine.py", "p06_engine.py")}
    import flint
    status = []
    tmp = args.out + ".tmp"
    nok = 0
    with open(tmp, "wb") as fo:
        for r in recipes:
            p = r["pattern"]
            warn = [k for k, v in (r.get("code_sha256") or {}).items() if mine.get(k) != v]
            if warn:
                print("  WARNING %s: code differs from the code that made the recipe: %s" % (p, warn))
            if r.get("python_flint") and r["python_flint"] != flint.__version__:
                print("  WARNING %s: python-flint %s, recipe made with %s" % (p, flint.__version__, r["python_flint"]))
            t0 = time.perf_counter()
            try:
                txt, st, info = E.regen_certificate(r, time_cap=args.time_cap)
            except Exception as e:
                txt, st, info = None, "error", {"error": repr(e)[:200]}
            t = time.perf_counter() - t0
            rec = {"pattern": p, "status": st, "t": t, "code_warnings": warn, "method": r.get("method")}
            rec.update({k: v for k, v in info.items() if k in ("cert_steps", "why", "error")})
            if txt is not None:
                raw = txt.encode("ascii")
                rec["sha256"] = hashlib.sha256(raw).hexdigest()
                rec["matches_recipe"] = rec["sha256"] == r.get("cert_sha256")
                fo.write(E.gz_bytes(raw + b"\n"))
                nok += 1
            status.append(rec)
            print("  %s  %-24s %-8s %7.2f s  %s" % (p, r.get("method"), st, t, "hash matches the recipe" if rec.get("matches_recipe") else
                                                    ("HASH DIFFERS" if txt is not None else "no certificate")))
            sys.stdout.flush()
    U.replace_retry(tmp, args.out)
    U.atomic_write_json(args.out + ".status.json", status)
    print("regenerated %d of %d" % (nok, len(recipes)))
    print("RESULT: PASS" if nok == len(recipes) else "RESULT: FAIL %d recipes did not regenerate" % (len(recipes) - nok))
    return 0


if __name__ == "__main__":
    sys.exit(main())
