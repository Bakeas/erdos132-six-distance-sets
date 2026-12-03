# -*- coding: utf-8 -*-
"""
p07_make_testcerts.py  (Erdos #132, P07, SANDBOX ONLY)  --  make genuine test certificates with the ENGINE

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human.
Test-data harness for the T2 agreement test.  It calls the unchanged engine function
p06_engine.task_p06_method(pattern, method, cap, check=False) -- the function every P06/P06b
pipeline uses -- and writes each certificate text as one gzip member of a .jsonl.gz file (the
production layout), plus a TSV (pattern, method, status, sha256, steps, bytes).  It does not
judge anything.  The new checker p07_check2.py does not import this file or the engine.

    python p07_make_testcerts.py --engine-dir ../P06 --targets FILE --method M --out OUT.jsonl.gz [--cap S]
    (--targets: one pattern per line, optionally "pattern<TAB>method")
"""
import sys, os, time, json, argparse, gzip, hashlib
ap = argparse.ArgumentParser()
ap.add_argument("--engine-dir", required=True)
ap.add_argument("--targets", required=True)
ap.add_argument("--method", default=None)
ap.add_argument("--out", required=True)
ap.add_argument("--cap", type=float, default=60.0)
ap.add_argument("--part", default="0/1")
a = ap.parse_args()
sys.path.insert(0, os.path.abspath(a.engine_dir))
import p06_engine as E
E.C.set_memory_budget(3000.0, 1)
k, K = map(int, a.part.split("/"))
rows = []
for i, l in enumerate(open(a.targets)):
    l = l.strip()
    if not l or l.startswith("#"):
        continue
    f = l.split("\t")
    rows.append((f[0], f[1] if len(f) > 1 and f[1] not in ("", "-") else a.method))
rows = [r for j, r in enumerate(rows) if j % K == k]
tsv = open(a.out + ".tsv", "w")
tsv.write("pattern\tmethod\tstatus\tsha256\tsteps\tbytes\tt\tfactors\n")
n_ok = 0
with open(a.out + ".tmp", "wb") as fo:
    for p, m in rows:
        t0 = time.time()
        try:
            r = E.task_p06_method(p, m, a.cap, factors=None, check=False, keep_cert=True)
        except Exception as e:
            r = {"status": "error:" + repr(e)[:80]}
        st = r.get("status")
        g = r.get("cert_gz")
        if g is not None:
            fo.write(g); n_ok += 1
        tsv.write("%s\t%s\t%s\t%s\t%s\t%s\t%.2f\t%s\n" % (p, m, st, r.get("cert_sha256", "-"), r.get("cert_steps", "-"),
                  r.get("cert_bytes", "-"), time.time() - t0, json.dumps(r.get("factors"))))
        tsv.flush()
os.replace(a.out + ".tmp", a.out)
print("certificates written: %d of %d" % (n_ok, len(rows)))
