#!/usr/bin/env python3
"""MATH-474 (wiki 891 Sec. 24): s = 3, chains of depth <= C for every k -- the PAIR reduction of the mixed model.

A group with gamma_4 = C_{3^k}, s = 3 and D_5 != 1 has Q_ab of type [3^mu, d(1), d(2)] with mu >= 2 (Thm 12.6 /
g4mu) and d(1), d(2) >= 3^k (Prop. 12.4).  So in the mixed model of depth C (deep474.MixedC, Prop. 23.1) the profile
is a pair: L(1) = L(2) = K_{3^k} =: Ltop and L(0) = K_{min(3^mu, 3^k)} =: L0, with
   3^C K_3 <= Ltop <= L0 <= K_3   and   L0 >= 3^j0 K_3,  j0 = min(log_3 d'(0) - 1, C)   (d' = type cut at 3^(C+1)).
The cut types are those with d'(0) >= 9 and d'(1) >= 3^(C+1).

Modes (one summary line each; exit 1 iff a claim fails; with DROP the line is a control and exits 0):
  count C                       numbers of lattices, pairs and configurations (types x A x pairs)
  mpair C PART NPARTS [DROP]    all admissible cut types (index = PART mod NPARTS), all A, all pairs (Ltop of depth
                                <= C): R = 0 in the depth-C mixed model.  Covers every chain of depth <= C, every k.
  cross K C N SEED [DROP]       N random chains mod 3^K on random admissible REAL (uncut) types [3^mu, d1, d2]
                                (2 <= mu <= K, d1 in 3^K * {1,3,9}, d2 in d1 * {1,3,9}; d(0) > 3^K is not sampled: there
                                L0 = Ltop as for d(0) = 3^K); for those of depth <= C: (i) the profile is a pair of
                                the enumerated family (constraints above, after the cut); (ii) the verdict of the full
                                model mod 3^K equals the verdict of the depth-C mixed model on (L0, Ltop, Ltop);
                                (iii) every generator of Sigma is divisible by 3^(K-C-1).  Control (weak; it only tests
                                Ltop >= 3^C K_3 after reduction mod 3^(C+1); must be > 0): chains of depth > C whose
                                pair is outside the family.
"""
import itertools, os, random, sys, time
from math import gcd
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
for p in ('case467', 'case471', 'case474'): sys.path.insert(0, os.path.join(HERE, '..', p))
from diag467 import Model, hnf_key
from deep474 import MixedC, cut, depth, rand_chain, sigma_gens, to_gens

S = 3

def lattices(c):
    """all lattices 3^c Z^3 <= L <= Z^3 (coordinates in the basis of K_3) as HNF keys mod 3^c; membership masks;
    sub[i, j] = (L_j <= L_i); cont[j][i] = (L_i >= 3^j Z^3)"""
    m = 3 ** c; seen = {}
    divs = [3 ** j for j in range(c + 1)]
    free = [(r, q) for r in range(S) for q in range(r + 1, S)]
    for diag in itertools.product(divs, repeat=S):
        for vals in itertools.product(*[range(diag[q]) for r, q in free]):
            H = [[0] * S for _ in range(S)]
            for r in range(S): H[r][r] = diag[r]
            for (r, q), v in zip(free, vals): H[r][q] = v
            seen.setdefault(hnf_key([np.array(h) for h in H], S, m), None)
    Ls = list(seen); n = len(Ls)
    W = m ** np.arange(S)[::-1]
    mask = np.zeros((n, m ** S), dtype=bool)
    for i, H in enumerate(Ls):
        rng = [np.arange(m // H[r][r]) for r in range(S)]
        g = np.meshgrid(*rng, indexing='ij')
        v = sum(g[r][..., None] * np.array(H[r]) for r in range(S)) % m
        e = np.unique((v @ W).ravel())
        assert len(e) == np.prod([m // H[r][r] for r in range(S)])
        mask[i, e] = True
    gen_idx = [[int((np.array(H[r]) % m) @ W) for r in range(S)] for H in Ls]
    sub = np.zeros((n, n), dtype=bool)
    for j in range(n):
        sub[:, j] = mask[:, gen_idx[j][0]] & mask[:, gen_idx[j][1]] & mask[:, gen_idx[j][2]]
    cont = {}
    for j in range(c + 1):
        ids = [int(((3 ** j * np.eye(S, dtype=np.int64)[r]) % m) @ W) for r in range(S)]
        cont[j] = mask[:, ids].all(1)
    # sanity: containment is a partial order with top Z^3 and bottom 3^c Z^3
    assert sub.diagonal().all() and cont[c].all()
    return Ls, sub, cont

def admissible_types(C):
    """cut (at 3^(C+1)) types of length 3 with d'(0) >= 9 and d'(1) >= 3^(C+1)"""
    m = 3 ** (C + 1); vals = [3 ** j for j in range(2, C + 2)]; gaps = [3 ** j for j in range(C + 2)]
    out = []
    for d0 in vals:
        for g1, g2 in itertools.product(gaps, repeat=2):
            d = [d0, d0 * g1, d0 * g1 * g2]
            if d[1] >= m: out.append(d)
    return out

def j0_of(d0c, C):
    return min(round(np.log(d0c) / np.log(3)) - 1, C)

def pairs_for(j0, Ls, sub, cont):
    """(i0, itop): L0 >= Ltop, L0 >= 3^j0 K_3 (Ltop >= 3^C K_3 holds for every lattice of the table)"""
    rows, cols = np.nonzero(sub & cont[j0][:, None])
    return list(zip(rows.tolist(), cols.tolist()))

def count_mode(C):
    t0 = time.time(); Ls, sub, cont = lattices(C); types = admissible_types(C)
    by = {}
    for d in types: by.setdefault(j0_of(d[0], C), []).append(d)
    tot = 0; info = {}
    for j0, ds in sorted(by.items()):
        npairs = int((sub & cont[j0][:, None]).sum()); info[j0] = (len(ds), npairs); tot += len(ds) * npairs * 2 ** S
    print("PCOUNT C", C, "lattices", len(Ls), "types", len(types), "{j0: [types, pairs]}", info, "configs", tot,
          "sec", round(time.time() - t0, 1), flush=True)

def mpair_mode(C, part, nparts, drop):
    t0 = time.time(); mod = 3 ** (C + 1); Ls, sub, cont = lattices(C)
    n = nfail = nt = nz = 0; ex = []
    for t_, d in enumerate(admissible_types(C)):
        if t_ % nparts != part: continue
        nt += 1; MM = MixedC(d, mod, drop); P = pairs_for(j0_of(d[0], C), Ls, sub, cont)
        for r in range(S + 1):
            for A in itertools.combinations(range(S), r):
                A = set(A)
                G = [to_gens(Ls[i], A, S, C, mod) for i in range(len(Ls))]
                for i0, it in P:
                    ok, nzs = MM.check({('L', 0): G[i0], ('L', 1): G[it], ('L', 2): G[it]}); n += 1; nz += nzs
                    if not ok:
                        nfail += 1
                        if len(ex) < 3: ex.append((d, sorted(A), Ls[i0], Ls[it]))
    print("MPAIR C", C, "part", part, "of", nparts, "drop", sorted(drop), "types", nt, "configs", n, "sigma!=0", nz,
          "FAILING", nfail, ex, "sec", round(time.time() - t0, 1), flush=True)
    return nfail

def in_family(Lc0, Lctop, A, C, d0c):
    """the pair (given as generators mod 3^(C+1) in Z^3 coordinates) lies in the enumerated family"""
    mod = 3 ** (C + 1); b = [3 if h in A else 1 for h in range(S)]
    K3 = [np.eye(S, dtype=np.int64)[h] * b[h] for h in range(S)]
    def has(L, V): return hnf_key(list(L) + list(V), S, mod) == hnf_key(list(L), S, mod)
    j0 = j0_of(d0c, C)
    return (has(Lctop, [3 ** C * v for v in K3]) and has(Lc0, list(Lctop)) and has(Lc0, [3 ** j0 * v for v in K3])
            and has(K3, list(Lc0)))

def cross_mode(k, C, N, seed, drop):
    assert 2 <= C <= k - 1
    rng = random.Random(seed); m = 3 ** k
    by = {}; ndiff = ndiv = nout = nctl = 0; cache = {}
    for it in range(N):
        mu = rng.randrange(2, k + 2)                       # 3^mu, capped at 3^k (mu = k+1 means d(0) >= 3^k ... )
        d0 = 3 ** min(mu, k)
        d1 = max(d0, 3 ** k) * rng.choice([1, 3, 9]); d2 = d1 * rng.choice([1, 3, 9])
        d = [d0, d1, d2]
        A = {h for h in range(S) if rng.random() < 0.5}
        K = rand_chain(S, k, A, rng, bias=0.6 if it % 2 else 0.2)
        c = depth(K, A, S, k)
        st = by.setdefault(c, [0, 0, 0, 0]); st[0] += 1
        dcc = cut(d, 3 ** (C + 1))
        if c > C:                                          # control: the family test must be able to say no
            Kc = {e: [v % 3 ** (C + 1) for v in K[e]] for e in K}
            nctl += not in_family(Kc[gcd(m, d[0])], Kc[m], A, C, dcc[0])
            continue
        key = tuple(d)
        if key not in cache:
            dc = cut(d, 3 ** (C + 1))
            cache[key] = (Model(d, m, drop), MixedC(dc, 3 ** (C + 1), drop), dc)
        M, MM, dc = cache[key]
        Kc = {e: [v % 3 ** (C + 1) for v in K[e]] for e in K}
        L0 = Kc[gcd(m, d[0])]; Lt = Kc[m]
        assert gcd(m, d[1]) == m and gcd(m, d[2]) == m
        if not in_family(L0, Lt, A, C, dc[0]): nout += 1
        if not drop:
            Sg = sigma_gens(M, K)
            if any(int(x) % 3 ** (k - C - 1) for g in Sg for x in g): ndiv += 1
        a, _ = M.check(K)
        b, _ = MM.check({('L', 0): L0, ('L', 1): Lt, ('L', 2): Lt})
        st[1] += 1; st[2] += (not a); st[3] += (a != b); ndiff += (a != b)
    print("PCROSS k", k, "C", C, "N", N, "seed", seed, "drop", sorted(drop),
          "by depth {c: [chains, compared, full-failing, DIFFERENT]}", dict(sorted(by.items())),
          "OUTSIDE-FAMILY", nout, "control: depth>C outside family", nctl, "sigma-not-divisible", ndiv, "DIFFERENT", ndiff, flush=True)
    return ndiff + ndiv + nout

if __name__ == '__main__':
    md = sys.argv[1]
    if md == 'count':
        count_mode(int(sys.argv[2])); sys.exit(0)
    if md == 'mpair':
        C, part, nparts = map(int, sys.argv[2:5])
        drop = sys.argv[5].split(',') if len(sys.argv) > 5 and sys.argv[5] else ()
        f = mpair_mode(C, part, nparts, drop); sys.exit(0 if drop else (1 if f else 0))
    if md == 'cross':
        k, C, N, seed = map(int, sys.argv[2:6])
        drop = sys.argv[6].split(',') if len(sys.argv) > 6 and sys.argv[6] else ()
        f = cross_mode(k, C, N, seed, drop); sys.exit(0 if drop else (1 if f else 0))
    sys.exit(2)
