"""est_pieces.py OUT — the estimate from a sample_pieces.sh sample: per kind of piece of B (ordinary, deferred,
id-range) the wall seconds per piece (id-range: per id) of the pieces done, and the number killed at the time limit
(their cost is at least the limit: the estimate is then a lower bound, said so); scaled to the counts of the run.
Stage C: per sampled piece with a dump, its dump size and the seconds per dumped vertex of its C sample; C's total is
(dumped vertices per piece) x (seconds per vertex) x (pieces), per kind.  Also candidates and parents of order
2^(LOGQ-1) per piece, scaled the same way.  One core: seconds are wall seconds of a one-process GAP."""
import json, os, statistics, sys
out = sys.argv[1]
man = json.load(open(os.path.join(out, "manifest.json")))
rc = {}
for l in open(os.path.join(out, "time.txt")):
    n, _, r, _, s = l.split(); rc[n] = (int(r), int(s))
def stat(n):
    f = os.path.join(out, "p", n + ".json")
    return json.load(open(f)) if os.path.exists(f) else None
def nlines(f): return sum(1 for _ in open(f)) if os.path.exists(f) else 0
kinds = {"ordinary": man["ordinary"], "deferred": man["deferred"], "idrange": man["idrange"]}
tot_b = tot_c = 0.0; lower = False; rows = []
for kind, count in kinds.items():
    ps = [p[0] for p in man["pieces"] if p[1] == kind]
    if not ps: continue
    done = [n for n in ps if rc.get(n, (None,))[0] == 0 and stat(n)]
    killed = [n for n in ps if rc.get(n, (None,))[0] in (124, 137)]
    failed = [n for n in ps if n not in done and n not in killed]
    unit = lambda n: 1
    if kind == "idrange":
        ids = lambda n: (lambda r: r["ids"][1] - r["ids"][0] + 1)(json.loads(open(os.path.join(out, "p", n)).readline()))
        units = man["idrange_ids"]; unit = ids
    else: units = count
    secs = [rc[n][1] for n in done] + [rc[n][1] for n in killed]
    u = sum(unit(n) for n in done + killed) or 1
    per = sum(secs) / u
    tb = per * units; tot_b += tb; lower |= bool(killed)
    cand = sum(sum(stat(n).get("cand", [])) for n in done) / max(1, sum(unit(n) for n in done)) * units
    # stage C from the dumps
    cv = []
    for n in done:
        dn = nlines(os.path.join(out, "p", n + ".dump"))
        if not dn: cv.append((0, 0.0, False)); continue
        k = nlines(os.path.join(out, "p", "c" + n)); r_ = rc.get("c" + n)
        if not r_: continue
        cv.append((dn, r_[1] / max(1, k), r_[0] in (124, 137)))
        lower |= r_[0] in (124, 137)
    # id-range pieces walk their own subtrees (no dump): C is only for ordinary and deferred pieces, per piece
    tc = sum(dn * s for dn, s, _ in cv) / len(cv) * count if cv and kind != "idrange" else 0.0
    tot_c += tc
    rows.append((kind, count, units, len(ps), len(done), len(killed), len(failed),
                 statistics.median(secs) if secs else 0, max(secs) if secs else 0, tb / 3600, tc / 3600, cand))
print(f"{'kind':9s} {'pieces':>8s} {'units':>9s} {'sample':>6s} {'done':>5s} {'killed':>6s} {'failed':>6s} {'med s':>7s} {'max s':>7s} {'B CPU-h':>9s} {'C CPU-h':>9s} {'cand':>8s}")
for r in rows: print(f"{r[0]:9s} {r[1]:8d} {r[2]:9d} {r[3]:6d} {r[4]:5d} {r[5]:6d} {r[6]:6d} {r[7]:7.0f} {r[8]:7.0f} {r[9]:9.1f} {r[10]:9.1f} {r[11]:8.0f}")
print(f"total B {tot_b / 3600:.1f} CPU-h, C {tot_c / 3600:.1f} CPU-h = {(tot_b + tot_c) / 86400:.1f} CPU-days" + (" (LOWER BOUND: pieces killed at the limit)" if lower else ""))
print("left out (roots to order 2^(LOGQ-2), not for pq):", man["roots_left_out"])
