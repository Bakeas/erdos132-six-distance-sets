# -*- coding: utf-8 -*-
"""
p07_check2.py   (Erdos #132, worker prompt P07, task T2)  --  a SECOND, independent certificate checker

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What it does (plain words)
--------------------------
Every kill of the project (P03 ... P06b) rests on a certificate: an explicit algebraic proof
that the equations of a colour pattern have no complex solution.  Until now one program
judged them all: p03_cert_check.py.  This is a second judge, written again from the
mathematics and from the certificate format only (the docstring of p03_cert_check.py, P04
report sections 3-4 and the genuine self-test certificates; NOT the function bodies of
p03_cert_check.py or p03_core.py, and no engine file).  It shares no code with them; the
only things in common are Python's json/gzip modules and the format itself.

The mathematics (SzO Prop. 12, d = 2, base point n-1):
  C[i][j] = d(i,n-1) + d(j,n-1) - d(i,j),  C[i][i] = 2 d(i,n-1)   (i, j = 0..n-2),
  d(i,j) = 1 for colour 0 and x_c for colour c >= 1 (variables x1..x_{k-1}, then u);
  generator ["M", R, S] = det C[R,S] (R, S increasing triples in 0..n-2);
  ["RAB"]  = 1 + u * prod_c x_c (x_c - 1) * prod_{c<e} (x_c - x_e)       (all colours),
  ["RABQ", F] = 1 + u * (product of the listed factors), factors ["x", i] = x_i,
             ["x1", i] = x_i - 1, ["xx", i, j] = x_i - x_j with i < j.  Each factor is nonzero at
             every planar realisation, so u = -1/Q makes the Rabinowitsch polynomial vanish there.
  At most ONE Rabinowitsch polynomial (two would share u and prove nothing).
  "chain": step t is ["L", B, [[ref, P], ...]] meaning  B * E_t = sum P * ref, ref = ["f", i]
           (generator i) or ["e", j] (an earlier step j < t); B a nonzero integer that must
           divide the sum exactly; the last E must be a nonzero constant.  Then 1 is in the
           ideal, and the system has no complex solution: the pattern is killed.
  "cof":   {"pattern", "D", "cof": [[generator, c], ...]} with  sum c * generator = D != 0.

Arithmetic: python-flint fmpz_mpoly (C library, exact integers), a different arithmetic from
the first checker's packed Python integers, so that a bug in one does not repeat in the other.
Limits (as documented for the first checker): <= 6 colours (characters 0..5), n >= 4,
pattern length C(n,2), exponents < 2^22 in chains and < 2^23 in expanded certificates.

Modes (Anaconda Prompt, env c7, in the P07 folder):
  python p07_check2.py --selftest       genuine certificates of every level + tampered versions (minutes)
  python p07_check2.py --pilot          re-check a seeded sample of files + all small sets, projection (about 15-30 min)
  python p07_check2.py --go             the full production re-check (ONLY after the orchestrator's GO)
  python p07_check2.py --go --design B  the smaller design (sample of level 6 + everything else)
  python p07_check2.py --status         progress from the files on disk (read-only)
  python p07_check2.py --file F.jsonl.gz    check one certificate file and print one line per certificate
Options: --workers N (default 6), --seed S.
Outputs in P07\\check2\\ (or check2_pilot\\): journal.jsonl, verdicts\\*.tsv, check2_summary.json,
recomputed lists, p07_check2.log.  Last line: RESULT: PASS / RESULT: FAIL <reason>.
"""

import sys, os, json, time, argparse, hashlib, random, subprocess, glob, itertools, gzip, zlib
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)          # certificates contain integers with far more than 4,300 digits

MAX_COLOURS = 6
EXP_LIMIT_CHAIN = 1 << 22
EXP_LIMIT_COF = 1 << 23


class Reject(Exception):
    pass


# ============================================================================== the checker
def _n_from_len(L):
    n = 2
    while comb(n, 2) < L:
        n += 1
    if comb(n, 2) != L or n < 4:
        raise Reject("bad pattern length %d" % L)
    return n


def _pattern(p):
    if not isinstance(p, str) or not p or any(c not in "012345" for c in p):
        raise Reject("bad pattern string")
    n = _n_from_len(len(p))
    k = max(int(c) for c in p) + 1
    if set(p) != set(str(c) for c in range(k)):
        raise Reject("bad pattern string (colours are not 0..k-1)")
    return n, k


def _eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


class System(object):
    """The generators of one pattern, rebuilt here (python-flint polynomials)."""

    def __init__(self, p):
        import flint
        self.flint = flint
        self.p = p
        self.n, self.k = _pattern(p)
        self.nv = self.k                       # x1..x_{k-1}, u
        names = tuple("x%d" % c for c in range(1, self.k)) + ("u",)
        self.ctx = flint.fmpz_mpoly_ctx.get(names, "lex")
        g = self.ctx.gens()
        self.x = {c: g[c - 1] for c in range(1, self.k)}
        self.u = g[self.k - 1]
        self.one = self.ctx.from_dict({(0,) * self.nv: 1})
        self.d = [self.one] + [self.x[c] for c in range(1, self.k)]
        self._C = None
        self._cache = {}

    def C(self):
        if self._C is None:
            b = self.n - 1
            dd = lambda i, j: self.d[int(self.p[_eidx(i, j)])]
            self._C = [[(2 * dd(i, b) if i == j else dd(i, b) + dd(j, b) - dd(i, j)) for j in range(b)] for i in range(b)]
        return self._C

    def minor(self, R, S):
        for T in (R, S):
            if (not isinstance(T, list) or len(T) != 3 or any(type(t) is not int for t in T)
                    or not (0 <= T[0] < T[1] < T[2] <= self.n - 2)):
                raise Reject("bad minor index set %s" % (T,))
        key = (tuple(R), tuple(S))
        if key not in self._cache:
            C = self.C()
            A = [[C[r][s] for s in S] for r in R]
            self._cache[key] = (A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1])
                                - A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0])
                                + A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0]))
        return self._cache[key]

    def factor(self, f):
        if not isinstance(f, list) or not f or f[0] not in ("x", "x1", "xx"):
            raise Reject("unknown Rabinowitsch factor %s" % (f,))
        ok_i = lambda i: type(i) is int and 1 <= i <= self.k - 1
        if f[0] in ("x", "x1"):
            if len(f) != 2 or not ok_i(f[1]):
                raise Reject("bad Rabinowitsch factor %s" % (f,))
            return self.x[f[1]] if f[0] == "x" else self.x[f[1]] - 1
        if len(f) != 3 or not ok_i(f[1]) or not ok_i(f[2]) or not f[1] < f[2]:
            raise Reject("factor %s is not allowed (x_i - x_j needs i < j)" % (f,))
        return self.x[f[1]] - self.x[f[2]]

    def generator(self, g, state):
        if not isinstance(g, list) or not g:
            raise Reject("bad generator %s" % (g,))
        if g[0] == "M":
            if len(g) != 3:
                raise Reject("bad minor generator")
            return self.minor(g[1], g[2])
        if g[0] in ("RAB", "RABQ"):
            state["rab"] = state.get("rab", 0) + 1
            if state["rab"] > 1:
                raise Reject("more than one Rabinowitsch polynomial")
            Q = self.one
            if g[0] == "RAB":
                if len(g) != 1:
                    raise Reject("bad RAB generator")
                for c in range(1, self.k):
                    Q = Q * self.x[c] * (self.x[c] - 1)
                for c in range(1, self.k):
                    for e in range(c + 1, self.k):
                        Q = Q * (self.x[c] - self.x[e])
            else:
                if len(g) != 2 or not isinstance(g[1], list):
                    raise Reject("bad RABQ generator")
                for f in g[1]:
                    Q = Q * self.factor(f)
            return 1 + self.u * Q
        raise Reject("unknown generator kind %r" % (g[0],))

    def poly(self, terms, limit):
        if not isinstance(terms, list):
            raise Reject("bad polynomial")
        dct = {}
        for t in terms:
            if not isinstance(t, list) or len(t) != 2 or not isinstance(t[0], list) or not isinstance(t[1], str):
                raise Reject("bad term")
            e = t[0]
            if len(e) != self.nv or any(type(a) is not int or a < 0 or a >= limit for a in e):
                raise Reject("bad exponent vector %s" % (e,))
            try:
                c = int(t[1])
            except ValueError:
                raise Reject("bad coefficient")
            e = tuple(e)
            if e in dct:
                raise Reject("repeated monomial in a polynomial")
            if c:
                dct[e] = c
        return self.ctx.from_dict(dct)


def verify_obj(o):
    """Returns (True, message) or raises Reject."""
    if not isinstance(o, dict):
        raise Reject("not a JSON object")
    p = o.get("pattern")
    S = System(p)
    # other keys are metadata and are ignored (as by the first checker; agreement test)
    if o.get("format") == "chain":
        gens, steps = o.get("gens"), o.get("steps")
        if not isinstance(gens, list) or not isinstance(steps, list) or not steps:
            raise Reject("chain without generators or steps")
        st = {}
        G = [S.generator(g, st) for g in gens]
        E = []
        for t, s in enumerate(steps):
            if not isinstance(s, list) or len(s) != 3 or s[0] != "L" or not isinstance(s[1], str) or not isinstance(s[2], list):
                raise Reject("bad step %d" % t)
            try:
                B = int(s[1])
            except ValueError:
                raise Reject("bad divisor in step %d" % t)
            if B == 0:
                raise Reject("B = 0 in step %d" % t)
            acc = S.ctx.from_dict({})
            for term in s[2]:
                if not isinstance(term, list) or len(term) != 2 or not isinstance(term[0], list) or len(term[0]) != 2:
                    raise Reject("bad term in step %d" % t)
                kind, i = term[0]
                if type(i) is not int:
                    raise Reject("bad reference in step %d" % t)
                if kind == "f" and 0 <= i < len(G):
                    ref = G[i]
                elif kind == "e" and 0 <= i < t:
                    ref = E[i]
                else:
                    raise Reject("bad reference %s in step %d" % (term[0], t))
                acc += S.poly(term[1], EXP_LIMIT_CHAIN) * ref
            if not acc.is_zero() and int(acc.content()) % B != 0:
                raise Reject("inexact division in step %d" % t)
            E.append(acc / B if not acc.is_zero() else acc)
        last = E[-1]
        if last.is_zero() or not last.is_constant():
            raise Reject("the last step is not a nonzero constant")
        return True, "chain of %d steps ends in the nonzero constant %s" % (len(steps), str(last)[:30])
    if "cof" in o and "D" in o and o.get("format", "cof") == "cof":
        try:
            D = int(o["D"])
        except (ValueError, TypeError):
            raise Reject("bad D")
        if D == 0:
            raise Reject("D = 0")
        if not isinstance(o["cof"], list) or not o["cof"]:
            raise Reject("no cofactors")
        st = {}
        acc = S.ctx.from_dict({})
        for ent in o["cof"]:
            if not isinstance(ent, list) or len(ent) != 2:
                raise Reject("bad cofactor entry")
            acc += S.poly(ent[1], EXP_LIMIT_COF) * S.generator(ent[0], st)
        if acc != S.ctx.from_dict({(0,) * S.nv: D}):
            raise Reject("sum c_k f_k is not the constant D")
        return True, "expanded certificate: sum c_k f_k = %s" % str(D)[:30]
    raise Reject("unknown certificate format")


def verify_text(txt):
    """(ok, message, pattern) for one certificate text."""
    try:
        o = json.loads(txt)
    except Exception:
        return False, "not valid JSON", None
    p = o.get("pattern") if isinstance(o, dict) else None
    try:
        ok, msg = verify_obj(o)
        return ok, msg, p
    except Reject as e:
        return False, str(e), p
    except Exception as e:                      # anything unexpected is a rejection, never an acceptance
        return False, "error: %r" % (e,), p


# ============================================================================== certificate files
def gz_member_bytes(path, chunk=1 << 20):
    """Yield the decompressed bytes of each gzip member of a file, streaming: the file is read in
    1 MB chunks, so the cost is linear in the file size (no copy of the rest of the file per
    member).  A file that ends inside a member raises ValueError (a damaged or cut-off file)."""
    with open(path, "rb") as f:
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        parts, pending, started = [], b"", False
        while True:
            data = pending or f.read(chunk)
            pending = b""
            if not data:
                break
            started = True
            parts.append(d.decompress(data))
            if d.eof:
                parts.append(d.flush())
                yield b"".join(parts)
                parts, started = [], False
                pending = d.unused_data
                d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        if started:
            raise ValueError("%s ends inside a gzip member (damaged or cut off)" % path)


def iter_texts(path):
    """Yield every certificate text of a file: .json (one), .json.gz (one, gzip), .jsonl.gz (gzip
    members, one or more lines each), .jsonl (lines)."""
    if path.endswith(".gz"):
        for out in gz_member_bytes(path):
            for line in out.decode("ascii").split("\n"):
                if line.strip():
                    yield line.strip()
    else:
        txt = open(path, "rb").read().decode("ascii")
        for line in txt.split("\n"):
            if line.strip():
                yield line.strip()


def check_file(path):
    """Worker task: verify every certificate in one file.  Returns a list of
    (pattern, ok, message, sha256 of the text, seconds, bytes)."""
    out = []
    try:
        for txt in iter_texts(path):
            t0 = time.process_time()
            ok, msg, p = verify_text(txt)
            out.append((p, ok, msg, hashlib.sha256(txt.encode("ascii")).hexdigest(), time.process_time() - t0, len(txt)))
    except Exception as e:                       # a damaged file is a rejection, never a crash or an acceptance
        out.append(("-", False, "file unreadable after %d certificates: %r" % (len(out), e), "-", 0.0, 0))
    return out


# ============================================================================== self-test (tampered certificates)
def _clone(o):
    return json.loads(json.dumps(o))


def tamper_battery(o, control=None):
    """Tampered versions of a genuine certificate object o; each must be rejected."""
    T = []
    p = o["pattern"]
    n, k = _pattern(p)
    if o.get("format") == "chain":
        st = o["steps"]
        mid = len(st) // 2

        def first_coeff_step(o2, start):
            for t in range(start, len(o2["steps"])):
                for term in o2["steps"][t][2]:
                    for tt in term[1]:
                        return t, tt
            return None, None
        a = _clone(o); t, tt = first_coeff_step(a, mid)
        if tt is not None:
            tt[1] = str(int(tt[1]) + 1); T.append(("one coefficient in a middle step changed", a))
        a = _clone(o); a["steps"][mid][1] = str(int(a["steps"][mid][1]) * 3 + 1); T.append(("divisor of a middle step changed", a))
        a = _clone(o); a["steps"][-1][1] = "0"; T.append(("divisor 0 in the last step", a))
        a = _clone(o); a["gens"].append(["RABQ", [["x", 1]]]); a["gens"].append(["RAB"]); T.append(("a second Rabinowitsch polynomial", a))
        if k >= 3:
            a = _clone(o)
            rq = [g for g in a["gens"] if g[0] in ("RAB", "RABQ")]
            if rq and rq[0][0] == "RABQ":
                rq[0][1] = rq[0][1] + [["xx", 2, 1]]
            else:
                a["gens"] = [g for g in a["gens"] if g[0] not in ("RAB", "RABQ")] + [["RABQ", [["xx", 2, 1]]]]
            T.append(("Rabinowitsch factor x2 - x1 (not allowed)", a))
        a = _clone(o)
        for t in range(1, len(a["steps"])):
            if any(term[0][0] == "e" for term in a["steps"][t][2]):
                for term in a["steps"][t][2]:
                    if term[0][0] == "e":
                        term[0][1] = t
                        break
                break
        T.append(("a step refers to itself", a))
        a = _clone(o)
        for g in a["gens"]:
            if g[0] == "M":
                g[2] = [g[2][0], g[2][1], n - 1]; break
        T.append(("minor column index n-1 (outside the matrix)", a))
        a = _clone(o)
        for g in a["gens"]:
            if g[0] == "M":
                g[1] = [g[1][0], g[1][1], n - 1]; break
        T.append(("minor row index n-1 (outside the matrix)", a))
        a = _clone(o); a["pattern"] = p[:-1] + "6"; T.append(("a colour that does not exist (character 6)", a))
        a = _clone(o); a["pattern"] = p.replace("1", "7", 1); T.append(("a colour that does not exist (first 1 -> 7, as in P06b)", a))
        a = _clone(o); a["pattern"] = p[:comb(n - 1, 2)]; T.append(("the certificate for its own first n-1 points", a))
        if len(st) > 3:
            a = _clone(o); a["steps"] = a["steps"][:-3]; T.append(("the last 3 steps removed", a))
        a = _clone(o); a["gens"] = list(reversed(a["gens"])); T.append(("the generators reordered", a))
        a = _clone(o)
        for t in range(len(a["steps"])):
            if a["steps"][t][2] and a["steps"][t][2][0][1]:
                a["steps"][t][2][0][1][0][0][0] = EXP_LIMIT_CHAIN; break
        T.append(("an exponent 2^22", a))
        a = _clone(o); a["steps"][0][2][0][1][0][0] = a["steps"][0][2][0][1][0][0] + [0]; T.append(("an exponent vector of the wrong length", a))
        a = _clone(o); a["steps"] = []; T.append(("no steps", a))
        if control is not None:
            a = _clone(o); a["pattern"] = control; T.append(("the same certificate for a planar control %s..." % control[:16], a))
    else:
        a = _clone(o); a["D"] = str(int(a["D"]) + 1); T.append(("D changed", a))
        a = _clone(o); a["D"] = "0"; T.append(("D = 0", a))
        a = _clone(o); a["cof"][0][1][0][1] = str(int(a["cof"][0][1][0][1]) + 1); T.append(("a coefficient changed", a))
        a = _clone(o); a["cof"] = a["cof"][1:]; T.append(("a generator removed", a))
        a = _clone(o); a["cof"].append([["RABQ", [["x", 1]]], [[[0] * k, "0"]]]); a["cof"].append([["RAB"], [[[0] * k, "0"]]])
        T.append(("two Rabinowitsch polynomials", a))
        if k >= 3:
            a = _clone(o); a["cof"].append([["RABQ", [["xx", 2, 1]]], [[[0] * k, "0"]]]); T.append(("inadmissible factor x2 - x1", a))
        a = _clone(o)
        for ent in a["cof"]:
            if ent[0][0] == "M":
                ent[0][2] = [ent[0][2][0], ent[0][2][1], n - 1]; break
        T.append(("minor index outside the matrix", a))
        if control is not None:
            a = _clone(o); a["pattern"] = control; T.append(("the same certificate for a planar control", a))
    return T


# ============================================================================== production
LOG = None


def log(s=""):
    print(s)
    sys.stdout.flush()


def P(*a):
    return os.path.normpath(os.path.join(HERE, *a))


def sha_text_lf(path):
    raw = open(path, "rb").read()
    if path.endswith(".gz"):
        raw = gzip.decompress(raw)
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def read_list(path):
    raw = open(path, "rb").read()
    if path.endswith(".gz"):
        raw = gzip.decompress(raw)
    # first token only: controls6.txt has "pattern  description" lines (fix by the orchestrator, 2 Dec 2026)
    return [l.split()[0] for l in raw.decode("ascii").replace("\r\n", "\n").split("\n") if l.strip() and not l.startswith("#")]


def list_hash(lines):
    return hashlib.sha256("".join(l + "\n" for l in lines).encode("ascii")).hexdigest()


def sources(level_filter=None):
    """All certificate sources of the project (paths relative to P07), with their level and their
    RUN.  A run is one production or recertification run; kills are collected per run, so that a
    pattern killed both in the level-7 pilot and in the full level-7 run is not a 'duplicate'."""
    S = []

    def add(level, run, origin, pattern_glob, kind="files"):
        for f in sorted(glob.glob(P(pattern_glob))):
            S.append({"level": level, "run": run, "origin": origin, "path": f, "kind": kind})
    add(5, "P03", "P03 level-5 expanded (cof)", os.path.join("..", "P03", "certs_n5.jsonl.gz"))
    add(6, "P04", "P04 full run", os.path.join("..", "P04", "certs6", "*.jsonl.gz"))
    add(6, "P04", "P04 full run (recipes)", os.path.join("..", "P04", "recipes6.jsonl"), "recipes-p04")
    add(6, "P05recert6", "P05 recert6", os.path.join("..", "P05", "recert6", "certs", "*.json.gz"))
    add(6, "P06recert6b", "P06 recert6b", os.path.join("..", "P06", "recert6b", "certs", "*.json.gz"))
    add(7, "P06pilot7", "P06 pilot7", os.path.join("..", "P06", "pilot7", "certs7", "*.jsonl.gz"))
    add(7, "P06pilot7", "P06 pilot7 (recipes)", os.path.join("..", "P06", "pilot7", "recipes7.jsonl"), "recipes-p06")
    add(7, "P06full7", "P06 full run", os.path.join("..", "P06", "certs7", "*.jsonl.gz"))
    add(7, "P06full7", "P06 full run (recipes)", os.path.join("..", "P06", "recipes7.jsonl"), "recipes-p06")
    add(7, "P06recert7", "P06 recert7", os.path.join("..", "P06", "recert7", "certs", "*.json.gz"))
    for n in range(8, 15):
        for sub in ("rank%d" % n, "pilot%d" % n):
            add(n, "P06b%s" % sub, "P06b %s" % sub, os.path.join("..", "P06b", sub, "certs%d" % n, "*.jsonl.gz"))
            add(n, "P06b%s" % sub, "P06b %s (recipes)" % sub, os.path.join("..", "P06b", sub, "recipes%d.jsonl" % n), "recipes-p06b")
        add(n, "P06brecert%d" % n, "P06b recert%d" % n, os.path.join("..", "P06b", "recert%d" % n, "certs", "*.json.gz"))
    return [s for s in S if level_filter is None or s["level"] in level_filter]


def regenerate(src, outdir, workers):
    """Recipes: the certificate texts are made again by the ORIGINAL regeneration program of that
    run (engine code) in separate processes; this program only judges the texts."""
    recipes = [json.loads(l) for l in open(src["path"], encoding="ascii") if l.strip()]
    if not recipes:
        return []
    prog = {"recipes-p04": P("..", "P04", "p04_regen6.py"), "recipes-p06": P("..", "P06", "p06_regen7.py"),
            "recipes-p06b": P("..", "P06b", "p06b_regenn.py")}[src["kind"]]
    tag = hashlib.sha256(src["path"].encode()).hexdigest()[:10]
    batches = [recipes[i::max(1, workers)] for i in range(max(1, workers))]
    procs, outs = [], []
    for bi, b in enumerate(batches):
        if not b:
            continue
        inp = os.path.join(outdir, "regen_%s_%d.jsonl" % (tag, bi))
        out = os.path.join(outdir, "regen_%s_%d.jsonl.gz" % (tag, bi))
        outs.append((out, b))
        if os.path.exists(out) and os.path.exists(out + ".status.json"):
            continue
        open(inp, "w", encoding="ascii").write("".join(json.dumps(r, sort_keys=True) + "\n" for r in b))
        cmd = [sys.executable, prog, "--in", inp, "--out", out, "--log", out + ".log"]
        if "p04" not in src["kind"]:
            cmd += ["--ram-mb", "1500"]
        procs.append(subprocess.Popen(cmd, cwd=os.path.dirname(prog), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT))
    for pr in procs:
        pr.wait()
    res = []
    for out, b in outs:
        want = {r["pattern"]: r.get("cert_sha256") for r in b}
        got = check_file(out) if os.path.exists(out) else []
        for (p, ok, msg, sha, t, nb) in got:
            res.append((p, ok and want.get(p) == sha, msg if want.get(p) == sha else (msg + "; SHA-256 differs from the recipe"), sha, t, nb))
        for p in set(want) - set(x[0] for x in got):
            res.append((p, False, "recipe did not regenerate", "-", 0.0, 0))
    return res


def run_production(args):
    out = P("check2_pilot" if args.pilot else "check2")
    os.makedirs(os.path.join(out, "verdicts"), exist_ok=True)
    jpath = os.path.join(out, "journal.jsonl")
    done = {}
    if os.path.exists(jpath):
        for line in open(jpath, encoding="ascii"):
            try:
                r = json.loads(line)
                done[r["path"]] = r
            except ValueError:
                pass                                     # a half-written last line
    srcs = sources()
    files = [s for s in srcs if s["kind"] == "files"]
    recs = [s for s in srcs if s["kind"].startswith("recipes")]
    if args.pilot or args.design == "B":
        rng = random.Random(args.seed)
        l6 = [s for s in files if s["origin"] == "P04 full run"]
        nfile = 8 if args.pilot else args.sample_files
        keep = set(id(s) for s in rng.sample(l6, min(nfile, len(l6))))
        files = [s for s in files if s["origin"] != "P04 full run" or id(s) in keep]
        if args.pilot:
            files = [s for s in files if s["origin"] not in ("P06 full run",)] + \
                    rng.sample([s for s in srcs if s["origin"] == "P06 full run"], min(4, sum(1 for s in srcs if s["origin"] == "P06 full run")))
            recs = [s for s in recs if "recipes6" not in s["path"]]
    log("certificate files to check: %d (%d already done); recipe files: %d" % (len(files), sum(1 for s in files if s["path"] in done), len(recs)))
    by = {}
    for s in files:
        by.setdefault(s["origin"], []).append(s)
    for o, L in by.items():
        log("  %-28s %5d files  %8.2f GB" % (o, len(L), sum(os.path.getsize(s["path"]) for s in L) / 1e9))
    todo = [s for s in files if not (s["path"] in done and done[s["path"]].get("size") == os.path.getsize(s["path"])
                                     and done[s["path"]].get("mtime") == int(os.path.getmtime(s["path"])))]
    todo.sort(key=lambda s: -os.path.getsize(s["path"]))          # big files first: better load balance
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    t0 = time.time()
    cpu = 0.0
    with ctx.Pool(args.workers, initializer=_low) as pool:
        jf = open(jpath, "a", encoding="ascii")
        it = pool.imap_unordered(_task, [s["path"] for s in todo], chunksize=1)
        last = time.time()
        for i, (path, res) in enumerate(it):
            vf = os.path.join(out, "verdicts", hashlib.sha256(os.path.relpath(path, HERE).encode()).hexdigest()[:16] + ".tsv")
            with open(vf, "w", encoding="ascii", newline="\n") as f:
                for r in res:
                    f.write("%s\t%s\t%s\t%s\t%.3f\t%d\n" % (r[0], "OK" if r[1] else "REJECTED", r[2].replace("\t", " ")[:150], r[3], r[4], r[5]))
            rec = {"path": path, "size": os.path.getsize(path), "mtime": int(os.path.getmtime(path)), "verdicts": vf,
                   "n": len(res), "ok": sum(1 for r in res if r[1]), "cpu": sum(r[4] for r in res), "bytes": sum(r[5] for r in res)}
            jf.write(json.dumps(rec) + "\n")
            jf.flush()
            done[path] = rec
            cpu += rec["cpu"]
            if time.time() - last > 120:
                last = time.time()
                el = time.time() - t0
                log("  [%s] %d / %d files, %.1f%%, elapsed %s, ETA %s" % (time.strftime("%H:%M"), i + 1, len(todo), 100.0 * (i + 1) / len(todo),
                                                                           _fmt(el), _fmt(el / (i + 1) * (len(todo) - i - 1))))
    # recipes
    rec_res = {}
    for s in recs:
        log("  regenerating %s (%s) in separate engine processes ..." % (os.path.relpath(s["path"], HERE), s["origin"]))
        rec_res[s["path"]] = regenerate(s, out, args.workers)
    return out, files, recs, done, rec_res, time.time() - t0


def _low():
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
        else:
            os.nice(10)
    except Exception:
        pass


def _task(path):
    return path, check_file(path)


def _fmt(s):
    return "%.0f s" % s if s < 120 else ("%.1f min" % (s / 60) if s < 7200 else "%.2f h" % (s / 3600))


def summarise(args, out, files, recs, done, rec_res, wall):
    fails = []
    kills = {}                      # run -> {pattern: origin}
    rejected = []
    dup = []
    stats = {}
    for s in files:
        r = done.get(s["path"])
        if r is None:
            fails.append("not checked: %s" % s["path"])
            continue
        st = stats.setdefault(s["origin"], {"files": 0, "certs": 0, "ok": 0, "cpu": 0.0, "bytes": 0})
        st["files"] += 1
        st["certs"] += r["n"]
        st["ok"] += r["ok"]
        st["cpu"] += r["cpu"]
        st["bytes"] += r["bytes"]
        for line in open(r["verdicts"], encoding="ascii"):
            f = line.rstrip("\n").split("\t")
            if f[1] != "OK":
                rejected.append((s["origin"], f[0], f[2]))
                continue
            K = kills.setdefault(s["run"], {})
            if f[0] in K:
                dup.append((f[0], K[f[0]], s["origin"]))
            K[f[0]] = s["origin"]
    for s in recs:
        st = stats.setdefault(s["origin"], {"files": 0, "certs": 0, "ok": 0, "cpu": 0.0, "bytes": 0})
        for (p, ok, msg, sha, t, nb) in rec_res.get(s["path"], []):
            st["certs"] += 1
            st["ok"] += bool(ok)
            st["cpu"] += t
            st["bytes"] += nb
            if not ok:
                rejected.append((s["origin"], p, msg))
            else:
                K = kills.setdefault(s["run"], {})
                if p in K:
                    dup.append((p, K[p], s["origin"]))
                K[p] = s["origin"]
    log("\nPER SOURCE (certificates accepted / checked, CPU seconds, text GB)")
    for o, st in stats.items():
        log("  %-28s %8d / %-8d  %10.0f s  %7.2f GB" % (o, st["ok"], st["certs"], st["cpu"], st["bytes"] / 1e9))
    log("PER RUN (verified kills): " + ", ".join("%s %d" % (r, len(K)) for r, K in sorted(kills.items())))
    return kills, rejected, dup, stats, fails


def compare_lists(args, kills, chk, full):
    """Recompute the kill lists and the kept lists from scratch and compare them with the accepted
    hashes.  kills: run -> {pattern: origin}."""
    import p07_util as U
    res = {}
    get = lambda run: sorted(kills.get(run, {}))
    if "P03" in kills:
        # P03's certs_n5.jsonl.gz holds the certificates of levels 4 AND 5 (1 + 271 = 272; P03 report).
        # Split by pattern length (C(4,2) = 6, C(5,2) = 10).  Fix by the orchestrator, 3 Dec 2026.
        allk = get("P03")
        k4 = [p for p in allk if len(p) == 6]
        k5 = [p for p in allk if len(p) == 10]
        chk(len(k4) + len(k5) == len(allk), "P03 certificates: %d at level 4 + %d at level 5 = %d (no other sizes)"
            % (len(k4), len(k5), len(allk)))
        log("\nLEVEL 4 (P03): %d verified kills, list hash %s" % (len(k4), list_hash(k4)))
        res["kills4"] = {"n": len(k4), "sha": list_hash(k4)}
        l4 = P("..", "P03", "L4.txt")
        if os.path.exists(l4):
            L4 = read_list(l4)
            chk(len(L4) == U.SZO_UPTO5[4] and not (set(L4) & set(k4)) and len(L4) + len(k4) == U.SZO_CGM[4],
                "level 4: %d verified kills + |L4| = %d = 25 (SzO #CGM), L4 = 24 (SzO up to (5)), disjoint"
                % (len(k4), len(L4) + len(k4)))
        else:
            chk(len(k4) == U.SZO_CGM[4] - U.SZO_UPTO5[4],
                "level 4: %d verified kill(s) = 25 - 24 (SzO); L4.txt not present, so only the count is compared" % len(k4))
        log("LEVEL 5 (P03 expanded certificates): %d verified kills, list hash %s" % (len(k5), list_hash(k5)))
        res["kills5"] = {"n": len(k5), "sha": list_hash(k5)}
        l5 = P("..", "P03", "L5.txt")
        if os.path.exists(l5):
            L5 = read_list(l5)
            chk(len(L5) == U.SZO_UPTO5[5] and not (set(L5) & set(k5)) and len(L5) + len(k5) == U.SZO_CGM[5],
                "level 5: %d verified kills + |L5| = %d = 1,193 (SzO #CGM), L5 = 922 (SzO up to (5)), disjoint"
                % (len(k5), len(L5) + len(k5)))
    if full is None:
        log("\n(pilot: the lists are recomputed only by --go)")
        return res
    full6 = full == "A"
    # ---------- level 6
    p04, p05, p06 = get("P04"), get("P05recert6"), get("P06recert6b")
    ka = list_hash(p05)
    chk(U.short_ok("kills6_add", ka) and len(p05) == U.COUNTS["kills6_add"],
        "level 6, P05 recert6: %d verified kills, list hash %s = cac7ac28...be10 (prompt)" % (len(p05), ka))
    chk(p06 == [U.HARD6_PATTERN], "level 6, P06 recert6b: verified kills %s = [001023145143223] (prompt)" % p06)
    if not full6:
        log("design B: level 6 of P04 was checked on a seeded sample only; L6_v3 is not recomputed (see the report)")
    else:
        res.update(_level6(p04, p05, p06, chk, U))
    res.update(_level7(kills, get, chk, U))
    return res


def _level6(p04, p05, p06, chk, U):
    res = {}
    k6path = P("..", "P04", "kills6.txt.gz")
    S6 = json.load(open(P("..", "P04", "summary6.json"), encoding="ascii"))
    k6_acc = sha_text_lf(k6path)
    chk(list_hash(p04) == list_hash(read_list(k6path)), "level 6, P04: %d verified kills = ..\\P04\\kills6.txt.gz (content %s...; %d)"
        % (len(p04), k6_acc[:12], len(read_list(k6path))))
    chk(len(p04) == U.COUNTS["certs6"], "level 6, P04: %d verified kills = 516,925 (prompt)" % len(p04))
    chk(not (set(p04) & set(p05)) and not (set(p04 + p05) & set(p06)), "level 6: the three runs killed disjoint sets of patterns")
    c6 = read_list(P("..", "P03", "C6.txt.gz"))
    chk(len(c6) == U.COUNTS["C6"] and sha_text_lf(P("..", "P03", "C6.txt.gz")) == S6.get("c6_content_sha256"),
        "C6: %d patterns (= SzO #CGM 537,230), content hash = ..\\P04\\summary6.json" % len(c6))
    setk = set(p04) | set(p05) | set(p06)
    chk(setk <= set(c6), "every level-6 kill is a pattern of C6")
    L6v3 = [p for p in c6 if p not in setk]
    h = list_hash(L6v3)
    acc = P("..", "P06", "recert6b", "L6_v3.txt")
    chk(U.short_ok("L6_v3", h) and len(L6v3) == U.COUNTS["L6_v3"] and (not os.path.exists(acc) or sha_text_lf(acc) == h),
        "L6_v3 recomputed from scratch = C6 minus all %d verified level-6 kills: %d patterns, %s (= 171fd4dc...9b67, = ..\\P06\\recert6b\\L6_v3.txt)"
        % (len(setk), len(L6v3), h))
    res["L6_v3"] = {"n": len(L6v3), "sha": h}
    return res


def _level7(kills, get, chk, U):
    res = {}
    # ---------- level 7
    full7, rec7, pil7 = get("P06full7"), get("P06recert7"), get("P06pilot7")
    hk = list_hash(full7)
    chk(hk == U.KILLS7_SHA and len(full7) == U.COUNTS["kills7"], "level 7, full run: %d verified kills, list hash %s = 6824f0e7...b0fe (prompt)" % (len(full7), hk))
    chk(not rec7, "level 7, recert7: %d verified kills (the accepted result: none)" % len(rec7))
    c7 = read_list(P("..", "P06", "gen7", "C7.txt.gz"))
    chk(len(c7) == U.COUNTS["C7"], "C7: %d patterns (= SzO #CGM 14,732)" % len(c7))
    k7 = set(full7) | set(rec7)
    chk(k7 <= set(c7), "every level-7 kill is a pattern of C7")
    L7v2 = [p for p in c7 if p not in k7]
    h7 = list_hash(L7v2)
    chk(h7 == U.L7_SHA and len(L7v2) == U.COUNTS["L7"], "L7_v2 recomputed from scratch = C7 minus %d verified kills: %d patterns, %s = 89b0f642...a7d8 (prompt)"
        % (len(k7), len(L7v2), h7))
    res["L7_v2"] = {"n": len(L7v2), "sha": h7}
    if pil7:
        pk = P("..", "P06", "pilot7", "kills7.txt.gz")
        if os.path.exists(pk):
            chk(list_hash(pil7) == list_hash(read_list(pk)), "level-7 pilot: %d verified kills = ..\\P06\\pilot7\\kills7.txt.gz" % len(pil7))
        chk(set(pil7) <= set(full7), "every pilot-7 kill is also a full-run kill")
    for run, K in sorted(kills.items()):
        lev = 8 if run.startswith("P06b") else 0
        if lev and K:
            chk(False, "%s: %d verified kills (none were expected; the chain recorded 0 at levels >= 8)" % (run, len(K)))
    # controls never killed
    allk = set()
    for K in kills.values():
        allk |= set(K)
    for n, f in ((6, P("..", "P03", "controls6.txt")), (7, P("..", "P05", "controls7.txt"))):
        if os.path.exists(f):
            ctl = set(read_list(f))
            chk(not (ctl & allk), "no level-%d control (%d) has a verified certificate" % (n, len(ctl)))
    return res


def selftest(args, chk):
    """Genuine certificates of every level and format, and their tampered versions."""
    fixtures = []
    for f in [P("..", "P05", "selftest_cert6.json"), P("..", "P06", "selftest_cert7.json")] + \
             [P("..", "P06b", "selftest_cert%d.json" % n) for n in range(8, 15)]:
        if os.path.exists(f):
            fixtures.append((os.path.relpath(f, HERE), open(f, encoding="ascii").read()))
    extra = P("selftest_cof5.json")
    if os.path.exists(extra):
        fixtures.append((os.path.relpath(extra, HERE), open(extra, encoding="ascii").read()))
    extra = P("selftest_rab6.json.gz")
    if os.path.exists(extra):
        fixtures.append((os.path.relpath(extra, HERE), gzip.decompress(open(extra, "rb").read()).decode("ascii")))
    ctl = {}
    for n, f in ((5, None), (6, P("..", "P03", "controls6.txt")), (7, P("..", "P05", "controls7.txt"))):
        if f and os.path.exists(f):
            ctl[n] = read_list(f)
    for n in range(8, 14):
        f = P("..", "P06b", "controls%d.txt" % n)
        if os.path.exists(f):
            ctl[n] = read_list(f)
    nt = 0
    for name, txt in fixtures:
        o = json.loads(txt)
        ok, msg, p = verify_text(txt)
        chk(ok, "genuine %s (%s, %d points): accepted (%s)" % (name, "chain" if o.get("format") == "chain" else "cof", _n_from_len(len(p)), msg[:60]))
        n, k = _pattern(p)
        control = next((c for c in ctl.get(n, []) if max(int(x) for x in c) + 1 == k), None)
        for what, a in tamper_battery(o, control):
            okt, mt, _ = verify_text(json.dumps(a))
            nt += 1
            chk(not okt, "  tampered (%s): rejected (%s)" % (what, mt[:70]))
    return nt


def main():
    ap = argparse.ArgumentParser(description="P07 T2: the second, independent certificate checker")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--design", default="A", choices=("A", "B"))
    ap.add_argument("--sample-files", type=int, default=45, help="design B: level-6 files in the seeded sample (about 450 certificates each)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--file", default=None)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=20261201)
    args = ap.parse_args()
    sys.path.insert(0, HERE)
    import p07_util as U
    if args.file:
        for r in check_file(args.file):
            print("%s  %-8s %8.2f s  %s" % (r[0], "OK" if r[1] else "REJECTED", r[4], r[2]))
        return 0
    if args.status:
        for d in ("check2_pilot", "check2"):
            jp = P(d, "journal.jsonl")
            if os.path.exists(jp):
                L = [json.loads(l) for l in open(jp, encoding="ascii") if l.strip().endswith("}")]
                print("%s: %d files done, %d certificates, %d accepted, CPU %.0f s" % (d, len(L), sum(r["n"] for r in L), sum(r["ok"] for r in L), sum(r["cpu"] for r in L)))
        return 0
    mode = "selftest" if args.selftest else ("pilot" if args.pilot else ("go" if args.go else None))
    if mode is None:
        ap.print_help()
        print("\nNothing started: give --selftest, --pilot or --go (after GO).")
        return 0
    outdir = P("check2_selftest" if mode == "selftest" else ("check2_pilot" if mode == "pilot" else "check2"))
    os.makedirs(outdir, exist_ok=True)
    U.start_log(os.path.join(outdir, "p07_check2.log"))
    U.env_record("p07_check2.py  (Erdos #132, P07 T2: second independent certificate checker) mode %s%s"
                 % (mode, " design " + args.design if mode == "go" else ""), ("p07_check2.py", "p07_util.py"))
    U.set_low_priority()
    C = U.Checks()
    chk = C.check
    T = time.time()
    with U.KeepAwake():
        nt = selftest(args, chk)
        log("self-test: %d tampered versions" % nt)
        if mode != "selftest":
            out, files, recs, done, rec_res, wall = run_production(args)
            kills, rejected, dup, stats, fails = summarise(args, out, files, recs, done, rec_res, wall)
            for f in fails:
                chk(False, f)
            chk(not rejected, "every certificate accepted (%d rejected)%s" % (len(rejected), "" if not rejected else ": " + "; ".join("%s %s %s" % r for r in rejected[:5])))
            chk(not dup, "no pattern has two accepted certificates in one level (%d)" % len(dup))
            res = compare_lists(args, kills, chk, full=(args.design if mode == "go" else None))
            tot_cpu = sum(s["cpu"] for s in stats.values())
            tot_n = sum(s["certs"] for s in stats.values())
            summ = {"mode": mode, "design": args.design, "per_source": stats, "lists": res, "cpu_seconds": tot_cpu, "certificates": tot_n,
                    "wall_seconds": time.time() - T, "rejected": rejected[:100], "result": "PASS" if C.ok() else "FAIL"}
            if mode == "pilot":
                proj = projection(stats, args)
                summ["projection"] = proj
            U.atomic_write_json(os.path.join(outdir, "check2_summary.json"), summ)
            log("\ncertificates checked: %d, CPU %.0f s, wall %s" % (tot_n, tot_cpu, _fmt(time.time() - T)))
    log("Total runtime %s" % _fmt(time.time() - T))
    return U.finish(C)


def projection(stats, args):
    """Projection of the full design A and of design B from the pilot's per-byte CPU rate."""
    srcs = sources()
    size = {}
    for s in srcs:
        if s["kind"] == "files":
            size.setdefault(s["origin"], 0)
            size[s["origin"]] += os.path.getsize(s["path"])
    rate = {}
    for o, st in stats.items():
        if st["bytes"] and o in size:
            sz = sum(os.path.getsize(s["path"]) for s in srcs if s["origin"] == o and s["kind"] == "files")
            rate[o] = st["cpu"] / max(1, sum(os.path.getsize(x["path"]) for x in srcs if x["origin"] == o and x["kind"] == "files"
                                            and os.path.exists(P("check2_pilot", "journal.jsonl"))))
    # simpler and robust: CPU per gzip byte measured on the pilot files of each origin
    jl = [json.loads(l) for l in open(P("check2_pilot", "journal.jsonl"), encoding="ascii") if l.strip().endswith("}")]
    per = {}
    for r in jl:
        o = next((s["origin"] for s in srcs if s["path"] == r["path"]), None)
        if o:
            a = per.setdefault(o, [0.0, 0])
            a[0] += r["cpu"]
            a[1] += r["size"]
    W = args.workers
    totA = 0.0
    lines = []
    for o, sz in size.items():
        if o in per and per[o][1]:
            c = per[o][0] / per[o][1] * sz
        else:
            c = per.get("P04 full run", [0, 1])[0] / max(1, per.get("P04 full run", [0, 1])[1]) * sz
        totA += c
        lines.append((o, sz / 1e9, c))
    log("\nPROJECTION (CPU per compressed byte measured on the pilot files; %d workers)" % W)
    for o, gb, c in lines:
        log("  %-28s %7.2f GB  -> %10.0f CPU s" % (o, gb, c))
    l6 = sum(c for o, gb, c in lines if o == "P04 full run")
    wallA = totA / W * 1.15
    frac = (45 * 450) / 516925.0
    wallB = (totA - l6 + l6 * frac) / W * 1.15
    log("  design A (everything): %.0f CPU s -> about %s wall with %d workers (+15%%)" % (totA, _fmt(wallA), W))
    log("  design B (45 seeded level-6 files, about 20,000 certificates, + everything else): about %s wall" % _fmt(wallB))
    log("  recipes are regenerated by the engine in addition (P04 recipes: the time of the first re-check's regeneration)")
    log("  rule: design A if <= 24 h, else propose design B; any run over 2 h needs the orchestrator's GO")
    return {"cpu_A": totA, "wall_A_h": wallA / 3600, "wall_B_h": wallB / 3600, "workers": W}


if __name__ == "__main__":
    sys.exit(main())
