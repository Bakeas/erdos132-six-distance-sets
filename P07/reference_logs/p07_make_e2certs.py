# -*- coding: utf-8 -*-
"""
p07_make_e2certs.py  (Erdos #132, P07, SANDBOX ONLY)  --  genuine level-6 certificates in the P04 format

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human.
Test data for the T2 agreement test.  A seeded random sample of C6 patterns is run through the
UNCHANGED P04 pass-1 pipeline (p04_engine.task_p04_pipe with the pass-1 parameters: budget 10 s,
cap_small 2 s); every certificate it produces is written as one gzip member, exactly as in
P04\\certs6\\.  It judges nothing.  p07_check2.py does not import this file or any engine.

    python p07_make_e2certs.py --p04 DIR --c6 C6.txt.gz --n N --seed S --out OUT.jsonl.gz [--part k/K]
"""
import sys, os, time, json, argparse, gzip, random

ap = argparse.ArgumentParser()
ap.add_argument("--p04", required=True)
ap.add_argument("--c6", required=True)
ap.add_argument("--n", type=int, default=3000)
ap.add_argument("--seed", type=int, default=20261201)
ap.add_argument("--out", required=True)
ap.add_argument("--part", default="0/1")
a = ap.parse_args()
sys.path.insert(0, os.path.abspath(a.p04))
import p04_engine as E

C6 = [l for l in gzip.open(a.c6, "rt", encoding="ascii").read().split("\n") if l.strip() and not l.startswith("#")]
rng = random.Random(a.seed)
pats = sorted(rng.sample(C6, a.n))
k, K = map(int, a.part.split("/"))
pats = pats[k::K]
tsv = open(a.out + ".tsv", "w")
tsv.write("pattern\tstatus\tsha256\tbytes\tt\n")
n_ok = 0
with open(a.out + ".tmp", "wb") as fo:
    for p in pats:
        t0 = time.time()
        try:
            r = E.task_p04_pipe(p, 10.0, 10.0, 2.0, 10.0)
        except Exception as e:
            r = {"status": "error:" + repr(e)[:80]}
        g = r.get("cert_gz") if r.get("status") == "kill" else None
        if g is not None:
            fo.write(g)
            n_ok += 1
        tsv.write("%s\t%s\t%s\t%s\t%.2f\n" % (p, r.get("status"), r.get("cert_sha256", "-"), r.get("cert_bytes", "-"), time.time() - t0))
        tsv.flush()
os.replace(a.out + ".tmp", a.out)
print("certificates written: %d of %d" % (n_ok, len(pats)))
