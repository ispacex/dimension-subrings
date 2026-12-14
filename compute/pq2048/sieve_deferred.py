#!/usr/bin/env python3
"""sieve_deferred.py [--closed] OUTDIR — the step sieve (README "The step sieve", Theorem S) across the deferred pieces of a
run_rank.sh run: the pieces B/in_dNNNNN are single steps {"order","code","steps":[s]} of a vertex; when a FINISHED
piece (stat file present) of the same vertex with a smaller step t has no alive child — at its level k + t the
counters vert, thmA, thmA1, thmB, tah19, tahV are all 0 (a child cut by (G_N) or rejected for class / gamma_3 is
not alive; THMA, THMA1, THMB, TAH19, TAHV drops count as alive, as in tree.g) — then no larger step of that vertex has an
alive child, and its pieces give no kept vertex, no parent and no candidate.  Prints those pieces (open or not)
with the piece that closes them; writes nothing.  For a closed piece that is done, it also checks what the theorem
says: no kept vertex (vert, par, cand all 0), empty candidate and dump files; a violation is printed as VIOLATION
and makes the exit status 1.  Id-range pieces ("ids") are left out: they list only part of
a step.  --closed: print only the ids of the closed pieces (dNNNNN, one a line; the rest to stderr), for
run_rank.sh with PQ2048_SIEVE=1."""
import json, os, re, sys
from math import log2

args = sys.argv[1:]
closed = "--closed" in args
args = [a for a in args if a != "--closed"]
out = args[0]
info = (lambda *a: print(*a, file=sys.stderr)) if closed else print
B = os.path.join(out, "B")
by = {}
for f in sorted(os.listdir(B)):
    m = re.fullmatch(r"in_(d\d+)", f)
    if not m:
        continue
    line = open(os.path.join(B, f)).read().strip()
    if not line:
        continue
    d = json.loads(line)
    if "ids" in d or "steps" not in d or len(d["steps"]) != 1:
        continue
    by.setdefault((d["order"], d["code"]), []).append((d["steps"][0], m.group(1)))

def alive_at(stat, lev):
    tot = 0
    for key in ("vert", "thmA", "thmA1", "thmB", "tah19", "tahV"):   # tahV: dropped by TAHV before (G_N), alive
        a = stat.get(key, [])
        if len(a) >= lev:          # TR_List: position lev (1-based) is the order 2^lev
            tot += a[lev - 1]
    return tot

n = bad = ndone = 0
for (order, code), pieces in sorted(by.items()):
    k = int(log2(order))
    dead = None
    for s, p in sorted(pieces):
        sf = os.path.join(B, f"b_{p}.json")
        if dead is not None:
            n += 1
            state = "done" if os.path.exists(sf) and os.path.getsize(sf) > 0 else "OPEN"
            if closed: print(p)
            info(f"{p} (order {order}, code {code}, step {s}, {state}): closed by {dead[1]} (step {dead[0]}: no alive child)")
            if state == "done":
                st = json.load(open(sf))
                files = [os.path.join(B, f"{x}_{p}.jsonl") for x in ("b", "dump")]
                if any(sum(st.get(key, [])) for key in ("vert", "par", "cand")) or any(
                        os.path.exists(f) and os.path.getsize(f) > 0 for f in files):
                    bad += 1
                    info(f"  VIOLATION: {p} has kept vertices or output")
                else:
                    ndone += 1
            continue
        if os.path.exists(sf) and os.path.getsize(sf) > 0 and alive_at(json.load(open(sf)), k + s) == 0:
            dead = (s, p)
info(f"{n} deferred pieces closed by the step sieve; of the done ones {ndone} empty as the theorem says, {bad} violations")
sys.exit(1 if bad else 0)
