# -*- coding: utf-8 -*-
"""
p04_regen6.py   (Erdos #132, worker prompt P04)  --  re-create certificates from recipes

AI-generated (Claude, Anthropic), 28 Nov 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
Under storage policy S3, a kill whose certificate is larger than 300 KB (gzip)
is stored as a RECIPE: the pattern, the list of Rabinowitsch factors that the
pipeline used, the SHA-256 of the certificate text, the code hashes and all
parameters.  The Q stage of the pipeline is deterministic, so running it again
on the same pattern and factor list gives the same certificate text.

This program does exactly that, for every recipe in a file, and writes the
certificate texts (one gzip member per certificate) to an output file.  It does
NOT judge them: p04_verify6.py checks every regenerated certificate with the
independent checker p03_cert_check.py and compares its SHA-256 with the recipe.
p04_verify6.py starts this program by itself; there is no need to run it by hand.

    python p04_regen6.py --in RECIPES.jsonl --out CERTS.jsonl.gz [--log FILE] [--ram-mb M]
"""

import sys, os, time, json, argparse, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p04_engine as E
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
        E.start_log(args.log)
    E.env_record("p04_regen6.py  (Erdos #132, P04: regenerate certificates from recipes)", with_packages=True, prefer_conda=False)
    C.set_low_priority()
    C.set_memory_budget(args.ram_mb, 1)
    recipes = [json.loads(l) for l in open(args.inp, encoding="ascii") if l.strip()]
    mine = E.code_hashes(E.RECIPE_CODE_FILES)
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
                txt, st, info = E.regen_certificate(p, r["factors"], time_cap=args.time_cap)
            except Exception as e:
                txt, st, info = None, "error", {"error": repr(e)[:200]}
            t = time.perf_counter() - t0
            rec = {"pattern": p, "status": st, "t": t, "code_warnings": warn}
            rec.update({k: v for k, v in info.items() if k in ("t_q", "t_cert", "cert_steps", "q_steps", "error")})
            if txt is not None:
                raw = txt.encode("ascii")
                rec["sha256"] = hashlib.sha256(raw).hexdigest()
                rec["matches_recipe"] = rec["sha256"] == r.get("cert_sha256")
                fo.write(E.gz_bytes(raw + b"\n"))
                nok += 1
            status.append(rec)
            print("  %s  %-10s %7.2f s  %s" % (p, st, t, "hash matches the recipe" if rec.get("matches_recipe") else
                                              ("HASH DIFFERS" if txt is not None else "no certificate")))
            sys.stdout.flush()
    os.replace(tmp, args.out)
    E.atomic_write_json(args.out + ".status.json", status)
    print("regenerated %d of %d" % (nok, len(recipes)))
    print("RESULT: PASS" if nok == len(recipes) else "RESULT: FAIL %d recipes did not regenerate" % (len(recipes) - nok))
    return 0


if __name__ == "__main__":
    sys.exit(main())
