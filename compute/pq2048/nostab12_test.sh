#!/bin/bash
# nostab12_test.sh — NOSTAB for every step into the leaves (tree.g, MATH-40, 2.12.2026) against the walk without it:
# the descendants pq returns with PQ_NOSTAB are the same up to isomorphism (only the final-stage stabilisers are skipped,
# setup_reps.c), and the leaves are never expanded, so the candidates, the parents and every counter must be the same.
#   nostab12_test.sh walk OUT PAR LOGQ D...      — whole walks from 2^D (NMAX = COVERMAX = LOGQ-1)
#   nostab12_test.sh lib OUT PAR TLIM KEPT D N  — the LIBROOT step 2^D -> 512 at LOGQ = 12 of the first N ids of KEPT
#                                                  (tahv_scan.g lines; one id per walk), each run at most TLIM s
# Variants (VARIANTS, default "0 1"): 0 = PQ2048_NOSTAB=0 (the reference), 1 = NOSTAB=1 (default: one stage only k = 9, s = 1),
# n = NOSTAB=1 never in one stage, a = NOSTAB=1 every leaf step in one stage.  The run's flags (THMA THMA1 THMB TAH19
# TIGHT LIBROOT STREAM STREAMFILE SIEVE TAHV, PQ2048_GZ from the environment) and PQ2048_PROFILE per walk.
# Compared with variant 0, for every walk that finished in both: the candidate lines (without "id"), the PARFILE lines
# (both sorted) and every counter of the stat file except ms_*, onestage and nostab.  Negative control: variant 0 of the
# first walk with candidates or parents, one line removed and one counter changed, must compare DIFFERENT.
# Run under pqrun.sh (one pqrun.sh around the whole script).  Exit 1 on a difference or a failed negative control.
mode=$1 out=$2 par=$3; shift 3; mkdir -p "$out"; here=$(cd "$(dirname "$0")" && pwd); GAP=${GAP:-gap}
VARIANTS=${VARIANTS:-0 1}
export here out GAP
export PQ2048_THMA=1 PQ2048_THMA1=1 PQ2048_THMB=1 PQ2048_TAH19=1 PQ2048_TIGHT=1 PQ2048_LIBROOT=1 PQ2048_STREAM=1 \
  PQ2048_STREAMFILE=1 PQ2048_SIEVE=1 PQ2048_TAHV=${PQ2048_TAHV:-1} PQ2048_GZ=${PQ2048_GZ:-0}
jobs=$out/jobs.txt; : > "$jobs"
# results are reused only for the same tree.g/children.g/nostab12_test.sh (a rerun into OUT after a code change stops)
stamp=$(cat "$here/tree.g" "$here/children.g" "$0" | sha256sum | cut -c1-16)
if [ -s "$out/code.stamp" ] && [ "$(cat "$out/code.stamp")" != "$stamp" ]; then echo "OUT holds results of other code: use a new OUT"; exit 2; fi
echo "$stamp" > "$out/code.stamp"
case $mode in
  walk)
    logq=$1; shift; tlim=0
    for D in "$@"; do for v in $VARIANTS; do
      echo "w${logq}_$D $v $D $logq -" >> "$jobs"; done; done ;;
  lib)
    tlim=$1 kept=$2 D=$3 n=$4
    code=$(echo 'Print(CodePcGroup(ElementaryAbelianGroup(2^'$D')), "\n");' | "$GAP" -q -b)
    for i in $(grep -o '"id":[0-9]*' "$kept" | grep -o '[0-9]*' | head -n "$n"); do
      echo "{\"order\":$((1 << D)),\"code\":$code,\"steps\":[$((9 - D))],\"ids\":[$i,$i]}" > "$out/in_l$i"
      for v in $VARIANTS; do echo "l$i $v $D 12 $out/in_l$i" >> "$jobs"; done
    done ;;
  *) echo "mode: walk or lib"; exit 2 ;;
esac
export tlim
one() {
  name=$1 v=$2 D=$3 logq=$4 start=$5; b=$out/${name}_$v
  [ -s "$b.json" ] && return 0
  case $v in 0) ns=0 os=auto;; 1) ns=1 os=auto;; n) ns=1 os=never;; a) ns=1 os=always;; *) echo "variant $v"; return 1;; esac
  st=""; [ "$start" = - ] || st="STARTFILE:=\"$start\";;"
  mkdir -p "$b.tmp"; s=$(date +%s); rm -f "$b.prof"
  to=""; [ "$tlim" -gt 0 ] && to="timeout -k 10 $tlim"
  ( cd "$here" && printf '%s\n' "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=$((logq - 1));; LOGQ:=$logq;; COVERMAX:=$((logq - 1));; $st NOSTAB_ONESTAGE:=\"$os\";; STATFILE:=\"$b.json.part\";; OUTFILE:=\"$b.jsonl\";; PARFILE:=\"$b.par\";;" \
    | cat - tree.g | PQ2048_NOSTAB=$ns PQ2048_PROFILE="$b.prof" TMPDIR="$b.tmp" $to "$GAP" -q -b -o 6g --quitonbreak > "$b.log" 2>&1 )
  rc=$?; rm -rf "$b.tmp"
  [ -s "$b.json.part" ] && [ $rc = 0 ] && mv "$b.json.part" "$b.json"
  echo "$name $v rc $rc sec $(( $(date +%s) - s ))" >> "$out/time.txt"
}
export -f one
xargs -P "$par" -L 1 bash -c 'one "$@"' _ < "$jobs"
# Up to isomorphism (cmpcands.g: multisets of ANUPQ standard presentations, MC_IsoKey) where the exact lines differ:
# pq's orbit representatives, hence the pc presentations, may change with the stages (one stage or not).
srt() { sed 's/"id":[0-9]*,//' "$1" 2>/dev/null | sort; }
iso() { # A B KEYFILE: candidate or PARFILE lines of two walks
  sed 's/}$/,"x":0}/' "$1" > "$3.a"; sed 's/}$/,"x":0}/' "$2" > "$3.b"
  ( cd "$here" && printf '%s\n' "FILEA:=\"$3.a\";; FILEB:=\"$3.b\";;" | cat - cmpcands.g | "$GAP" -q -b -o 6g --quitonbreak ) > "$3" 2>&1
  rm -f "$3.a" "$3.b"; }
export -f srt iso
for n in $(cut -d' ' -f1 "$jobs" | sort -u); do
  b0=$out/${n}_0; [ -s "$b0.json" ] || continue
  for v in $VARIANTS; do
    [ "$v" = 0 ] && continue; b=$out/${n}_$v; [ -s "$b.json" ] || continue
    [ "${ISO:-1}" = 1 ] || continue
    cmp -s <(srt "$b0.jsonl") <(srt "$b.jsonl") || [ -s "$b.isoc" ] || echo "$b0.jsonl $b.jsonl $b.isoc"
    cmp -s <(sort "$b0.par" 2>/dev/null) <(sort "$b.par" 2>/dev/null) || [ -s "$b.isop" ] || echo "$b0.par $b.par $b.isop"
  done
done > "$out/iso.todo"
xargs -r -P "$par" -L 1 bash -c 'iso "$@"' _ < "$out/iso.todo"
# negative control of the isomorphism comparison: the first candidate file with >= 2 lines against itself with its first
# line replaced by a copy of its second (same count, one class missing, one doubled): must be DIFFERENT
for f in "$out"/*_0.jsonl; do
  [ "$(wc -l < "$f")" -ge 2 ] || continue
  { sed -n 2p "$f"; tail -n +2 "$f"; } > "$out/neg.jsonl"; iso "$f" "$out/neg.jsonl" "$out/neg.iso"; break
done
python3 - "$out" "$VARIANTS" <<'PY'
import json, os, sys, re, glob, shutil
out, variants = sys.argv[1], sys.argv[2].split()
SKIP = ("onestage", "nostab")
def load(b):
    st = json.load(open(b + ".json"))
    c = sorted(re.sub(r'"id":[0-9]+,', "", l) for l in open(b + ".jsonl")) if os.path.exists(b + ".jsonl") else []
    p = sorted(open(b + ".par")) if os.path.exists(b + ".par") else []
    return st, c, p
def isook(f):
    return os.path.exists(f) and " SAME" in open(f).read()
def diff(x, y, b=None):
    (s0, c0, p0), (s1, c1, p1) = x, y
    e = []
    if c0 != c1 and not (b and isook(b + ".isoc")): e.append(f"candidates {len(c0)} vs {len(c1)}")
    if p0 != p1 and not (b and isook(b + ".isop")): e.append(f"parents {len(p0)} vs {len(p1)}")
    keys = set(s0) | set(s1)
    for k in sorted(keys):
        if k.startswith("ms_") or k in SKIP: continue
        if s0.get(k) != s1.get(k): e.append(f"{k} {s0.get(k)} vs {s1.get(k)}")
    return e
ms = lambda s: sum(sum(v) for k, v in s.items() if k.startswith("ms_"))
names = sorted({os.path.basename(f).rsplit("_", 1)[0] for f in glob.glob(os.path.join(out, "*_0.json"))}
               | {l.split()[0] for l in open(os.path.join(out, "jobs.txt"))})
bad = 0; neg = None; rows = []
for n in names:
    b0 = os.path.join(out, f"{n}_0")
    if not os.path.exists(b0 + ".json"):
        print(n, "reference (variant 0) did not finish"); continue
    r0 = load(b0)
    if neg is None and (r0[1] or r0[2]): neg = (n, r0)
    for v in variants:
        if v == "0": continue
        b = os.path.join(out, f"{n}_{v}")
        if not os.path.exists(b + ".json"):
            print(n, v, "did not finish"); continue
        r = load(b); e = diff(r0, r, b)
        how = "exact" if (r0[1], r0[2]) == (r[1], r[2]) else "up to isomorphism"
        if e: bad += 1
        print(n, v, ("SAME " + how) if not e else "DIFFERENT " + "; ".join(e), "| cand", len(r[1]), "par", len(r[2]),
              "| CPU s", round(ms(r0[0]) / 1000), "->", round(ms(r[0]) / 1000),
              "ms_desc (pq + filters)", sum(r0[0].get("ms_desc", [])), "->", sum(r[0].get("ms_desc", [])),
              "| nostab", r[0].get("nostab"), "onestage", r[0].get("onestage"))
        rows.append({"name": n, "v": v, "same": not e, "ms0": ms(r0[0]), "ms": ms(r[0]),
                     "desc0": sum(r0[0].get("ms_desc", [])), "desc": sum(r[0].get("ms_desc", []))})
json.dump(rows, open(os.path.join(out, "cmp.json"), "w"))
for v in variants:
    if v == "0": continue
    rr = [r for r in rows if r["v"] == v]
    if rr:
        print(f"variant {v}: {sum(r['same'] for r in rr)}/{len(rr)} SAME; CPU s {sum(r['ms0'] for r in rr)/1000:.0f} -> {sum(r['ms'] for r in rr)/1000:.0f}"
              f" (x{sum(r['ms0'] for r in rr)/max(1,sum(r['ms'] for r in rr)):.2f}); ms_desc x{sum(r['desc0'] for r in rr)/max(1,sum(r['desc'] for r in rr)):.2f}")
ni = os.path.join(out, "neg.iso")
if not os.path.exists(ni) and os.path.exists(os.path.join(out, "iso.todo")) and open(os.path.join(out, "iso.todo")).read().strip():
    print("negative control of the isomorphism comparison: NOT RUN (no candidate file with >= 2 lines)"); bad += 1
if os.path.exists(ni):
    t = open(ni).read().split()
    ok = "DIFFERENT" in t
    print("negative control of the isomorphism comparison:", "DIFFERENT (as it must)" if ok else "NOT DIFFERENT — BLIND: " + " ".join(t[-3:]))
    if not ok: bad += 1
if neg is None:
    print("negative control: no walk with candidates or parents"); sys.exit(1 if bad else 0)
n, (s, c, p) = neg
s2 = json.loads(json.dumps(s)); s2["vert"] = s2["vert"][:-1] + [s2["vert"][-1] + 1]
e = diff((s, c, p), (s2, c[1:] if c else c, p if c else p[1:]))
print("negative control on", n, ":", "DIFFERENT (as it must) " + "; ".join(e) if e else "SAME — THE COMPARISON IS BLIND")
sys.exit(1 if bad or not e else 0)
PY
