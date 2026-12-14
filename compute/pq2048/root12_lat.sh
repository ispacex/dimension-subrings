#!/bin/bash
# MATH-40: the lattice (variant B, ../pq1024/latb/magnus_pres.py, as stage L of run_rank.sh) on all candidates of the root step
# to 2^10 of ranks 5 and 6 at 2^12 (BOINC batches 244/245 with the agreed replicas), with the completeness check before it.
# This is the script of kimmy/tm/20261214-101608-m40-root12-lat-95953ec, taken out of the job's command (wiki 703 §4); there
# the four AUTK pieces were embedded as base64, here they are read from AUTKDIR. Other differences from the job, none of which
# changes a result: the completeness check runs inside pqrun.sh with the rest; no $JOB_ROOT/progress file; the job's own
# summary block (which died with a TypeError after rank 5) is root12_latsum.py; the hash of c_r6_0355 is checked, not only printed.
#
#   root12_lat.sh R S AUTKDIR MAN5 MAN6      (inside ./pqrun.sh; needs python with numpy, GAP as $GAP)
#
# R        work directory (fixed, so that a retry resumes: a part with a complete output is skipped)
# S        the rerun directory of collect.sh (S/run244/C, S/run245/C: agreed pieces; S/res/c_r6_0355.txt)
# AUTKDIR  the result files c_r6_0483/0484/0490/0492.txt of the AUTK run (ax42/tm/20261214-040904-…-c980b90)
# MAN5/6   the BOINC manifests /srv/boinc-inputs/ds12-root-r{5,6}-v1/*.manifest
# Then: root12_latsum.py R $JOB_CACHE (summary, pilot comparison, negative controls).
set -u
R=$(realpath -m "$1"); S=$(realpath "$2"); AUTKDIR=$(realpath "$3"); MAN5=$4; MAN6=$5   # absolute: the script cds below
mkdir -p $R; rm -rf $R/C5 $R/C6; mkdir -p $R/C5 $R/C6
cp $S/run244/C/c_r5_* $R/C5/; cp $S/run245/C/c_r6_* $R/C6/
split_res() { # result file -> C dir (as collect.sh)
  b=$(basename $1 .txt); sed -n 's/^# stat //p' $1 > $2/$b.json
  awk '/^# candidates /{s=1; next} /^# dump /{s=0} /^# end$/{s=0} s' $1 > $2/$b.jsonl; }
h=$(grep -v '^# code' $S/res/c_r6_0355.txt | sha256sum | cut -c1-64); echo "0355 without code: $h"
[ "$h" = 386e9a84894fde26b8df467a8cc15fa13483e7b93e08c5439041669ac3f24099 ] || { echo "c_r6_0355 sha256 (without # code) FAILED"; exit 1; }
split_res $S/res/c_r6_0355.txt $R/C6
( cd $AUTKDIR && sha256sum -c - <<'SHA'
8250062f577cada34f666a5f515a2d75ad4fbcd7f894168a3904f213ccb6367c  c_r6_0483.txt
87a4cc72480d83bab837d32bada444d06db0b91de65bfe71cab85c7c7ba3056b  c_r6_0484.txt
888dd77f87293169719a923e831055f9f22094be62a3e85706236216dc1bc6eb  c_r6_0490.txt
eeaed711cc6ef76ac28266814eba1cdae47502e998f97a1fbcce1cf1b5fe0c85  c_r6_0492.txt
SHA
) || { echo "AUTK files sha256 FAILED"; exit 1; }
for p in 0483 0484 0490 0492; do split_res $AUTKDIR/c_r6_$p.txt $R/C6; done
# completeness, before the lattice: pieces = manifest, calls[2^10] = dump lines, candidate lines = stat counts
python - $R $MAN5 $MAN6 <<'PY' || exit 1
import json, sys, os, glob
R, man5, man6 = sys.argv[1:4]
ok = True
for rank, man, nvert in ((5, man5, 62503), (6, man6, 4998)):
    want = sorted(l.split('\t')[0] for l in open(man) if l.strip() and not l.startswith('#'))
    have = sorted(os.path.basename(f)[:-5] for f in glob.glob(f"{R}/C{rank}/*.json"))
    calls = cand = lines = 0; bad = []
    for n in have:
        st = json.load(open(f"{R}/C{rank}/{n}.json"))
        if (st["rank"], st["nmax"], st["logq"], st["covermax"]) != (rank, 11, 12, 11): bad.append(n)
        calls += st["calls"][9]
        c = sum(st["cand"]); cand += c
        k = sum(1 for _ in open(f"{R}/C{rank}/{n}.jsonl")); lines += k
        if k != c: bad.append(n + ":lines")
    r = {"rank": rank, "pieces": len(have), "manifest": len(want), "names_equal": have == want,
         "calls_2^10": calls, "dump_lines": nvert, "cand_stat": cand, "cand_lines": lines, "bad": bad[:10]}
    print("COMPLETE", json.dumps(r))
    ok &= have == want and calls == nvert and cand == lines and not bad
print("completeness", "ok" if ok else "FAILED"); sys.exit(0 if ok else 1)
PY
for r in 5 6; do ( cd $R/C$r && ls c_r${r}_*.jsonl | sort | xargs cat ) > $R/cand$r.jsonl; wc -l $R/cand$r.jsonl; done
LJ=${LJ:-6}
cd "$(dirname "$0")"
for r in 5 6; do mkdir -p $R/L$r; ( cd $R/L$r && rm -f part_*.jsonl && split -l 10000 -d -a 3 --additional-suffix=.jsonl $R/cand$r.jsonl part_ ); done
for r in 5 6; do for p in $R/L$r/part_*.jsonl; do b=${p%.jsonl}.b
  if [ -s $b ] && [ $(wc -l < $b) -eq $(wc -l < $p) ]; then continue; fi
  s=$(date +%s)
  printf '%s\n' "INFILE:=\"$p\";; OUTFILE:=\"${p%.jsonl}.full\";;" | cat - expand_compact.g | $GAP -q -b -o 2500m --quitonbreak || { echo "expand failed $p"; exit 1; }
  [ $(wc -l < ${p%.jsonl}.full) -eq $(wc -l < $p) ] || { echo "expand lines differ $p"; exit 1; }
  ( cd ../pq1024/latb && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python magnus_pres.py --jobs $LJ < ${p%.jsonl}.full > $b.tmp 2> ${p%.jsonl}.log ) || { echo "lattice failed $p"; tail ${p%.jsonl}.log; exit 1; }
  mv $b.tmp $b; rm -f ${p%.jsonl}.full
  echo "$(basename $p) rank $r lines $(wc -l < $p) sec $(( $(date +%s) - s ))"; done; done
for r in 5 6; do cat $R/L$r/part_*.b > $R/b$r.jsonl; done
sha256sum $R/b5.jsonl $R/b6.jsonl
