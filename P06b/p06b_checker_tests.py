# -*- coding: utf-8 -*-
"""
p06b_checker_tests.py   (Erdos #132, worker prompt P06b, task T1)  --  the unchanged checker at n = 8 ... 14

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
p03_cert_check.py (P03, unchanged, content SHA-256 7eec8324...ac11) is the only judge of a
kill.  It was written for any n, but so far it was only tested at n = 6 and 7.  This script
tests it at the levels of the chain:

(A) EQUATIONS, n = 8 ... 14.  For one test pattern of every n (the shipped control patterns;
    for n = 14 a 13-point control plus one more point), the checker's OWN rebuild of the
    equations (its matrix C with base point n-1 and its 3x3 minors, and the Rabinowitsch
    polynomial) is compared with the engine's system (p03_core.build_system, python-flint):
    every minor the engine keeps must be identical, every minor it drops must be zero or a
    duplicate (up to sign), and the Rabinowitsch polynomials must be identical.  These are two
    separate code paths, so this checks that both build the system of SzO Prop. 12 the same
    way at every n.
(B) LIMITS, n = 8 ... 14.  A minor index n-1 (outside the (n-1)x(n-1) matrix) must be rejected,
    the largest allowed index n-2 must be accepted as an index, a 7th colour must be rejected,
    a pattern length that is not C(n,2) must be rejected, and an exponent at the packing limit
    must be rejected.
(C) CERTIFICATES.  For every level n with a shipped genuine certificate selftest_cert<n>.json:
    the genuine certificate must be accepted and at least 10 tampered versions must be rejected,
    among them the same certificate for a controls<n> pattern and a minor index outside the
    (n-1)x(n-1) matrix.  n = 8 is required; 9 ... 13 are tested when a fixture is shipped.
(D) The canonical-form search used by the engine-free re-checks (p06b_verifyn.py) against plain
    brute force over all n! orders, n = 8 (sample) and n = 9 (a few patterns).

Command (Anaconda Prompt, env c7, in the P06b folder; about 1-3 minutes, 1 process):
    python p06b_checker_tests.py
Writes p06b_checker_tests.log.  The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, copy, itertools, random, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p06b_util as U
import p03_cert_check as K
import p06b_verifyn as V            # only for its canonical-form search (standard library code)

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def npts(L):
    n = 1
    while n * (n - 1) // 2 < L:
        n += 1
    return n


def unpack(pm, nv):
    return tuple((pm >> (K.BASE_BITS * v)) & (K.BASE - 1) for v in range(nv))


def checker_poly_to_dict(p, nv):
    return {unpack(m, nv): c for m, c in p.items()}


def flint_to_dict(f):
    return {tuple(int(e) for e in k): int(v) for k, v in f.to_dict().items()}


def test_equations(n, pstr, chk):
    """(A): the checker's equations = the engine's equations for this pattern."""
    import p03_core as C
    vec = [int(c) for c in pstr]
    k = max(vec) + 1
    ctx, descs, polys = C.build_system(pstr, "Z")
    Cm = K._build_matrix(vec, n, k)
    m = n - 1
    triples = list(itertools.combinations(range(m), 3))
    kept = {}
    for d, p in zip(descs, polys):
        if d[0] == "M":
            kept[(tuple(d[1]), tuple(d[2]))] = flint_to_dict(p)
        else:
            rab_engine = flint_to_dict(p)
    same, dropped_ok, bad = 0, 0, 0
    keptvals = {}
    for key, dct in kept.items():
        keptvals.setdefault(tuple(sorted(dct.items())), key)
    for ri, R in enumerate(triples):
        for S in triples[ri:]:
            cp = checker_poly_to_dict(K._det3([[Cm[r][c] for c in S] for r in R]), k)
            if (R, S) in kept:
                if cp == kept[(R, S)]:
                    same += 1
                else:
                    bad += 1
            else:
                neg = {a: -b for a, b in cp.items()}
                if not cp or tuple(sorted(cp.items())) in keptvals or tuple(sorted(neg.items())) in keptvals:
                    dropped_ok += 1
                else:
                    bad += 1
    rab_checker = checker_poly_to_dict(K._rabinowitsch(k), k)
    ok = bad == 0 and rab_checker == rab_engine and same == len(kept)
    chk.check(ok, "n = %2d (%d colours): %d minor pairs; %d kept by the engine, all identical to the checker's; %d dropped "
              "(zero or duplicate up to sign); Rabinowitsch polynomials identical" % (n, k, len(triples) * (len(triples) + 1) // 2,
                                                                                    same, dropped_ok))


def test_limits(n, pstr, chk):
    """(B): index range, colours, length, exponent packing."""
    k = max(int(c) for c in pstr) + 1
    base = {"format": "chain", "pattern": pstr, "gens": [["M", [0, 1, 2], [0, 1, n - 1]]],
            "steps": [["L", "1", [[["f", 0], [[[0] * k, "1"]]]]]]}
    ok1, msg1 = K.verify_chain_obj(base)
    o = copy.deepcopy(base); o["gens"][0][2] = [0, 1, n - 2]
    ok2, msg2 = K.verify_chain_obj(o)
    o3 = copy.deepcopy(o); o3["pattern"] = pstr.replace("5", "6") if "5" in pstr else pstr[:-1] + "6"
    ok3, msg3 = K.verify_chain_obj(o3)
    o4 = copy.deepcopy(o); o4["pattern"] = pstr + "0"
    ok4, msg4 = K.verify_chain_obj(o4)
    o5 = copy.deepcopy(o); o5["steps"][0][2][0][1][0][0] = [K.BASE // 4] + [0] * (k - 1)
    ok5, msg5 = K.verify_chain_obj(o5)
    good = (not ok1 and "bad minor index set" in msg1 and not ok2 and "bad minor index" not in msg2
            and not ok3 and not ok4 and not ok5 and "exponent" in msg5)
    chk.check(good, "n = %2d: minor index %d rejected (%s); index %d accepted as an index (then: %s); 7th colour rejected; "
              "length %d rejected; exponent 2^22 rejected (%s)" % (n, n - 1, msg1[:30], n - 2, msg2[:38], len(pstr) + 1, msg5[:34]))


def tamper_battery(obj, control):
    nn = npts(len(obj["pattern"]))
    T = [("genuine (%s..., %d points, %d steps)" % (obj["pattern"][:12], nn, len(obj["steps"])), obj, True)]
    mid = len(obj["steps"]) // 2
    o = copy.deepcopy(obj); c = o["steps"][mid][2][0][1][0]; c[1] = str(2 * int(c[1]) + 1)
    T.append(("one coefficient in a middle step changed", o, False))
    o = copy.deepcopy(obj); o["steps"][mid][1] = str(int(o["steps"][mid][1]) + 1)
    T.append(("divisor of a middle step changed", o, False))
    o = copy.deepcopy(obj); o["steps"][-1][1] = "0"
    T.append(("divisor 0 in the last step", o, False))
    o = copy.deepcopy(obj); o["gens"].append(["RAB"])
    T.append(("a second Rabinowitsch polynomial", o, False))
    o = copy.deepcopy(obj)
    for g in o["gens"]:
        if g[0] in ("RAB", "RABQ"):
            g[:] = ["RABQ", [["xx", 2, 1]]]
    if not any(g[0] == "RABQ" for g in o["gens"]):
        o["gens"].append(["RABQ", [["xx", 2, 1]]])
    T.append(("Rabinowitsch factor 'x2 - x1' (not allowed)", o, False))
    o = copy.deepcopy(obj); o["steps"][min(3, len(o["steps"]) - 1)][2][0][0] = ["e", min(3, len(o["steps"]) - 1)]
    T.append(("a step refers to itself", o, False))
    o = copy.deepcopy(obj); mg = [g for g in o["gens"] if g[0] == "M"]; mg[0][2] = [0, 1, nn - 1]
    T.append(("minor with column index %d (outside the %dx%d matrix)" % (nn - 1, nn - 1, nn - 1), o, False))
    o = copy.deepcopy(obj); mg = [g for g in o["gens"] if g[0] == "M"]; mg[-1][1] = [nn - 3, nn - 2, nn - 1]
    T.append(("minor with row index %d (outside the matrix)" % (nn - 1), o, False))
    o = copy.deepcopy(obj); o["pattern"] = o["pattern"].replace("1", "7", 1)
    T.append(("pattern string with a colour that does not exist", o, False))
    o = copy.deepcopy(obj); o["pattern"] = o["pattern"][:(nn - 1) * (nn - 2) // 2]
    T.append(("the same certificate for its own first %d points" % (nn - 1), o, False))
    o = copy.deepcopy(obj); o["steps"] = o["steps"][:-3]
    T.append(("the last 3 steps removed", o, False))
    o = copy.deepcopy(obj); o["gens"] = [g for g in o["gens"] if g[0] != "M"] + [g for g in o["gens"] if g[0] == "M"]
    T.append(("the generators listed in another order (references now point elsewhere)", o, False))
    if control:
        o = copy.deepcopy(obj); o["pattern"] = control
        T.append(("the same certificate for the controls%d pattern %s..." % (nn, control[:16]), o, False))
    return T


def main():
    U.start_log(os.path.join(HERE, "p06b_checker_tests.log"))
    U.env_record("p06b_checker_tests.py  (Erdos #132, worker prompt P06b, task T1: the unchanged checker at n = 8..14)",
                 with_packages=False)
    chk = U.Checks()
    t0 = time.time()
    chk.check(U.content_hash(os.path.join(HERE, "p03_cert_check.py")) == U.P03_CHECK_SHA, "p03_cert_check.py is the unchanged P03 checker (7eec8324...)")
    chk.check(not U.check_copies(), "p03_core.py, p05_engine.py, p06_engine.py are the unchanged copies")
    print("\nREADING OF p03_cert_check.py (what depends on n):")
    for line in (
            "  * n is read from the pattern length (C(n,2) entries; n < 4 and other lengths are rejected); nothing else is fixed.",
            "  * colours: the pattern may only use the characters 0..5, so at most 6 colours; the variables are x1..x_{k-1} and u",
            "    (k <= 6 variables), independent of n.",
            "  * the matrix C is (n-1)x(n-1) with base point n-1; a minor index t must satisfy 0 <= t < n-1 and the three indices",
            "    must increase.  So n only changes the allowed index range and the number of possible minors (C(C(n-1,3)+1, 2)).",
            "  * exponents are packed %d bits per variable; every exponent that can occur is checked to be below 2^22 (chain) or" % K.BASE_BITS,
            "    2^23 (expanded form) BEFORE multiplying, so sums stay below 2^24: exact for every n.",
            "  * integers are Python integers (no size limit); the number of generators and steps is not limited.",
            "  -> limits for n = 8..14: none besides <= 6 colours; the cost grows with the size of the certificate."):
        print(line)

    # (A) and (B)
    print("\n(A) EQUATIONS: the checker's own rebuild = the engine's system (p03_core.build_system), n = 8..14")
    tests = {}
    for n in range(8, 14):
        lst = U.read_list(U.controls_path(n))
        tests[n] = max(lst, key=lambda s: (max(s), s))              # a control with the most colours
    p13 = tests[13]
    tests[14] = p13 + "".join(str((t * 5 + 1) % 6) for t in range(13))   # 13-point control + one more point (any colours)
    for n in range(8, 15):
        test_equations(n, tests[n], chk)
    print("\n(B) LIMITS, n = 8..14")
    for n in range(8, 15):
        test_limits(n, tests[n], chk)

    # (C) certificates
    print("\n(C) GENUINE AND TAMPERED CERTIFICATES")
    found = []
    for n in range(8, 15):
        fp = os.path.join(HERE, "selftest_cert%d.json" % n)
        if not os.path.exists(fp):
            print("  n = %2d: no fixture shipped" % n)
            continue
        want = U.sidecar_hash(fp)
        if not chk.check(want is not None and U.content_hash(fp) == want, "fixture selftest_cert%d.json present with its recorded content hash" % n):
            continue
        obj = json.loads(open(fp, encoding="ascii").read().strip())
        ctl = U.read_list(U.controls_path(n)) if n in U.CONTROLS_SHA else []
        kk = max(obj["pattern"])
        cp = next((c for c in sorted(ctl) if max(c) == kk), None) or (sorted(ctl)[0] if ctl else None)
        T = tamper_battery(obj, cp)
        good = True
        for name, o, want_ok in T:
            ok, msg = K.verify_chain_obj(o)
            print("    n = %2d  %-70s -> %s (%s)" % (n, name, "accepted" if ok else "rejected", str(msg)[:44]))
            good = good and (bool(ok) == want_ok)
        chk.check(good and len(T) - 1 >= 10, "n = %d: the genuine certificate is accepted and all %d tampered versions are rejected" % (n, len(T) - 1))
        found.append(n)
    chk.check(8 in found, "a genuine level-8 certificate was tested (required)")

    # (D) canonical forms
    print("\n(D) the canonical-form search of p06b_verifyn.py against brute force over all n! orders")
    rng = random.Random(20261201)
    for n, cnt in ((8, 12), (9, 2)):
        lst = U.read_list(U.controls_path(n))
        pairs = [(a, b) for b in range(1, n) for a in range(b)]
        bad = 0
        tt = time.time()
        for s in rng.sample(lst, cnt):
            v = tuple(int(c) for c in s)
            p = list(range(n)); rng.shuffle(p)
            w = V._first_app([v[V._eidx(p[a], p[b])] for a, b in pairs])
            best = None
            for o in itertools.permutations(range(n)):
                x = V._first_app([w[V._eidx(o[a], o[b])] for a, b in pairs])
                if best is None or x < best:
                    best = x
            bad += (V.canon_search(w, n) != best) + (best != v)
        chk.check(bad == 0, "n = %d: %d shuffled control patterns: search = brute force = the control pattern (%.0f s)" % (n, cnt, time.time() - tt))
    print("\nTotal runtime: %.0f s" % (time.time() - t0))
    print(chk.result_line())
    return 0 if not chk.fails else 1


if __name__ == "__main__":
    sys.exit(main())
