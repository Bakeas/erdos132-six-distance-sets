# -*- coding: utf-8 -*-
"""
p06b_controls.py   (Erdos #132, worker prompt P06b, task T2)  --  exact positive controls for n = 8 ... 13

AI-generated (Claude, Anthropic), 1 Dec 2026.  Not reviewed by a human yet.

What this script does, in plain words
-------------------------------------
The "positive controls" are point sets in the plane that really exist and have at most
6 different distances: regular polygons with and without their centre, the hexagram with
its centre, the 12-point 5-distance set, and some random lattice sets.  They come from
p03_core.control_sets() (exact integer / symbolic distances, the same seed 20261126 as in
P03 and P05; nothing is measured with floating point).

For every n = 8 ... 13 the script takes ALL n-point subsets of every control set, writes
down their distance pattern, puts the pattern into its canonical form (the smallest
first-appearance vector over all orders of the points), and stores the distinct canonical
forms in controls<n>.txt.  Every one of these patterns belongs to a real planar point set,
so in production:
  * every controls<n> pattern must be in C_n (otherwise the generator lost a real pattern), and
  * no controls<n> pattern may ever be killed (otherwise a kill is unsound).

The canonical form is computed by this file's OWN code (no code shared with the generators
p05_gen.py / p06b_gen.py): an exhaustive search over all point orders, built point by point,
that keeps only the partial orders whose prefix is the smallest possible.  Because the vector
is ordered column by column, the prefix of the smallest vector is the smallest prefix, so this
pruning is exact.  It is checked here against plain brute force over all n! orders:
  * n = 7: the whole list must equal P05's controls7.txt (350 patterns, a44127de...1934);
  * n = 8: a seeded sample of subsets, all 40,320 orders each;
  * n = 9: a few seeded subsets, all 362,880 orders each.

Command (Anaconda Prompt, env c7, in the P06b folder; about 1 minute, 1 process):
    python p06b_controls.py --out-dir controls_check
Rebuilds the lists into controls_check\\ (the shipped controls8.txt ... controls13.txt are not touched)
and checks that they are identical to the shipped files.  Log: controls_check\\p06b_controls.log.
The last printed line is RESULT: PASS or RESULT: FAIL <reason>.
"""

import sys, os, time, json, hashlib, itertools, random, platform, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SEED = 20261126                      # the control-set seed of P03 / P05
CONTROLS7_SHA = "a44127ded709be4123fe752904569ee005c9cd0486a9a008e4d7ebd7367b1934"
P03_CORE_SHA = "cba8a4e752f4f11bfe355bf609d324e19419d6c78e3c09eb889f15d8c90205d9"
# the shipped control lists (content SHA-256, count), as recorded when they were built in the sandbox
SHIPPED = {8: ("f262c2a88b7830fbf792f4e6f577d43de56d5993fb3cbfa548223a9bcadcfe65", 267),
           9: ("60802935587a2d61f013640b785a2ded20f08ed20d299795d1a5e1ac7c6b318b", 157),
           10: ("4f27d36960481a7f30a5325ea38b4dd480b26858f9e22895f8c5777cc7211204", 68),
           11: ("c62dcb43a94fe844873ab6f671ea2a4ced160b3d7caae5d9b203ffb2e4f9841f", 24),
           12: ("a60e10cc3c5f70f4978d50716aeb807a1ec957e018b5786368db371c5f67ae63", 8),
           13: ("fb0a3f12f5be59500b60503c9102eb9c8ec92bb7b6faa996b672311add04bb17", 3)}


# ---------------------------------------------------------------------------
# own helpers (standard library only)
# ---------------------------------------------------------------------------

def content_hash_bytes(b):
    return hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()


def content_hash(path):
    with open(path, "rb") as f:
        return content_hash_bytes(f.read())


def eidx(i, j):
    if i > j:
        i, j = j, i
    return j * (j - 1) // 2 + i


def first_app(seq):
    m = {}
    return tuple(m.setdefault(c, len(m)) for c in seq)


def canon_search(vec, n):
    """Smallest first-appearance vector over all orders of the n points (exact).
    Partial orders are extended one point at a time; after each step only the partial
    orders whose new column (renamed with the colour names fixed so far) is the smallest
    are kept.  All kept partial orders have the same prefix and the same number of colour
    names, so their columns are comparable.  Returns the canonical vector (tuple)."""
    states = [((i,), {}) for i in range(n)]
    out = []
    for t in range(1, n):
        best, nxt = None, []
        for order, cmap in states:
            used = set(order)
            for x in range(n):
                if x in used:
                    continue
                m = dict(cmap)
                col = []
                for s in order:
                    c = vec[eidx(s, x)]
                    if c not in m:
                        m[c] = len(m)
                    col.append(m[c])
                col = tuple(col)
                if best is None or col < best:
                    best, nxt = col, [(order + (x,), m)]
                elif col == best:
                    nxt.append((order + (x,), m))
        out.extend(best)
        states = nxt
    return tuple(out)


def canon_brute(vec, n):
    """Plain brute force over all n! orders (only for the checks of canon_search)."""
    pairs = [(a, b) for b in range(1, n) for a in range(b)]
    best = None
    for p in itertools.permutations(range(n)):
        w = first_app([vec[eidx(p[a], p[b])] for a, b in pairs])
        if best is None or w < best:
            best = w
    return best


def text(v):
    return "".join(str(c) for c in v)


class Tee:
    def __init__(self, logpath):
        self.f = open(logpath, "a", encoding="utf-8", newline="\n")
        self.out = sys.stdout
    def write(self, s):
        try:
            self.out.write(s)
        except Exception:
            pass
        self.f.write(s)
        self.f.flush()
    def flush(self):
        try:
            self.out.flush()
        except Exception:
            pass
        self.f.flush()


def write_list(path, lines):
    raw = "".join(s + "\n" for s in lines).encode("ascii")
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, path)
    h = hashlib.sha256(raw).hexdigest()
    with open(path + ".content.sha256", "w", encoding="ascii", newline="\n") as f:
        f.write("%s  %s  (content SHA-256: uncompressed ASCII text, LF line endings)\n" % (h, os.path.basename(path)))
    return h


# ---------------------------------------------------------------------------
# controls
# ---------------------------------------------------------------------------

def control_patterns(sets, n):
    """{canonical pattern string: name of the first control set it came from} and
    {name: number of n-point subsets}."""
    out, nsub = {}, {}
    for name, pts, key, nd in sets:
        seen = set()
        cnt = 0
        for S in itertools.combinations(pts, n):
            cnt += 1
            raw = first_app([key(S[a], S[b]) for b in range(1, n) for a in range(b)])
            if raw in seen:
                continue
            seen.add(raw)
            if max(raw) + 1 > 6:
                continue
            c = text(canon_search(raw, n))
            out.setdefault(c, name)
        nsub[name] = cnt
    return out, nsub


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="8,9,10,11,12,13")
    ap.add_argument("--out-dir", default=HERE)
    a = ap.parse_args()
    od = os.path.abspath(a.out_dir)
    os.makedirs(od, exist_ok=True)
    sys.stdout = Tee(os.path.join(od, "p06b_controls.log"))
    print("=" * 72)
    print("p06b_controls.py  (Erdos #132, worker prompt P06b, task T2: exact positive controls)")
    print("started  :", time.strftime("%Y-%m-%d %H:%M:%S"))
    print("Python   :", sys.version.replace("\n", " "))
    print("Platform :", platform.platform())
    for nm in ("p06b_controls.py", "p03_core.py"):
        print("  %-18s content SHA-256 %s" % (nm, content_hash(os.path.join(HERE, nm))))
    print("=" * 72)
    fails = []
    def check(c, msg):
        print(("  [OK]   " if c else "  [FAIL] ") + msg)
        sys.stdout.flush()
        if not c:
            fails.append(msg)
    t00 = time.time()
    check(content_hash(os.path.join(HERE, "p03_core.py")) == P03_CORE_SHA, "p03_core.py is the unchanged P03 file (cba8a4e7...)")
    import p03_core                     # ONLY for the exact point sets (control_sets, same seed as P03/P05)
    sets = p03_core.control_sets(seed=SEED)
    print("\ncontrol sets (seed %d): %d sets" % (SEED, len(sets)))
    for name, pts, key, nd in sets:
        print("    %-45s %2d points, %d distances" % (name, len(pts), nd))
    reach13 = [name for name, pts, key, nd in sets if len(pts) >= 13]
    print("  sets with at least 13 points: %s" % reach13)

    # (1) the search against plain brute force
    print("\nCHECK of the canonical-form search against plain brute force")
    t0 = time.time()
    c7, _ = control_patterns(sets, 7)
    lst7 = sorted(c7)
    h7 = hashlib.sha256("".join(s + "\n" for s in lst7).encode("ascii")).hexdigest()
    p5 = os.path.abspath(os.path.join(HERE, "..", "P05", "controls7.txt"))
    if os.path.exists(p5):
        check(h7 == CONTROLS7_SHA and content_hash(p5) == CONTROLS7_SHA,
              "n = 7: this search gives %d patterns, content SHA-256 %s = P05's controls7.txt (made by brute force over 5,040 orders) (%.0f s)"
              % (len(lst7), h7[:16] + "...", time.time() - t0))
    else:
        check(h7 == CONTROLS7_SHA, "n = 7: %d patterns, content SHA-256 %s = a44127de...1934 (P05's controls7.txt)" % (len(lst7), h7[:16] + "..."))
    rng = random.Random(20261201)
    for n, k in ((8, 40), (9, 3)):
        t0 = time.time()
        sample = []
        for name, pts, key, nd in sets:
            if len(pts) >= n:
                for S in itertools.combinations(pts, n):
                    sample.append((name, S, key))
        pick = rng.sample(sample, min(k, len(sample)))
        bad = 0
        for name, S, key in pick:
            raw = first_app([key(S[a], S[b]) for b in range(1, n) for a in range(b)])
            if canon_search(raw, n) != canon_brute(raw, n):
                bad += 1
        # plus random relabellings of one pattern must give the same canonical form
        name, S, key = pick[0]
        raw = first_app([key(S[a], S[b]) for b in range(1, n) for a in range(b)])
        c0 = canon_search(raw, n)
        pairs = [(a_, b_) for b_ in range(1, n) for a_ in range(b_)]
        for _ in range(20):
            p = list(range(n)); rng.shuffle(p)
            w = first_app([raw[eidx(p[a_], p[b_])] for a_, b_ in pairs])
            bad += canon_search(w, n) != c0
        check(bad == 0, "n = %d: %d seeded subsets, search = brute force over all %d orders; 20 random relabellings of one "
              "pattern give the same canonical form (%.0f s)" % (n, len(pick), 40320 if n == 8 else 362880, time.time() - t0))

    # (2) the control lists
    levels = [int(x) for x in a.levels.split(",") if x.strip()]
    res = {}
    for n in levels:
        t0 = time.time()
        cn, nsub = control_patterns(sets, n)
        lst = sorted(cn)
        h = write_list(os.path.join(od, "controls%d.txt" % n), lst)
        bysrc = {}
        for c, nm in cn.items():
            bysrc[nm] = bysrc.get(nm, 0) + 1
        ncol = {}
        for c in lst:
            ncol[int(max(c)) + 1] = ncol.get(int(max(c)) + 1, 0) + 1
        print("\ncontrols%d.txt: %d distinct canonical %d-point patterns   content SHA-256 %s   (%.0f s)" % (n, len(lst), n, h, time.time() - t0))
        print("  by number of colours: %s" % dict(sorted(ncol.items())))
        print("  by first source set:")
        for nm in sorted(bysrc):
            print("    %-45s %d" % (nm, bysrc[nm]))
        check(all(len(c) == n * (n - 1) // 2 for c in lst) and lst == sorted(set(lst)), "controls%d: sorted, distinct, %d entries each" % (n, n * (n - 1) // 2))
        if n in SHIPPED:
            check(h == SHIPPED[n][0] and len(lst) == SHIPPED[n][1], "controls%d: content hash = the file shipped in P06b_package.zip (%s...)" % (n, SHIPPED[n][0][:16]))
        res[n] = {"count": len(lst), "content_sha256": h, "by_source": bysrc, "by_colours": ncol}
        if n == 13:
            print("  the 13-point control patterns:")
            for c in lst:
                print("    %s  %s" % (c, cn[c]))
            want = {"R13", "R12+centre", "H13 (hexagram+centre)"}
            got = set(cn.values())
            check(want <= got and len(lst) == 3, "n = 13: exactly 3 patterns, one each from R13, R12+centre and the hexagram+centre (H13)")
    json.dump(res, open(os.path.join(od, "controls_summary.json"), "w"), indent=1, sort_keys=True)
    print("\nTotal runtime: %.0f s" % (time.time() - t00))
    print("RESULT: PASS" if not fails else "RESULT: FAIL " + "; ".join(fails[:3]))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
