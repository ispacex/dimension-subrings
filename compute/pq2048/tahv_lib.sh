#!/bin/bash
# tahv_lib.sh KEPT D OUT PAR TLIM BATCH — the LIBROOT step 2^D -> 512 at LOGQ=12 with Tahara's rule on subtrees: only the
# ids of KEPT (tahv_scan.g lines of rank D from a scan over the WHOLE range CH_RANGE512 of that rank: the groups TAHV keeps;
# all others it drops at once; README: rank 5 ids 420515-421195, rank 6 ids 7532393-7532418) walked, as id-range
# pieces {"order":2^D,"code":..,"steps":[9-D],"ids":[i,i]}, BATCH ids per tree.g process, PAR at a time, TLIM s each.
# Flags from the environment (the run's + PQ2048_TAHV=1).  OUT/p/*.json stat files, OUT/sum.json the level sums.
kept=$1 D=$2 out=$3 par=$4 tlim=$5 batch=$6; mkdir -p "$out/p"; here=$(cd "$(dirname "$0")" && pwd); GAP=${GAP:-gap}
code=$(echo 'Print(CodePcGroup(ElementaryAbelianGroup(2^'$D')), "\n");' | "$GAP" -q -b)
grep -o '"id":[0-9]*' "$kept" | grep -o '[0-9]*' | sort -n | awk -v o=$((1 << D)) -v c="$code" -v s=$((9 - D)) \
  '{print "{\"order\":" o ",\"code\":" c ",\"steps\":[" s "],\"ids\":[" $1 "," $1 "]}"}' > "$out/start.jsonl"
split -l "$batch" -a 4 -d "$out/start.jsonl" "$out/p/in_"
export here out tlim D GAP
ls "$out/p" | grep '^in_' | sed 's/^in_//' | xargs -P "$par" -I{} bash -c '
  [ -s "$out/p/b_{}.json" ] && exit 0; mkdir -p "$out/p/t_{}"; s=$(date +%s)
  ( cd "$here" && printf "%s\n" "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=11;; LOGQ:=12;; COVERMAX:=11;; STARTFILE:=\"$out/p/in_{}\";; STATFILE:=\"$out/p/b_{}.json\";; OUTFILE:=\"$out/p/b_{}.jsonl\";; PARFILE:=\"$out/p/par_{}.jsonl\";;" \
    | cat - tree.g | TMPDIR="$out/p/t_{}" timeout -k 10 "$tlim" "$GAP" -q -b -o 3g --quitonbreak > "$out/p/b_{}.log" 2>&1 )
  echo "{} rc $? sec $(( $(date +%s) - s ))" >> "$out/time.txt"; rm -rf "$out/p/t_{}"'
python3 - "$out" <<'PY'
import json, glob, sys, os
out = sys.argv[1]; S = {}
fs = sorted(glob.glob(os.path.join(out, "p", "b_*.json")))
for f in fs:
    r = json.load(open(f))
    for k, v in r.items():
        if isinstance(v, list):
            a = S.setdefault(k, [])
            a += [0] * (len(v) - len(a))
            for i, x in enumerate(v): a[i] += x
ms = {k: round(sum(v) / 3.6e6, 2) for k, v in S.items() if k.startswith("ms_")}
n = len(open(os.path.join(out, "start.jsonl")).readlines())
nb = len(glob.glob(os.path.join(out, "p", "in_*")))
cands = sum(1 for f in glob.glob(os.path.join(out, "p", "b_*.jsonl")) for l in open(f) if '"order":4096' in l)
res = {"ids": n, "batches": nb, "finished": len(fs), "cpu_h": ms, "levels": S, "cand4096_lines": cands}
json.dump(res, open(os.path.join(out, "sum.json"), "w")); print(json.dumps(res))
PY
grep -v "rc 0" "$out/time.txt" | head
