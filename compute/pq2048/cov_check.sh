#!/bin/bash
# cov_check.sh RUN OUT PAR PIECE... — pieces of a 2^12 run_rank.sh run (RUN, made with COVERMAX 10) walked again with
# COVERMAX = 11 (and whatever PQ2048_* flags are in the environment, e.g. the run's ones plus PQ2048_SIEVE=1), PAR at a
# time, into OUT; per piece compared with the old result: the candidate lines of order <= 2^11 (compact lines, "id"
# left out: the new ones of order 2^12 take ids in between), the dump (sorted), and the counters vert, par, skipped,
# noexp, and cand, fallback up to order 2^11 (the old run searched nothing above).  Also: the new candidates of order
# 2^12, and that PARFILE has exactly par[11] lines.  PIECE: B/ID (input RUN/B/in_ID, DUMPLEVEL 9 unless an id-range
# piece) or C/ID (input RUN/Cin/ID).  The time per piece goes to OUT/time.txt.  Exit 1 on a difference.
# Run under pqrun.sh (with PQ2048_GZ=1 for GZ), GAP = $GAP.
here=$(cd "$(dirname "$0")" && pwd)
run=$1 out=$2 par=$3; shift 3; mkdir -p "$out"
export here run out GAP=${GAP:-gap} GAPMEM=${GAPMEM:-2500m}
one() {
  st=${1%%/*} id=${1#*/} w=$out/${1//\//_}
  case $st in B) in=$run/B/in_$id ref=$run/B/b_$id dl="DUMPLEVEL:=9;; DUMPFILE:=\"$w.dump\";;"
                 grep -q '"ids"' "$in" && dl="";;
              C) in=$run/Cin/$id ref=$run/C/$id dl="";;
              *) echo "$1: B/ID or C/ID"; return 1;; esac
  [ -s "$ref.json" ] || { echo "$1: no old result $ref.json"; return 1; }
  [ -s "$w.json" ] && return 0
  mkdir -p "$w.tmp"; s=$(date +%s)
  ( cd "$here" && printf '%s\n' "D:=4;; STEPRULES:=true;; COMPACT:=true;; NMAX:=11;; LOGQ:=12;; COVERMAX:=11;; STARTFILE:=\"$in\";; $dl STATFILE:=\"$w.json\";; OUTFILE:=\"$w.jsonl\";; PARFILE:=\"$w.par\";;" \
    | cat - tree.g | TMPDIR="$w.tmp" "$GAP" -q -b -o "$GAPMEM" --quitonbreak > "$w.log" 2>&1 )
  rc=$?; rm -rf "$w.tmp"
  echo "$1 rc $rc sec $(( $(date +%s) - s ))" >> "$out/time.txt"
}
export -f one
printf '%s\n' "$@" | xargs -P "$par" -I{} bash -c 'one {}'
python3 - "$run" "$out" "$@" <<'PY'
import json, os, re, sys
run, out, pieces = sys.argv[1], sys.argv[2], sys.argv[3:]
def cand(f, maxo):
    if not os.path.exists(f): return []
    r = []
    for l in open(f):
        if not l.strip(): continue
        o = int(re.match(r'\{"order":(\d+),', l).group(1))
        if o <= maxo: r.append(re.sub(r'"id":\d+,', '', l, count=1))
    return r
def lst(s, k, n):
    a = list(s.get(k, []))[:n]; a += [0] * (n - len(a)); return a
bad = 0; new = 0; tot = {"par11": 0, "cand12": 0}
for p in pieces:
    st, i = p.split("/", 1); w = os.path.join(out, p.replace("/", "_"))
    ref = os.path.join(run, "B", "b_" + i) if st == "B" else os.path.join(run, "C", i)
    if not os.path.exists(w + ".json"): print(p, "FAILED: no stat"); bad += 1; continue
    x, y = json.load(open(ref + ".json")), json.load(open(w + ".json"))
    errs = []
    if y.get("covermax") != 11: errs.append(f"covermax {y.get('covermax')}")
    for k in ("vert", "par", "skipped", "noexp"):
        if lst(x, k, 12) != lst(y, k, 12): errs.append(k)
    for k, n in (("cand", 11), ("fallback", 10)):   # index i is order 2^(i+1)
        if lst(x, k, n) != lst(y, k, n): errs.append(k)
    if cand(ref + ".jsonl", 2048) != cand(w + ".jsonl", 2048): errs.append("candidate lines")
    if st == "B":
        d = os.path.join(run, "B", "dump_" + i + ".jsonl")
        a = sorted(open(d)) if os.path.exists(d) else []
        b = sorted(open(w + ".dump")) if os.path.exists(w + ".dump") else []
        if a != b: errs.append("dump")
    np = sum(1 for _ in open(w + ".par")) if os.path.exists(w + ".par") else 0
    p11 = lst(y, "par", 12)[10]
    if np != p11: errs.append(f"PARFILE {np} lines, par[2^11] {p11}")
    c12 = len(cand(w + ".jsonl", 4096)) - len(cand(w + ".jsonl", 2048))
    tot["par11"] += p11; tot["cand12"] += c12
    print(p, "OK" if not errs else "DIFFERENT " + str(errs), "; parents 2^11", p11, "; candidates 2^12", c12,
          "; ms_cover", sum(y.get("ms_cover", [])), "ms_desc", sum(y.get("ms_desc", [])), "(old ms_desc", sum(x.get("ms_desc", [])), ")")
    bad += bool(errs)
print("total", tot, "; pieces", len(pieces), "differing", bad)
sys.exit(1 if bad else 0)
PY
