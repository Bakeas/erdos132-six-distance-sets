# -*- coding: utf-8 -*-
"""p07_make_cof.py (SANDBOX ONLY, P07 test data): level-5 "cof" (expanded) certificates made by the
UNCHANGED engine function p03_core.task_buch_cert(pattern, time_cap) -- called as a black box (I read
only its name and signature in the list of def lines of p03_core.py).  Writes one gzip member per
certificate text.  Usage: python p07_make_cof.py ENGINE_DIR KILLS5.txt OUT.jsonl.gz"""
import sys, os, json, gzip, io, hashlib
sys.path.insert(0, os.path.abspath(sys.argv[1]))
import p03_core as C
pats = [l.strip() for l in open(sys.argv[2]) if l.strip()]
n = 0
info = []
with open(sys.argv[3], "wb") as fo:
    for p in pats:
        r = C.task_buch_cert(p, time_cap=5.0)
        txt = None
        if isinstance(r, dict):
            for k in ("cert", "certificate", "cert_json", "cert_txt"):
                if r.get(k):
                    txt = r[k]
                    break
        if txt is None:
            info.append((p, "no-cert", str({k: (v if not isinstance(v, str) else v[:40]) for k, v in (r or {}).items()})[:200]))
            continue
        if not isinstance(txt, str):
            txt = json.dumps(txt, separators=(",", ":"))
        bio = io.BytesIO()
        with gzip.GzipFile(fileobj=bio, mode="wb", mtime=0) as g:
            g.write(txt.encode("ascii") + b"\n")
        fo.write(bio.getvalue())
        n += 1
print("written", n, "of", len(pats))
for x in info[:5]:
    print(x)
