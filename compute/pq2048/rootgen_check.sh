#!/bin/bash
# rootgen_check.sh OUT [PAR] — the checks of rootgen.g (MATH-40; README "The root step to 2^(LOGQ-2)"), each a separate
# GAP process, PAR at a time; results in OUT, the verdicts in OUT/check.json (exit 1 if one fails):
#   lib   the classes against SmallGroups (rootgen_lib.g): order 128 ranks 3-5 and order 256 ranks 3-6, KEEP=all: the
#         IdGroups of the classes are exactly the library groups of that rank and 2-class 2, each once; order 256, KEEP=tahv
#         with (Г_10): the classes are exactly those with >= 2 invariants >= 4, and the kept ones those with (Г_10) too;
#   c512  order 512 (outside IdGroup): KEEP=all rank 4 gives 6709 classes (CH_RANGE512 of rank 4), KEEP=tahv without (Г)
#         ranks 4, 5, 6 give 386, 681, 26 (the TAHV scan of all library ids, README "Tahara's rule on subtrees");
#   neg   negative controls: NEGCTL=A and NEGCTL=U (one A rep / one U orbit left out) must make the sums fail;
#   walk  the walk from the classes equals the walk through the library: at LOGQ=10, ranks 4 and 5, the dump of rootgen.g
#         (order 256, KEEP=tahv, (Г_10)) walked by tree.g as a STARTFILE, against tree.g on the deferred root step
#         {"order":2^D,"code":0,"steps":[8-D]} (with PQ2048_LIBROOT=1 CH_LibRoot from SmallGroups(256), otherwise PqDescendants); the run's flags from the environment,
#         TAHV set here; compared: vert[2^8] with the number kept, and the counters vert, par, cand, cut, fallback,
#         tah19, tahV, noexp, skipped at orders 2^9, 2^10.
# Run under pqrun.sh (GAP = $GAP).
set -u
out=$1 par=${2:-3}; here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$out"
export here out GAP=${GAP:-gap} PQ2048_TAHV=1
g() { # NAME GAPINPUT SCRIPT
  [ -s "$out/$1.done" ] && return 0
  s=$(date +%s); ( cd "$here" && echo "$2" | cat - "$3" | "$GAP" -q -b -o 4g --quitonbreak ) > "$out/$1.log" 2>&1
  echo "rc $? sec $(( $(date +%s) - s ))" > "$out/$1.done"
}
export -f g
{
  echo "g lib7 'LOGV:=7;; LOGQ:=9;; DS:=[3,4,5];; GAMMA:=false;; OUTF:=\"$out/lib7.jsonl\";;' rootgen_lib.g"
  echo "g lib8 'LOGV:=8;; LOGQ:=10;; DS:=[3,4,5,6];; OUTF:=\"$out/lib8.jsonl\";;' rootgen_lib.g"
  for d in 3 4 5; do echo "g a7_$d 'D:=$d;; LOGQ:=9;; KEEP:=\"all\";; STATFILE:=\"$out/a7_$d.json\";; IDFILE:=\"$out/a7_$d.ids\";;' rootgen.g"; done
  for d in 3 4 5 6; do
    echo "g a8_$d 'D:=$d;; LOGQ:=10;; KEEP:=\"all\";; STATFILE:=\"$out/a8_$d.json\";; IDFILE:=\"$out/a8_$d.ids\";;' rootgen.g"
    echo "g t8_$d 'D:=$d;; LOGQ:=10;; STATFILE:=\"$out/t8_$d.json\";; IDFILE:=\"$out/t8_$d.ids\";; OUTFILE:=\"$out/t8_$d.dump\";;' rootgen.g"
  done
  echo "g a9_4 'D:=4;; LOGQ:=11;; KEEP:=\"all\";; STATFILE:=\"$out/a9_4.json\";;' rootgen.g"
  for d in 4 5 6; do echo "g t9_$d 'D:=$d;; LOGQ:=11;; GAMMA:=false;; STATFILE:=\"$out/t9_$d.json\";;' rootgen.g"; done
  for n in A U; do echo "g n_$n 'D:=4;; LOGQ:=10;; KEEP:=\"all\";; NEGCTL:=\"$n\";; STATFILE:=\"$out/n_$n.json\";;' rootgen.g"; done
} > "$out/jobs.txt"
xargs -d '\n' -P "$par" -I{} bash -c '{}' < "$out/jobs.txt"
# the walks (after t8_*: their dumps)
w() { # NAME D START
  [ -s "$out/$1.json" ] && return 0
  mkdir -p "$out/$1.tmp"
  ( cd "$here" && printf '%s\n' "D:=$2;; STEPRULES:=true;; COMPACT:=true;; NMAX:=9;; LOGQ:=10;; COVERMAX:=9;; STARTFILE:=\"$3\";; STATFILE:=\"$out/$1.json\";; OUTFILE:=\"$out/$1.jsonl\";; PARFILE:=\"$out/$1.par\";;" \
    | cat - tree.g | TMPDIR="$out/$1.tmp" "$GAP" -q -b -o 4g --quitonbreak ) > "$out/$1.log" 2>&1
  rm -rf "$out/$1.tmp"
}
export -f w
for d in 4 5; do
  echo "{\"order\":$((1 << d)),\"code\":0,\"steps\":[$((8 - d))]}" > "$out/root8_$d.jsonl"
  printf 'w wlib_%s %s %s\nw wgen_%s %s %s\n' "$d" "$d" "$out/root8_$d.jsonl" "$d" "$d" "$out/t8_$d.dump"
done | xargs -d '\n' -P "$par" -I{} bash -c '{}'
python3 - "$out" <<'PY'
import json, os, sys, collections
out = sys.argv[1]; res = {}; bad = []
def jl(f): return [json.loads(l) for l in open(os.path.join(out, f))] if os.path.exists(os.path.join(out, f)) else None
def st(f):
    p = os.path.join(out, f)
    return json.loads(open(p).read().strip().splitlines()[-1]) if os.path.exists(p) and os.path.getsize(p) else None
lib = {7: jl("lib7.jsonl"), 8: jl("lib8.jsonl")}
for v, ds in ((7, (3, 4, 5)), (8, (3, 4, 5, 6))):
    for d in ds:
        s, ids = st(f"a{v}_{d}.json"), jl(f"a{v}_{d}.ids")
        if not s or ids is None: bad.append(f"a{v}_{d}: no result"); continue
        got = collections.Counter(tuple(r["id"]) for r in ids)
        want = collections.Counter((2 ** v, r["id"]) for r in lib[v] if r["d"] == d)
        ok = s["ok"] and got == want and max(got.values(), default=1) == 1
        res[f"a{v}_{d}"] = {"classes": s["classes"], "library": sum(want.values()), "sums_ok": s["ok"], "same": got == want}
        if not ok: bad.append(f"a{v}_{d}")
for d in (3, 4, 5, 6):
    s, ids = st(f"t8_{d}.json"), jl(f"t8_{d}.ids")
    if not s or ids is None: bad.append(f"t8_{d}: no result"); continue
    got = collections.Counter((tuple(r["id"]), r["kept"]) for r in ids)
    want = collections.Counter(((256, r["id"]), r["p5b"]) for r in lib[8] if r["d"] == d and r["a"] >= 2)
    nd = sum(1 for _ in open(os.path.join(out, f"t8_{d}.dump"))) if os.path.exists(os.path.join(out, f"t8_{d}.dump")) else 0
    ok = s["ok"] and got == want and nd == s["kept"] == sum(c for k, c in want.items() if k[1])
    res[f"t8_{d}"] = {"classes": s["classes"], "kept": s["kept"], "library_a2": sum(want.values()), "library_kept": sum(c for k, c in want.items() if k[1]), "same": got == want}
    if not ok: bad.append(f"t8_{d}")
for name, want in (("a9_4", 6709), ("t9_4", 386), ("t9_5", 681), ("t9_6", 26)):
    s = st(f"{name}.json")
    ok = bool(s) and s["ok"] and s["classes"] == want
    res[name] = {"classes": s and s["classes"], "want": want, "sums_ok": s and s["ok"]}
    if not ok: bad.append(name)
for n in ("A", "U"):
    s = st(f"n_{n}.json")
    ok = bool(s) and s["ok"] is False
    res[f"neg_{n}"] = {"sums_ok": s and s["ok"], "by_i_failing": s and [b["i"] for b in s["by_i"] if not b["ok"]]}
    if not ok: bad.append(f"neg_{n} did not fail")
keys = ("vert", "par", "cand", "cut", "fallback", "tah19", "tahV", "noexp", "skipped")
for d in (4, 5):
    a, b, t = st(f"wlib_{d}.json"), st(f"wgen_{d}.json"), st(f"t8_{d}.json")
    if not (a and b and t): bad.append(f"walk {d}: no result"); continue
    L = lambda s, k, i: (s.get(k, []) + [0] * 12)[i]
    diff = [f"{k}[{i + 1}]" for k in keys for i in (8, 9) if L(a, k, i) != L(b, k, i)]
    if L(a, "vert", 7) != t["kept"]: diff.append(f"vert[8] {L(a, 'vert', 7)} != kept {t['kept']}")
    res[f"walk_{d}"] = {"lib_vert": a.get("vert"), "gen_vert": b.get("vert"), "lib_cand": a.get("cand"), "gen_cand": b.get("cand"), "diff": diff}
    if diff: bad.append(f"walk_{d}")
res["failed"] = bad; res["ok"] = not bad
json.dump(res, open(os.path.join(out, "check.json"), "w")); print(json.dumps(res, indent=1)); sys.exit(1 if bad else 0)
PY
