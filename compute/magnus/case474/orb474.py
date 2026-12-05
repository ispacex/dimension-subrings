#!/usr/bin/env python3
"""MATH-474 (wiki 891 Sec. 23.10): orbits of elementary chains under the legal moves, vectorised (numpy).

An elementary chain is X_1 >= ... >= X_t, subspaces of F_3^s (Sec. 23.9).  The legal moves of the pair (d, A) are
X -> X N for N = I + E_{hg} (add column g to column h; g, h in the same point or point(g) -> point(h), fin474.poset)
and N = I + E_{gg} (scale column g by 2) -- exactly fin474.count_mode's moves.  Here every chain is a t-tuple of
subspace INDICES, every move a permutation of the indices (table), and the orbits are found by label propagation
(pulling along every move and its inverse, and pointer jumping until nothing changes) instead of a Python union-find: fast enough for s = 5, t <= 5
(at most 6.6 million chains per signature).

Modes (one summary line each):
  count S TS PART NPARTS      independent check of the root catalogue (fin474): for every FINITE-type open (d, A) of
                              length S with t in TS (comma list; signatures deduplicated as in fin474.count_mode; index =
                              PART mod NPARTS): number of orbits of each dimension vector (r, x_C) == number of multisets
                              of catalogue roots with exactly m_p columns at every point.  Exit 1 on a MISMATCH.
  orbits S TS PART NPARTS     information: for every INFINITE-type open (d, A) with t in TS: number of chains and orbits
                              (cost of an orbit-reduced check).
  check S TS PART NPARTS [DROP]   for every INFINITE-type open (d, A) with t in TS: R = 0 in the mixed model mod 9
                              (t474.MixedModel, as fin474.check_mode) on one chain of every orbit, plus INVARIANCE
                              (control of the orbit reduction): on the first NINV (env, default 200) orbits with >= 2
                              chains, the verdict on a second random chain of the orbit must be the same.  Exit 1 on a
                              failure or a non-invariant verdict.  With DROP the line is a control (exit 0).
  selftest                    count_mode of fin474 and this module agree on s = 3 (all t) and s = 4, t <= 3.
"""
import itertools, os, random, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
for p in ('case467', 'case471', 'case474', 'case475'): sys.path.insert(0, os.path.join(HERE, '..', p))
from diag467 import subspaces
from fin474 import open_pairs, poset, finite_type, catalog_for, multisets, levels

# ------------------------------------------------------------------ subspaces as vector sets
class Space:
    def __init__(self, s):
        self.s = s
        self.subs = subspaces(s)
        self.n = len(self.subs)
        V = np.array(list(itertools.product(range(3), repeat=s)), dtype=np.int64)        # all vectors, index = base-3
        self.V = V; self.w = 3 ** np.arange(s - 1, -1, -1)
        mask = np.zeros((self.n, len(V)), dtype=bool)
        for i, X in enumerate(self.subs):
            if not X: mask[i, 0] = True; continue
            B = np.array(X, dtype=np.int64)
            C = np.array(list(itertools.product(range(3), repeat=len(X))), dtype=np.int64)
            mask[i, ((C @ B) % 3) @ self.w] = True
        self.mask = mask
        self.dim = np.array([len(X) for X in self.subs])
        self.key = {mask[i].tobytes(): i for i in range(self.n)}
        # containment: Y <= X  iff  no vector of Y outside X
        M = mask.astype(np.float32)
        self.inside = (M @ (1 - M).T) == 0                                                   # inside[Y, X]

    def act(self, N):
        """permutation of subspace indices: X -> X N"""
        img = ((self.V @ N) % 3) @ self.w                                                    # v -> v N
        out = np.empty(self.n, dtype=np.int64)
        for i in range(self.n):
            m = np.zeros(len(self.V), dtype=bool); m[img[self.mask[i]]] = True
            out[i] = self.key[m.tobytes()]
        return out

    def chains(self, t):
        """all X_1 >= ... >= X_t as an (n_chains, t) index array"""
        C = np.arange(self.n, dtype=np.int64)[:, None]
        sub = [np.nonzero(self.inside[:, x])[0] for x in range(self.n)]
        for _ in range(t - 1):
            last = C[:, -1]
            cnt = np.array([len(sub[x]) for x in last])
            rep = np.repeat(np.arange(len(C)), cnt)
            nxt = np.concatenate([sub[x] for x in last]) if len(C) else np.zeros(0, dtype=np.int64)
            C = np.concatenate([C[rep], nxt[:, None]], axis=1)
        return C

_sp = {}
def space(s):
    if s not in _sp: _sp[s] = Space(s)
    return _sp[s]

_ch = {}
def chain_table(s, t):
    if (s, t) not in _ch:
        sp = space(s); C = sp.chains(t)
        code = np.zeros(len(C), dtype=np.int64)
        assert sp.n ** t < 2 ** 63, "chain codes overflow int64"
        for j in range(t): code = code * sp.n + C[:, j]
        order = np.argsort(code)
        assert (np.diff(code[order]) > 0).all(), "chain codes not distinct"
        _ch[(s, t)] = (C[order], code[order])
    return _ch[(s, t)]

def moves(s, pt, rel):
    out = []
    for g in range(s):
        for h in range(s):
            if g != h and (pt[g] == pt[h] or (pt[g], pt[h]) in rel):
                N = np.eye(s, dtype=np.int64); N[h][g] = 1; out.append(N)
        N = np.eye(s, dtype=np.int64); N[g][g] = 2; out.append(N)
    return out

_perm = {}
def perm(s, N):
    k = (s, N.tobytes())
    if k not in _perm: _perm[k] = space(s).act(N)
    return _perm[k]

def orbits(s, t, pt, rel):
    """orbit label (the least chain position in the orbit) of every chain"""
    sp = space(s); C, code = chain_table(s, t)
    nbs = []
    for N in moves(s, pt, rel):
        p = perm(s, N); D = p[C]
        c2 = np.zeros(len(C), dtype=np.int64)
        for j in range(t): c2 = c2 * sp.n + D[:, j]
        pos = np.searchsorted(code, c2); assert (code[pos] == c2).all()
        assert len(np.unique(pos)) == len(C), "a move is not a permutation of the chains"
        inv = np.empty(len(C), dtype=np.int32); inv[pos] = np.arange(len(C), dtype=np.int32)
        nbs.append(pos.astype(np.int32)); nbs.append(inv)                 # a move and its inverse (both permutations)
    lab = np.arange(len(C), dtype=np.int64)
    while True:
        old = lab.copy()
        for nb in nbs: np.minimum(lab, lab[nb], out=lab)
        lab = lab[lab]
        while True:
            l2 = lab[lab]
            if (l2 == lab).all(): break
            lab = l2
        if (lab == old).all(): return lab.astype(np.int32)

def sig_key(d, A, t):
    P, pt, rel = poset(d, A)
    return (tuple((p[1], p[2]) for p in P), tuple(sorted(rel)), t - 1, tuple(pt)), P, pt, rel

# ------------------------------------------------------------------ modes
def count_mode(S, TS, part, nparts):
    done = set(); isig = -1; nsig = bad = norb = 0
    for d, A, t in open_pairs(S):
        if t not in TS: continue
        key, P, pt, rel = sig_key(d, A, t)
        if not finite_type(P, rel, t - 1) or key in done: continue
        done.add(key); isig += 1
        if isig % nparts != part: continue
        nsig += 1
        C, _ = chain_table(S, t); lab = orbits(S, t, pt, rel)
        reps = np.nonzero(lab == np.arange(len(lab)))[0]
        sp = space(S); orb = {}
        for i in reps:
            c = C[i]; dv = (S - int(sp.dim[c[-1]]), tuple(int(sp.dim[c[j]] - sp.dim[c[j + 1]]) for j in range(t - 1)))
            orb[dv] = orb.get(dv, 0) + 1
        (objs, miss), _, _, _ = catalog_for(d, A, t)
        pred = {}
        for ms in multisets(objs, [p[2] for p in P], 99):
            r = sum(objs[i][0][0] for i in ms); xC = tuple(sum(objs[i][0][2][j] for i in ms) for j in range(t - 1))
            pred[(r, xC)] = pred.get((r, xC), 0) + 1
        ok = orb == pred and not miss; bad += (not ok); norb += len(reps)
        if not ok: print("  MISMATCH", d, sorted(A), "t", t, "orbits", len(reps), "predicted", sum(pred.values()), "missing", len(miss), flush=True)
    print("ORBCOUNT S", S, "t in", sorted(TS), "part", part, "of", nparts, "signatures", nsig, "orbits", norb, "MISMATCH", bad, flush=True)
    return bad

def infinite_pairs(S, TS, part, nparts):
    i = -1
    for d, A, t in open_pairs(S):
        if t not in TS: continue
        key, P, pt, rel = sig_key(d, A, t)
        if finite_type(P, rel, t - 1): continue
        i += 1
        if i % nparts == part: yield d, A, t, key, pt, rel

def orbits_mode(S, TS, part, nparts):
    cache = {}; npairs = nch = norb = 0; t0 = time.time()
    for d, A, t, key, pt, rel in infinite_pairs(S, TS, part, nparts):
        if key not in cache:
            lab = orbits(S, t, pt, rel); cache[key] = int((lab == np.arange(len(lab))).sum())
        npairs += 1; nch += len(chain_table(S, t)[0]); norb += cache[key]
        print("  pair", d, sorted(A), "t", t, "chains", len(chain_table(S, t)[0]), "orbits", cache[key], flush=True)
    print("ORBITS S", S, "t in", sorted(TS), "part", part, "of", nparts, "infinite (d,A)", npairs, "signatures", len(cache),
          "chains", nch, "orbits", norb, "sec", round(time.time() - t0), flush=True)
    return 0

def check_mode(S, TS, part, nparts, drop):
    from t474 import MixedModel
    from loc474 import lat
    # NINV invariance checks per PAIR (spread over all pairs).  ILLEGAL=1 (negative control): the second chain is the image of the
    # representative under a move that is NOT legal (X -> XN, N = I + E_hg with g, h unrelated); then NOT-INVARIANT must be > 0
    # somewhere (with D2 dropped), else the invariance check could not tell legal moves from illegal ones.
    ninv = int(os.environ.get('NINV', 20)); illegal = os.environ.get('ILLEGAL', '0') == '1'; rng = random.Random(part)
    cache = {}; models = {}; npairs = n = nfail = ninvd = nbadinv = 0; ex = []; t0 = time.time()
    full = tuple(tuple(int(a == b) for b in range(S)) for a in range(S))
    sp = space(S)
    for d, A, t, key, pt, rel in infinite_pairs(S, TS, part, nparts):
        npairs += 1
        if key not in cache: cache[key] = orbits(S, t, pt, rel)
        lab = cache[key]; C, _ = chain_table(S, t)
        reps = np.nonzero(lab == np.arange(len(lab)))[0]
        _, lev = levels(d)
        if tuple(d) not in models: models[tuple(d)] = MixedModel(d, drop)
        MM = models[tuple(d)]
        def verdict(i):
            X = [sp.subs[x] for x in C[i]]
            L = {('L', h): lat(full if lev[h] == 0 else X[lev[h] - 1], A, S) for h in range(S)}
            return MM.check(L)[0]
        # members of each orbit, for the invariance control
        order = np.argsort(lab, kind='stable'); sl = lab[order]
        starts = np.searchsorted(sl, reps); ends = np.searchsorted(sl, reps, side='right')
        if illegal:
            _, code = chain_table(S, t)
            bad = [(g, h) for g in range(S) for h in range(S) if g != h and pt[g] != pt[h] and (pt[g], pt[h]) not in rel]
        pinv = 0; sample = set(rng.sample(range(len(reps)), min(len(reps), 4 * ninv)))
        for j, i in enumerate(reps):
            ok = verdict(i); n += 1
            if not ok:
                nfail += 1
                if len(ex) < 3: ex.append((d, sorted(A), [sp.subs[x] for x in C[i]]))
            if pinv < ninv and j in sample:
                k = None
                if illegal and bad:
                    g, h = bad[rng.randrange(len(bad))]
                    N = np.eye(S, dtype=np.int64); N[h][g] = 1
                    D = perm(S, N)[C[i]]; c2 = 0
                    for x in D: c2 = c2 * sp.n + int(x)
                    k = int(np.searchsorted(code, c2)); assert code[k] == c2
                elif not illegal and ends[j] - starts[j] >= 2:
                    k = int(order[rng.randrange(starts[j], ends[j])])
                if k is not None and k != i:
                    ninvd += 1; pinv += 1
                    if verdict(k) != ok: nbadinv += 1
        print("  pair", d, sorted(A), "t", t, "orbits", len(reps), "failing so far", nfail, "sec", round(time.time() - t0), flush=True)
    print("ORBCHECK S", S, "t in", sorted(TS), "part", part, "of", nparts, "drop", sorted(drop), "illegal", int(illegal), "infinite (d,A)", npairs,
          "orbit representatives", n, "FAILING", nfail, "invariance checked", ninvd, "NOT-INVARIANT", nbadinv, ex, flush=True)
    return nfail + nbadinv

def selftest():
    import fin474, io, contextlib
    st = 0
    for S, T in ((3, 3), (4, 3)):
        TS = set(range(1, T + 1))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): fin474.count_mode(S, T, 10 ** 9)
        a = buf.getvalue().strip().splitlines()[-1]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): count_mode(S, TS, 0, 1)
        b = buf.getvalue().strip().splitlines()[-1]
        na = int(a.split("orbits")[1].split()[0]); nb = int(b.split("orbits")[1].split()[0])
        sa = int(a.split("signatures")[1].split()[0]); sb = int(b.split("signatures")[1].split()[0])
        print("SELFTEST S", S, "t<=", T, "fin474:", sa, "signatures", na, "orbits; orb474:", sb, "signatures", nb, "orbits;",
              "MISMATCH" in b and b.split("MISMATCH")[1].split()[0], flush=True)
        st |= (na != nb) or (sa != sb) or not b.rstrip().endswith("MISMATCH 0")
    print("SELFTEST", "ok" if not st else "FAILED"); return st

if __name__ == '__main__':
    m = sys.argv[1]
    if m == 'selftest': sys.exit(selftest())
    S = int(sys.argv[2]); TS = {int(x) for x in sys.argv[3].split(',')}
    part, nparts = int(sys.argv[4]), int(sys.argv[5])
    if m == 'count': sys.exit(1 if count_mode(S, TS, part, nparts) else 0)
    if m == 'orbits': sys.exit(orbits_mode(S, TS, part, nparts))
    if m == 'check':
        drop = tuple(sys.argv[6].split(',')) if len(sys.argv) > 6 and sys.argv[6] else ()
        r = check_mode(S, TS, part, nparts, drop)
        sys.exit(0 if drop else (1 if r else 0))
    sys.exit("unknown mode")
