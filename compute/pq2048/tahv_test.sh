#!/bin/bash
# tahv_test.sh OUT LOGQ D... — Tahara's rule on subtrees (tree.g PQ2048_TAHV, MATH-40 LIBROOT research) against the
# walk without it: tree.g from the root 2^D whole, NMAX = LOGQ-1, COVERMAX = NMAX, the flags of the 2^12 runs + sieve.
# Expected: the candidates with TAHV are exactly those without it whose Q_ab has >= 2 invariants >= 4 (order, code,
# involution; tahv_filter.g), for every order; the order-2^LOGQ ones are the same unfiltered (TAH19 already filters
# them).  Negative controls: the unfiltered lists of lower orders differ when the rule acted on a parent's subtree; and a
# WRONG rule (PQ2048_TAHVNEG=1: <= 2 invariants >= 4) must compare DIFFERENT with the filtered list (variant 2, NEG=1).
out=$1 logq=$2; shift 2; mkdir -p "$out"; here=$(cd "$(dirname "$0")" && pwd); GAP=${GAP:-gap}; rc=0
fl="PQ2048_THMA=1 PQ2048_THMA1=1 PQ2048_THMB=1 PQ2048_TAH19=1 PQ2048_TIGHT=1 PQ2048_LIBROOT=1 PQ2048_NOSTAB=1 PQ2048_STREAM=1 PQ2048_STREAMFILE=1 PQ2048_GZ=${PQ2048_GZ:-0} PQ2048_SIEVE=1"
for D in "$@"; do
  for v in 0 1 ${NEG:+2}; do
    b=$out/t_${logq}_${D}_$v; s=$(date +%s); mkdir -p "$b.tmp"
    ( cd "$here" && printf "%s\n" "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=$((logq - 1));; LOGQ:=$logq;; COVERMAX:=$((logq - 1));; STATFILE:=\"$b.json\";; OUTFILE:=\"$b.jsonl\";;" \
      | cat - tree.g | env $fl PQ2048_TAHV=$((v > 0)) PQ2048_TAHVNEG=$((v == 2)) TMPDIR="$b.tmp" "$GAP" -q -b -o 6g --quitonbreak > "$b.log" 2>&1 )
    r=$?; rm -rf "$b.tmp"
    [ -s "$b.json" ] || { echo "2^$logq rank $D tahv $v: FAILED rc $r"; tail -5 "$b.log"; exit 1; }
    echo "2^$logq rank $D tahv $v: rc $r sec $(( $(date +%s) - s )) candidates $(wc -l < "$b.jsonl")"
  done
  a=$out/t_${logq}_${D}
  for f in "0 true f" "0 false u" "1 false u" ${NEG:+"2 false u"}; do set -- $f
    ( cd "$here" && printf '%s\n' "INF:=\"${a}_$1.jsonl\";; OUTF:=\"${a}_$1.$3\";; FILTER:=$2;;" | cat - tahv_filter.g | "$GAP" -q -b -o 2g --quitonbreak ) || { echo filter failed; exit 1; }
    sort -o "${a}_$1.$3" "${a}_$1.$3"
  done
  if cmp -s "${a}_0.f" "${a}_1.u"; then echo "  TAHV: candidates SAME as the filtered ones without it ($(wc -l < "${a}_1.u") of $(wc -l < "${a}_0.u"))"
  else echo "  TAHV: candidates DIFFERENT: $(comm -23 "${a}_0.f" "${a}_1.u" | wc -l) lost, $(comm -13 "${a}_0.f" "${a}_1.u" | wc -l) extra"; rc=1; fi
  if [ -n "${NEG:-}" ]; then
    if cmp -s "${a}_0.f" "${a}_2.u"; then echo "  negative control (wrong rule TAHVNEG): SAME — the comparison does not see the loss"; [ "$(wc -l < "${a}_0.f")" = 0 ] || rc=1
    else echo "  negative control (wrong rule TAHVNEG): DIFFERENT, as it must ($(comm -23 "${a}_0.f" "${a}_2.u" | wc -l) lost)"; fi
  fi
  o=$((1 << logq))
  if cmp -s <(grep "^$o " "${a}_0.u") <(grep "^$o " "${a}_1.u"); then echo "  order 2^$logq unfiltered: SAME ($(grep -c "^$o " "${a}_1.u"))"
  else echo "  order 2^$logq unfiltered: DIFFERENT"; rc=1; fi
  if cmp -s "${a}_0.u" "${a}_1.u"; then echo "  negative control: all orders unfiltered same (rule removed no lower-order candidate)"
  else echo "  negative control: all orders unfiltered differ, as expected when the rule acts ($(wc -l < "${a}_0.u") -> $(wc -l < "${a}_1.u"))"; fi
  python3 - "$a" <<'PY'
import json, sys
a = sys.argv[1]; x, y = (json.load(open(f"{a}_{v}.json")) for v in "01")
ms = lambda r: sum(sum(v) for k, v in r.items() if k.startswith("ms_"))
print("  tahV", y.get("tahV"), "tahV0", y.get("tahV0"), "; vert", x["vert"], "->", y["vert"], "; par", x["par"], "->", y["par"])
print("  cand", x["cand"], "->", y["cand"], "; CPU ms", ms(x), "->", ms(y))
PY
done
exit $rc
