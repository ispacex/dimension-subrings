#!/bin/bash
# tahv_piece_check.sh RUNDIR OUT TLIM ID... — Tahara's rule on subtrees (PQ2048_TAHV) on finished pieces of a run_rank.sh
# run (RUNDIR/$SUB/in_ID with its b_ID.json/.jsonl, COMPACT; SUB=B by default, SUB=C: c_ID.json/.jsonl of Cin/c_ID): each piece walked again with TAHV (flags from the environment,
# give the run's own), at most TLIM s.  Expected: the new candidates are exactly the old ones whose Q_ab has >= 2
# invariants >= 4 (tahv_filter.g; order, code, involution), and the old ones of order 2^LOGQ all kept.  Read-only on RUNDIR.
run=$1 out=$2 tlim=$3; shift 3; SUB=${SUB:-B}; if [ "$SUB" = C ]; then I=Cin/c_ R=C/c_; else I=B/in_ R=B/b_; fi; mkdir -p "$out"; here=$(cd "$(dirname "$0")" && pwd); GAP=${GAP:-gap}
eval "$(python3 -c "import json,sys; a=json.load(open(sys.argv[1])); print(f'D={a[\"rank\"]} LOGQ={a[\"logq\"]} COVERMAX={a[\"covermax\"]}')" "$run/${R}$1.json")"
filt() { ( cd "$here" && printf '%s\n' "INF:=\"$1\";; OUTF:=\"$2\";; FILTER:=$3;;" | cat - tahv_filter.g | "$GAP" -q -b -o 2g --quitonbreak ) && sort -o "$2" "$2"; }
for id in "$@"; do
  b=$out/t_$id; mkdir -p "$b.tmp"; s=$(date +%s)
  ( cd "$here" && printf '%s\n' "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=$((LOGQ - 1));; LOGQ:=$LOGQ;; COVERMAX:=$COVERMAX;; STARTFILE:=\"$run/${I}$id\";; STATFILE:=\"$b.json\";; OUTFILE:=\"$b.jsonl\";;" \
    | cat - tree.g | PQ2048_TAHV=1 TMPDIR="$b.tmp" timeout -k 10 "$tlim" "$GAP" -q -b -o 3g --quitonbreak > "$b.log" 2>&1 )
  rc=$?; rm -rf "$b.tmp"; sec=$(( $(date +%s) - s ))
  if [ ! -s "$b.json" ]; then echo "$id: rc $rc sec $sec NO RESULT"; continue; fi
  filt "$run/${R}$id.jsonl" "$b.oldf" true; filt "$run/${R}$id.jsonl" "$b.oldu" false; filt "$b.jsonl" "$b.new" false
  o=$((1 << LOGQ)); v=SAME; cmp -s "$b.oldf" "$b.new" || v=DIFFERENT; w=SAME; cmp -s <(grep "^$o " "$b.oldu") <(grep "^$o " "$b.new") || w=DIFFERENT
  python3 - "$run/${R}$id.json" "$b.json" "$id" "$rc" "$sec" "$v" "$w" "$(wc -l < "$b.oldu")" "$(wc -l < "$b.oldf")" "$(wc -l < "$b.new")" <<'PY'
import json, sys
x, y = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
ms = lambda r: sum(sum(v) for k, v in r.items() if k.startswith("ms_"))
print(f"{sys.argv[3]}: rc {sys.argv[4]} sec {sys.argv[5]} cands old {sys.argv[8]} old-filtered {sys.argv[9]} new {sys.argv[10]}: {sys.argv[6]}; order 2^LOGQ: {sys.argv[7]};",
      "ms", ms(x), "->", ms(y), "; vert", x["vert"], "->", y["vert"], "; tahV", y.get("tahV"), "tahV0", y.get("tahV0"))
PY
done
