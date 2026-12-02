#!/bin/bash
# sample_pieces.sh OUTDIR OUT PAR TLIM SEED NORD NDEF NLIB [NCV] — cost estimate of stage B (and C) of a run_rank.sh run
# split but not run (STOP_AFTER_A=1): a random sample (python random, SEED) of NORD ordinary pieces (B/in_NNNN), NDEF
# deferred steps without "ids" and NLIB id-range (LIBROOT) pieces among the lines of A/defer.jsonl and B/in.jsonl —
# read from those files, not from the B/in_* pieces, so a truncated split does not bias it — each walked as run_rank.sh
# walks a piece of B (DUMPLEVEL L2 unless an id range), PAR at a time, at most TLIM seconds each; then, for each
# sampled piece with a dump, NCV (default 40) random dumped vertices of it walked as stage C (one process per piece,
# TLIM).  The deferred steps to the order 2^(LOGQ-2) of the elementary root itself (the roots of Theorems A/A1, not for
# pq) are left out and counted.  The run's parameters: D from OUTDIR/A/a.json ("rank"), LOGQ, COVERMAX from it too,
# L2 (default 9), COMPACT (default true), and the PQ2048_* flags in the environment (give the run's own).
# OUT/sample.txt: per piece rc, seconds, the stat; est_pieces.py makes the estimate.  Run under pqrun.sh, GAP = $GAP.
here=$(cd "$(dirname "$0")" && pwd)
run=$1 out=$2 par=$3 tlim=$4 seed=$5 nord=$6 ndef=$7 nlib=$8 ncv=${9:-40}; mkdir -p "$out/p"
eval "$(python3 -c "import json,sys; a=json.load(open(sys.argv[1])); print(f'D={a[\"rank\"]} LOGQ={a[\"logq\"]} COVERMAX={a[\"covermax\"]}')" "$run/A/a.json")"
L2=${L2:-9}; COMPACT=${COMPACT:-true}; BCHUNK=${BCHUNK:-20}
export here out tlim D LOGQ COVERMAX L2 COMPACT GAP=${GAP:-gap} GAPMEM=${GAPMEM:-2500m}
python3 - "$run" "$seed" "$nord" "$ndef" "$nlib" "$L2" "$LOGQ" "$BCHUNK" "$out" <<'PY'
import json, os, random, sys
run, seed, nord, ndef, nlib, l2, logq, bchunk, out = sys.argv[1], *map(int, sys.argv[2:9]), sys.argv[9]
lim = 1 << l2
dump = [l for l in open(os.path.join(run, "A", "dump.jsonl")) if json.loads(l)["order"] < lim]
ordp = [dump[i:i + bchunk] for i in range(0, len(dump), bchunk)]
dfr, lib, roots = [], [], []
for l in open(os.path.join(run, "A", "defer.jsonl")):
    r = json.loads(l)
    (lib if "ids" in r else dfr).append(l)
# a root's own step to order 2^(logq-2): the vertex is the elementary abelian root 2^D, i.e. the smallest order in defer.jsonl
o0 = min(json.loads(l)["order"] for l in dfr + lib) if dfr + lib else 0
roots = [l for l in dfr if json.loads(l)["order"] == o0 and (o0.bit_length() - 1) + json.loads(l)["steps"][0] == logq - 2]
dfr = [l for l in dfr if l not in roots]
r = random.Random(seed)
pick = lambda a, n: sorted(r.sample(range(len(a)), min(n, len(a))))
man = {"ordinary": len(ordp), "ordinary_vertices": len(dump), "deferred": len(dfr), "idrange": len(lib),
       "idrange_ids": sum(json.loads(l)["ids"][1] - json.loads(l)["ids"][0] + 1 for l in lib),
       "roots_left_out": [json.loads(l) for l in roots], "pieces": []}
for k in pick(ordp, nord):
    n = f"o{k:06d}"; open(os.path.join(out, "p", n), "w").writelines(ordp[k]); man["pieces"].append([n, "ordinary"])
for k in pick(dfr, ndef):
    n = f"d{k:07d}"; open(os.path.join(out, "p", n), "w").write(dfr[k]); man["pieces"].append([n, "deferred"])
for k in pick(lib, nlib):
    n = f"l{k:07d}"; open(os.path.join(out, "p", n), "w").write(lib[k]); man["pieces"].append([n, "idrange"])
json.dump(man, open(os.path.join(out, "manifest.json"), "w"))
print(json.dumps({k: v for k, v in man.items() if k != "pieces"}))
PY
walk() { # IN NAME DUMP? — one tree.g process on IN into $out/p/NAME.*
  dl=""; [ "$3" = 1 ] && dl="DUMPLEVEL:=$L2;; DUMPFILE:=\"$out/p/$2.dump\";;"
  mkdir -p "$out/p/$2.tmp"; s=$(date +%s)
  ( cd "$here" && printf '%s\n' "D:=$D;; STEPRULES:=true;; COMPACT:=$COMPACT;; NMAX:=$((LOGQ - 1));; LOGQ:=$LOGQ;; COVERMAX:=$COVERMAX;; STARTFILE:=\"$1\";; $dl STATFILE:=\"$out/p/$2.json\";; OUTFILE:=\"$out/p/$2.jsonl\";; PARFILE:=\"$out/p/$2.par\";;" \
    | cat - tree.g | TMPDIR="$out/p/$2.tmp" timeout -k 10 "$tlim" "$GAP" -q -b -o "$GAPMEM" --quitonbreak > "$out/p/$2.log" 2>&1 )
  rc=$?; rm -rf "$out/p/$2.tmp"
  echo "$2 rc $rc sec $(( $(date +%s) - s ))" >> "$out/time.txt"
}
one() { n=$1; [ -s "$out/p/$n.json" ] && return 0; d=1; grep -q '"ids"' "$out/p/$n" && d=0; walk "$out/p/$n" "$n" "$d"; }
cvs() { # the C sample of piece N: NCV random dumped vertices
  n=$1; [ -s "$out/p/$n.dump" ] || return 0; [ -s "$out/p/c$n.json" ] && return 0
  python3 -c "import random,sys; L=open(sys.argv[1]).readlines(); r=random.Random(sys.argv[3]); open(sys.argv[2],'w').writelines(r.sample(L, min(int(sys.argv[4]), len(L))))" \
    "$out/p/$n.dump" "$out/p/c$n" "$n" "$ncv"
  walk "$out/p/c$n" "c$n" 0
}
export -f walk one cvs; export ncv
python3 -c "import json,sys; [print(p[0]) for p in json.load(open(sys.argv[1]))['pieces']]" "$out/manifest.json" > "$out/names.txt"
xargs -P "$par" -I{} bash -c 'one {}' < "$out/names.txt"
xargs -P "$par" -I{} bash -c 'cvs {}' < "$out/names.txt"
python3 "$here/est_pieces.py" "$out" | tee "$out/estimate.txt"
