#!/bin/sh
# run_rank.sh D OUTDIR [PARALLEL] [L1] [L2] [CHUNK] [BCHUNK] — tree.g for rank D up to parents of order
# 2^(LOGQ-1) (candidates of order 2^LOGQ; LOGQ from the environment, default 11), split into pieces that run PARALLEL at a time
# (README.ru.md «Ранг 4 на 2^11»):
#   A  one process from 2^D; vertices of order >= 2^L1 (default 8) are dumped, not expanded, and a
#      step that would go past 2^L1 is deferred (tree.g DEFERFILE): A's own lists stay small;
#   B  first every deferred (vertex, step) on its own, PD at a time (default 3) with GAP memory
#      GAPMEM_D (default 4g); then the dumped vertices of order < 2^L2 (default 9), BCHUNK (default
#      20) per piece: their subtrees; vertices of order >= 2^L2 dumped;
#   C  the dumped vertices of order >= 2^L2 (A's and B's), CHUNK (default 40) per piece: their subtrees
#      (for LOGQ = 11, L2 = 9: step 1 to the parents of order 2^10 and the cover search on them);
#   L  the candidates of order 2^LOGQ (Q = 2^LOGQ) renumbered into OUTDIR/cQ.jsonl, the lattice (variant B,
#      ../pq1024/latb/magnus_pres.py, LJOBS processes, default PARALLEL; the lines keep their order)
#      into OUTDIR/bQ.jsonl, the sums into OUTDIR/summary.json.
# A piece whose stat file exists is not run again, so the script can be restarted after a stop.
# Batches: STOP_AFTER_A=1 stops after A and the split of B; LIMIT=N runs at most N pieces
# not yet done (B first, then C) and stops with exit 3 while pieces remain; OUTDIR then lives
# outside the job directory, so that the next batch finds the pieces done.
# STEPRULES (default true, the step rules of steps.g) and COMPACT (default false: tree.g's compact
# candidate lines, expanded by expand_compact.g in stage L) are passed to tree.g; GAP's memory:
# GAPMEM_A for A (default 10g), GAPMEM for the pieces (default 6g).  CSEED=N: stage C's input is
# shuffled with seed N before the split (shuffle_split.py; the manifest is Cin/split.json), so
# that the pieces cost about the same; without it the dump is split in the order it was written.  GAP is $GAP (default gap); python with python-flint from remote/py-env.sh for L.
here=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 2 ] || { echo "usage: run_rank.sh D OUTDIR [PARALLEL] [L1] [L2] [CHUNK] [BCHUNK]"; exit 2; }
d=$1 out=$2 par=${3:-6} l1=${4:-8} l2=${5:-9} chunk=${6:-40} bchunk=${7:-20}
GAP=${GAP:-gap}; PY=${PY:-python3}
# LOGQ (default 11): candidates of order 2^LOGQ, NMAX = LOGQ - 1 (2^12: README "Estimate for 2^12")
LOGQ=${LOGQ:-11}
# COVERMAX (default LOGQ - 1 = NMAX): the cover search on every parent up to 2^NMAX, i.e. candidates up to 2^LOGQ.
# (It was 10 for every LOGQ until MATH-40, 30.11.2026: the 2^12 runs never searched their parents of order 2^11.)
# tree.g stops on COVERMAX < NMAX.  Every piece also writes its parents of order 2^NMAX to par_NAME.jsonl beside its stat file
# (PARFILE; A/par_a.jsonl, B/par_ID.jsonl, C/par_ID.jsonl).
COVERMAX=${COVERMAX:-$((LOGQ - 1))}
Q=$((1 << LOGQ))
STEPRULES=${STEPRULES:-true}; COMPACT=${COMPACT:-false}; GAPMEM_A=${GAPMEM_A:-10g}; GAPMEM=${GAPMEM:-6g}; GAPMEM_D=${GAPMEM_D:-4g}; PD=${PD:-3}
# pq writes its descendants (GBs for the deferred steps) under TMPDIR: a directory per piece on disk, removed after
# it, not the tmpfs /tmp (8 GB pq files filled kimmy's 9.8 GB /tmp in m40-pilot12-r4 and failed every later piece)
# (with PQ2048_STREAM=1 PQ2048_STREAMFILE=1 PQ2048_GZ=1 in the environment, which tree.g reads, they are written
# gzip-compressed: README "Compressed pq output", MATH-525)
TMPBASE=${TMPBASE:-$out/tmp}
export here GAP d out LOGQ COVERMAX STEPRULES COMPACT GAPMEM GAPMEM_D l2 TMPBASE
mkdir -p "$out/A" "$out/B" "$out/C" "$out/Cin"
log() { echo "$(date -u +%FT%TZ) $*"; }
sw() { # FILE CHUNK MIN — split's suffix width for FILE in pieces of CHUNK lines: at least MIN digits
  m=$(( ($(wc -l < "$1") + $2 - 1) / $2 - 1 )); [ "$m" -lt 0 ] && m=0; w=${#m}; [ "$w" -lt "$3" ] && w=$3; echo "$w"
}
tree() { # NAME EXTRA — one tree.g piece into $out/NAME.{json,jsonl,log}
  [ -s "$out/$1.json" ] && return 0
  mkdir -p "$TMPBASE/a"
  ( cd "$here" && printf '%s\n' "D:=$d;; STEPRULES:=${STEPRULES:-true};; COMPACT:=${COMPACT:-false};; NMAX:=$((LOGQ - 1));; LOGQ:=$LOGQ;; COVERMAX:=$COVERMAX;; $2 STATFILE:=\"$out/$1.json\";; OUTFILE:=\"$out/$1.jsonl\";; PARFILE:=\"$out/${1%/*}/par_${1##*/}.jsonl\";;" \
      | cat - tree.g | TMPDIR="$TMPBASE/a" nice -n "${NICE:-15}" "$GAP" -q -b -o "$GAPMEM_A" --quitonbreak ) > "$out/$1.log" 2>&1
  rc=$?; rm -rf "$TMPBASE/a"; return $rc
}
# Progress for a job monitor (when run under remote/ds-remote.sh): "DONE/TOTAL" pieces into $JOB_ROOT/progress every
# 30 s.  TOTAL grows as the stages split: 1 during A, 1 + B's pieces during B, then 1 + B + C.
if [ -n "${JOB_ROOT:-}" ]; then
  ( while :; do
      n() { ls "$out/$1" 2>/dev/null | grep -c "$2"; }
      a=0; [ -s "$out/A/a.json" ] && a=1
      echo "$((a + $(n B '^b_.*json$\|^b_.*sieved$') + $(n C '^c_.*json$')))/$((1 + $(n B '^in_') + $(n Cin '^c_')))" > "$JOB_ROOT/progress"
      sleep 30
    done ) &
  ppid_loop=$!
  trap 'kill $ppid_loop 2>/dev/null' EXIT
fi
t0=$(date +%s)
log "A: rank $d from 2^$d, dump at 2^$l1"
todo() { # STATDIR PREFIX < ids — the ids without a stat file (or a .sieved mark), at most $left of them
  while read -r id; do [ -s "$1/$2$id.json" ] || [ -s "$1/$2$id.sieved" ] || echo "$id"; done | head -n "$left"
}
left=${LIMIT:-1000000000}
tree A/a "DUMPLEVEL:=$l1;; DUMPFILE:=\"$out/A/dump.jsonl\";; DEFERFILE:=\"$out/A/defer.jsonl\";;" || { log "A failed"; exit 1; }
# B: the dumped vertices of order < 2^l2, BCHUNK per piece
lim=$((1 << l2))
if [ ! -s "$out/B/in.jsonl" ]; then
  awk -v lim="$lim" -F'[:,]' '$2 < lim' "$out/A/dump.jsonl" > "$out/B/in.tmp"
  # suffix width: at least 4 (5 for deferred), more when there are more pieces, as shuffle_split.py (a fixed width ran out
  # at 10^5 deferred pieces of rank 6 at 2^12, MATH-40: split stopped and the rest of B was silently missing)
  if [ -s "$out/B/in.tmp" ]; then split -l "$bchunk" -a "$(sw "$out/B/in.tmp" "$bchunk" 4)" -d "$out/B/in.tmp" "$out/B/in_" || { log "split of B failed"; exit 1; }; fi
  if [ -s "$out/A/defer.jsonl" ]; then split -l 1 -a "$(sw "$out/A/defer.jsonl" 1 5)" -d "$out/A/defer.jsonl" "$out/B/in_d" || { log "split of the deferred steps failed"; exit 1; }; fi
  cat "$out/A/defer.jsonl" >> "$out/B/in.tmp" 2>/dev/null
  mv "$out/B/in.tmp" "$out/B/in.jsonl"
fi
# The pieces must hold in.jsonl exactly, also on a resume: an OUTDIR split by an older run_rank.sh whose split ran out
# of suffixes (it still wrote in.jsonl), or split twice with two widths, would lose or double pieces silently.  Counted:
# the lines of B/in_* and B/held_*/in_*, and of B/*.removed (lines taken out of a piece by hand, one per line).
nl=$(find "$out/B" -maxdepth 2 -type f \( -name 'in_*' -o -name '*.removed' \) -exec cat {} + | wc -l)
[ "$nl" -eq "$(wc -l < "$out/B/in.jsonl")" ] || { log "B: the pieces hold $nl lines, B/in.jsonl $(wc -l < "$out/B/in.jsonl"): an incomplete or doubled split; remove B/ and rerun (A is kept)"; exit 1; }
# BIDS=skip: the id-range pieces (LIBROOT, "ids") are left to another run: each moved, with whatever results it already
# has here (b_ID.*, dump_ID.jsonl, par_ID.jsonl), to B/held_ids/.  BIDS=only: only they are run here, the other pieces
# of B moved likewise to B/held_other/ (stage C then has nothing: needs L1 < L2, so that A dumps nothing of order
# >= 2^L2), and the sums leave stage A out (rank_sum.py --no-a: the BIDS=skip run counts it).  So two runs of the same
# rank on two machines, each with its own stage A (deterministic), add up to one run: their summary levels add, their
# candidate lists join (renumber the ids).  The mode is kept in B/bids; another mode on the same OUTDIR is refused.
bmode=${BIDS:-none}
case $bmode in skip|only|none) ;; *) log "BIDS: skip or only"; exit 2;; esac
if [ -s "$out/B/bids" ] && [ "$(cat "$out/B/bids")" != "$bmode" ]; then
  log "BIDS=$bmode, but $out/B was run with BIDS=$(cat "$out/B/bids")"; exit 2
fi
echo "$bmode" > "$out/B/bids"
[ "$bmode" != none ] && [ "$l1" -ge "$l2" ] && { log "BIDS needs L1 < L2"; exit 2; }
hold() { # DIR ID — the piece ID of B and its results into B/DIR
  mkdir -p "$out/B/$1"
  for f in "$out/B/in_$2" "$out/B/b_$2".* "$out/B/dump_$2.jsonl" "$out/B/par_$2.jsonl"; do [ -e "$f" ] && mv "$f" "$out/B/$1/"; done
}
for f in "$out"/B/in_*; do
  [ -f "$f" ] || continue; id=${f##*/in_}
  if grep -q '"ids"' "$f"; then [ "$bmode" = skip ] && hold held_ids "$id"; else [ "$bmode" = only ] && hold held_other "$id"; fi
done
nb=$(ls "$out/B" | grep -c '^in_')
log "B: $(wc -l < "$out/B/in.jsonl") vertices of order < 2^$l2 and deferred steps in $nb pieces, dump at 2^$l2"
piece_b() { # PARALLEL MEM < ids
  M=$2 xargs -P "$1" -I{} sh -c '
  [ -s "$out/B/b_{}.json" ] && exit 0
  mkdir -p "$TMPBASE/b_{}"
  dl="DUMPLEVEL:=$l2;; DUMPFILE:=\"$out/B/dump_{}.jsonl\";;"
  # an id-range piece (LIBROOT) walks its vertices of order 2^l2 itself: no dump, no stage C for them
  grep -q "\"ids\"" "$out/B/in_{}" && dl=""
  cd "$here" && printf "%s\n" "D:=$d;; STEPRULES:=${STEPRULES:-true};; COMPACT:=${COMPACT:-false};; NMAX:=$((LOGQ - 1));; LOGQ:=$LOGQ;; COVERMAX:=$COVERMAX;; STARTFILE:=\"$out/B/in_{}\";; $dl STATFILE:=\"$out/B/b_{}.json\";; OUTFILE:=\"$out/B/b_{}.jsonl\";; PARFILE:=\"$out/B/par_{}.jsonl\";;" \
    | cat - tree.g | TMPDIR="$TMPBASE/b_{}" nice -n "${NICE:-15}" "$GAP" -q -b -o "$M" --quitonbreak > "$out/B/b_{}.log" 2>&1
  rm -rf "$TMPBASE/b_{}"'
}
[ -n "${STOP_AFTER_A:-}" ] && { log "stop after A: $nb pieces in B"; exit 0; }
# results of an older run in OUTDIR (e.g. covermax 10 at 2^12) are not taken as done
rsa=""; [ "$bmode" = only ] && rsa="--no-a"
"$PY" "$here/rank_sum.py" --check $rsa "$out" "$LOGQ" || { log "OUTDIR has results of another LOGQ or with covermax < nmax"; exit 1; }
if [ "${PQ2048_SIEVE:-0}" = 1 ]; then
  # the step sieve across the deferred pieces (README "The step sieve", Theorem S; sieve_deferred.py): the deferred
  # steps in increasing order, and a piece that a finished smaller step of the same vertex closes (no alive child) is
  # not run: B/b_ID.sieved instead of its stat file (it would have kept nothing).  sieve_deferred.py also checks the
  # finished closed pieces are empty, and stops the run if one is not.
  for s in $(cat "$out"/B/in_d* 2>/dev/null | grep -o '"steps":\[[0-9]*' | grep -o '[0-9]*$' | sort -nu); do
    "$PY" "$here/sieve_deferred.py" --closed "$out" > "$out/B/sieved.tmp" 2> "$out/B/sieved.log" || { log "sieve_deferred.py failed"; cat "$out/B/sieved.log"; exit 1; }
    while read -r p; do [ -s "$out/B/b_$p.json" ] || echo "closed by the step sieve, see sieved.log" > "$out/B/b_$p.sieved"; done < "$out/B/sieved.tmp"
    ids=$(for f in "$out"/B/in_d*; do grep -q "\"steps\":\[$s\]" "$f" && echo "${f##*/in_}"; done | todo "$out/B" b_); left=$((left - $(echo "$ids" | grep -c .)))
    log "B: deferred step $s: $(echo "$ids" | grep -c .) pieces to run, $(ls "$out/B" | grep -c '\.sieved$') closed by the sieve so far"
    echo "$ids" | grep . | piece_b "$PD" "$GAPMEM_D"
  done
  "$PY" "$here/sieve_deferred.py" "$out" > "$out/B/sieved.log" || { log "sieve_deferred.py: violation"; exit 1; }
else
  ids=$(ls "$out/B" | grep '^in_d' | sed 's/^in_//' | todo "$out/B" b_); left=$((left - $(echo "$ids" | grep -c .)))
  echo "$ids" | grep . | piece_b "$PD" "$GAPMEM_D"
fi
ids=$(ls "$out/B" | grep '^in_[0-9]' | sed 's/^in_//' | todo "$out/B" b_); left=$((left - $(echo "$ids" | grep -c .)))
echo "$ids" | grep . | piece_b "$par" "$GAPMEM"
# done = the pieces of B (an in_ file here) with a stat file or a .sieved mark
nbd=$(ls "$out/B" | sed -n 's/^in_//p' | while read -r id; do { [ -s "$out/B/b_$id.json" ] || [ -s "$out/B/b_$id.sieved" ]; } && echo; done | wc -l)
if [ "$nbd" -lt "$nb" ]; then
  [ "$left" -le 0 ] && { log "batch done (LIMIT=$LIMIT): B $nbd of $nb"; exit 3; }
  log "B: $nbd of $nb pieces done"; exit 1
fi
"$PY" "$here/rank_sum.py" --check $rsa "$out" "$LOGQ" || { log "B has results of another LOGQ or with covermax < nmax"; exit 1; }
# C: the vertices of order >= 2^l2, CHUNK per piece
if [ ! -s "$out/Cin/all.jsonl" ]; then
  { awk -v lim="$lim" -F'[:,]' '$2 >= lim' "$out/A/dump.jsonl"; cat "$out/B"/dump_*.jsonl 2>/dev/null; } > "$out/Cin/all.tmp"
  if [ -n "${CSEED:-}" ]; then
    "$PY" "$here/shuffle_split.py" "$CSEED" "$chunk" "$out/Cin/all.tmp" "$out/Cin/c_" > "$out/Cin/split.json" || exit 1
  else
    split -l "$chunk" -a "$(sw "$out/Cin/all.tmp" "$chunk" 4)" -d "$out/Cin/all.tmp" "$out/Cin/c_" || { log "split of C failed"; exit 1; }
  fi
  mv "$out/Cin/all.tmp" "$out/Cin/all.jsonl"
fi
nl=$(find "$out/Cin" -maxdepth 1 -type f -name 'c_*' -exec cat {} + | wc -l)
[ "$nl" -eq "$(wc -l < "$out/Cin/all.jsonl")" ] || { log "C: the pieces hold $nl lines, Cin/all.jsonl $(wc -l < "$out/Cin/all.jsonl"): an incomplete or doubled split; remove Cin/ and rerun"; exit 1; }
nc=$(ls "$out/Cin" | grep -c '^c_')
log "C: $(wc -l < "$out/Cin/all.jsonl") vertices of order >= 2^$l2 in $nc pieces"
ids=$(ls "$out/Cin" | grep '^c_' | todo "$out/C" ""); left=$((left - $(echo "$ids" | grep -c .)))
echo "$ids" | grep . | xargs -P "$par" -I{} sh -c '
  [ -s "$out/C/{}.json" ] && exit 0
  mkdir -p "$TMPBASE/c_{}"
  cd "$here" && printf "%s\n" "D:=$d;; STEPRULES:=${STEPRULES:-true};; COMPACT:=${COMPACT:-false};; NMAX:=$((LOGQ - 1));; LOGQ:=$LOGQ;; COVERMAX:=$COVERMAX;; STARTFILE:=\"$out/Cin/{}\";; STATFILE:=\"$out/C/{}.json\";; OUTFILE:=\"$out/C/{}.jsonl\";; PARFILE:=\"$out/C/par_{}.jsonl\";;" \
    | cat - tree.g | TMPDIR="$TMPBASE/c_{}" nice -n "${NICE:-15}" "$GAP" -q -b -o "$GAPMEM" --quitonbreak > "$out/C/{}.log" 2>&1
  rm -rf "$TMPBASE/c_{}"'
ncd=$(ls "$out/C"/c_*.json 2>/dev/null | wc -l)
[ "$ncd" -lt "$nc" ] && [ "$left" -le 0 ] && { log "batch done (LIMIT=$LIMIT): C $ncd of $nc"; exit 3; }
[ "$ncd" -eq "$nc" ] || { log "C: $ncd of $nc pieces done"; exit 1; }
log "L: candidates and the lattice"
"$PY" "$here/rank_sum.py" $rsa "$out" "$LOGQ" > "$out/summary.json" || exit 1
cfull="$out/c$Q.jsonl"
if [ "$COMPACT" = true ]; then
  cfull="$out/c${Q}full.jsonl"
  [ -s "$cfull" ] || ( cd "$here" && printf '%s\n' "INFILE:=\"$out/c$Q.jsonl\";; OUTFILE:=\"$cfull\";;" \
    | cat - expand_compact.g | "$GAP" -q -b -o "$GAPMEM" --quitonbreak ) || { log "expand failed"; exit 1; }
fi
( cd "$here/../pq1024/latb" && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "$PY" magnus_pres.py --jobs "${LJOBS:-$par}" < "$cfull" > "$out/b$Q.jsonl" 2> "$out/lat.log" ) || { log "lattice failed"; exit 1; }
"$PY" "$here/rank_sum.py" $rsa "$out" "$LOGQ" > "$out/summary.json" || exit 1
[ -n "${JOB_ROOT:-}" ] && echo "$((1 + nb + nc))/$((1 + nb + nc))" > "$JOB_ROOT/progress"
cat "$out/summary.json"
log "done, wall $(( $(date +%s) - t0 )) s"
