"""rank_sum.py [--check] [--no-a] OUTDIR [LOGQ] — the sums of a run_rank.sh run.

Adds the stat files of the pieces A/a, B/b_*, C/c_* by level, writes the candidates of order
Q = 2^LOGQ of all pieces renumbered 1, 2, ... into OUTDIR/cQ.jsonl (when it is not there yet) and, if
OUTDIR/bQ.jsonl (the lattice) exists, counts its answers at n = 4 and 5.  Prints JSON.
LOGQ is read from the stat files ("logq"); all must agree, and with LOGQ when it is given.  A stat file
with covermax < nmax whose par[2^nmax] is not 0 is an error: its parents of order 2^nmax were never
searched (the 2^12 runs before MATH-40, 30.11.2026, had covermax 10; the order of cQ was 2048 then).
--check: only these checks (exit 1 on a failure), nothing written.  --no-a: leave A/a out (the BIDS=only
run of run_rank.sh: its stage A is counted by the BIDS=skip run).
"""
import glob
import json
import os
import re
import sys

args = sys.argv[1:]
check = "--check" in args
noa = "--no-a" in args
args = [a for a in args if a not in ("--check", "--no-a")]
out = args[0]
stats = ([] if noa else [os.path.join(out, "A", "a.json")]) + sorted(glob.glob(os.path.join(out, "B", "b_*.json"))) \
    + sorted(glob.glob(os.path.join(out, "C", "c_*.json")))
tot = {}
pieces = 0
logqs = set()
bad = []
for f in stats:
    if not os.path.exists(f) or os.path.getsize(f) == 0:
        continue
    pieces += 1
    s = json.load(open(f))
    logqs.add(s.get("logq"))
    nmax, cm = s.get("nmax"), s.get("covermax")
    if nmax is not None and cm is not None and cm < nmax and (s.get("par", []) + [0] * nmax)[nmax - 1] > 0:
        bad.append(f"{f}: covermax {cm} < nmax {nmax} with {s['par'][nmax - 1]} parents of order 2^{nmax}")
    for k, v in s.items():
        if isinstance(v, list):
            t = tot.setdefault(k, [])
            t.extend([0] * (len(v) - len(t)))
            for i, x in enumerate(v):
                t[i] += x
if len(logqs) > 1:
    bad.append(f"stat files with different logq: {sorted(map(str, logqs))}")
logq = next(iter(logqs)) if len(logqs) == 1 else None
if len(args) > 1:
    if logq is not None and int(args[1]) != logq:
        bad.append(f"LOGQ {args[1]} given, the stat files have {logq}")
    logq = int(args[1])
if logq is None:
    logq = 11
for b in bad[:20]:
    print("rank_sum.py:", b, file=sys.stderr)
if bad:
    print(f"rank_sum.py: {len(bad)} problems", file=sys.stderr)
    sys.exit(1)
if check:
    sys.exit(0)
Q = 1 << logq
cand_files = [f[:-5] + ".jsonl" for f in stats if os.path.exists(f)]
c2048 = os.path.join(out, f"c{Q}.jsonl")
if not os.path.exists(c2048):
    n = 0
    with open(c2048 + ".tmp", "w") as o:
        for f in cand_files:
            if not os.path.exists(f):
                continue
            for line in open(f):
                if f'"order":{Q},' not in line:
                    continue
                n += 1
                o.write(re.sub(r'"id":\d+', f'"id":{n}', line, count=1))
    os.rename(c2048 + ".tmp", c2048)
res = {"pieces": pieces, "levels": tot,
       f"candidates_{Q}": sum(1 for _ in open(c2048)),
       "cpu_h": {k: round(sum(v) / 3.6e6, 2) for k, v in tot.items() if k.startswith("ms_")}}
lat = os.path.join(out, f"b{Q}.jsonl")
if os.path.exists(lat):
    a = {"lines": 0, "D4_eq_1": 0, "D5_eq_1": 0, "all_equal": 0}
    for line in open(lat):
        r = json.loads(line)
        a["lines"] += 1
        lv = {x["n"]: x for x in r["levels"]}
        a["D4_eq_1"] += lv.get(4, {}).get("Dn_order") == 1
        a["D5_eq_1"] += lv.get(5, {}).get("Dn_order") == 1
        a["all_equal"] += all(x["equal"] for x in r["levels"])
    res["lattice"] = a
json.dump(res, sys.stdout)
print()
