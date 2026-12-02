#!/usr/bin/env bash
# D5-3, ranks 5-6: build pq from our fork ispacex/anupq (see D5-30), then run "$@" with GAP = a wrapper that
# reads pqbin.g (ANUPQData.binary := the patched pq) before its stdin and, for the GZ build and anupq-src, loads
# the fork's own GAP library too (MATH-40; PQ2048_ANUPQLIB below).
set -u
top=$(pwd)
# anupq-src/ (a local copy) if present; else, with PQ2048_GZ=1 in the environment (children.g GZ, MATH-525),
# ispacex/anupq pq-gz-library at 0690fc2 (PQ_NOSTAB, PQ_GZ, PQ_NOCLASSFILE); else branch nostab (master +
# PQ_NOSTAB, 3ea52b4)
s=$JOB_ROOT/pqfork; rm -rf "$s"
if [ -d "$top/anupq-src" ]; then cp -r "$top/anupq-src" "$s"
elif [ "${PQ2048_GZ:-0}" = 1 ]; then
  { git clone -q https://github.com/ispacex/anupq "$s" && git -C "$s" checkout -q 0690fc2; } || exit 1
else { git clone -q https://github.com/ispacex/anupq "$s" && git -C "$s" checkout -q 3ea52b4; } || exit 1; fi
cd "$s"
( ./autogen.sh && ./configure --with-gaproot="$JOB_CACHE/gap" && make -j2 ) > "$JOB_OUT/build.log" 2>&1 || { tail -30 "$JOB_OUT/build.log"; exit 1; }
pq=$(ls "$s"/bin/*/pq | head -1); echo "pq: $pq"
# pq-nostab: the same pq with PQ_NOSTAB set (no automorphisms of the descendants; tree.g, leaves)
printf '#!/bin/sh\nPQ_NOSTAB=1 exec "%s" "$@"\n' "$pq" > "$JOB_ROOT/pq-nostab"; chmod +x "$JOB_ROOT/pq-nostab"
# pq-gz, pq-nostab-gz: the same with PQ_GZ=1 (descendants to GAP_library.gz) and PQ_NOCLASSFILE=1 (the
# capable descendants' covers for a next class, <ident>_class<n>, not written: PqDescendants asks for one
# class); ispacex/anupq pq-gz-library, compute/pq2048/children.g GZ, MATH-525.  An older pq ignores both
# and children.g then stops on the missing GAP_library.gz
printf '#!/bin/sh\nPQ_GZ=1 PQ_NOCLASSFILE=1 exec "%s" "$@"\n' "$pq" > "$JOB_ROOT/pq-gz"; chmod +x "$JOB_ROOT/pq-gz"
printf '#!/bin/sh\nPQ_GZ=1 PQ_NOCLASSFILE=1 PQ_NOSTAB=1 exec "%s" "$@"\n' "$pq" > "$JOB_ROOT/pq-nostab-gz"; chmod +x "$JOB_ROOT/pq-nostab-gz"
printf 'LoadPackage("anupq");; ANUPQData.binary := "%s";; ANUPQData.binary_nostab := "%s";; ANUPQData.binary_gz := "%s";; ANUPQData.binary_nostab_gz := "%s";;\n' "$pq" "$JOB_ROOT/pq-nostab" "$JOB_ROOT/pq-gz" "$JOB_ROOT/pq-nostab-gz" > "$JOB_ROOT/pqbin.g"
realgap=$(command -v "${GAP:-gap}")
# The fork's GAP library as well, not only its binary (MATH-40, comment 32023): the built tree $s is a whole anupq
# package, put as pkg/anupq into a GAP root of our own ("-l path;" prepends it to the roots).  LoadPackage takes it
# over the release in $JOB_CACHE/gap/pkg/anupq (3.3.2) because its version 3.3.3dev is higher (GAP ranks "dev" above
# the release; the order of the roots decides only between equal versions); the check below stops if another library
# was loaded.  The release lacks the GAP-side audit fixes (0018fb5 automorphisms in pq's own pcp, 246cbf9, 3eca834,
# b030061).  PQ2048_ANUPQLIB: "fork" or "release"; the default is fork for the GZ build (0690fc2, which has those fixes)
# and for anupq-src, release for the plain build (nostab 3ea52b4 = master + PQ_NOSTAB: neither its binary nor its
# library has the fixes, and its library was never compared with the runs: so that path stays as it was).
alib=release; { [ -d "$top/anupq-src" ] || [ "${PQ2048_GZ:-0}" = 1 ]; } && alib=fork
alib=${PQ2048_ANUPQLIB:-$alib}
case $alib in fork|release) ;; *) echo "pqrun.sh: PQ2048_ANUPQLIB is fork or release"; exit 1;; esac
if [ "$alib" = release ]; then lroot=""; want=""
else mkdir -p "$JOB_ROOT/gaproot/pkg"; ln -sfn "$s" "$JOB_ROOT/gaproot/pkg/anupq"; lroot="-l \"$JOB_ROOT/gaproot;\""; want="$s"; fi
printf '#!/bin/sh\nexec "%s" %s "$@" "%s"\n' "$realgap" "$lroot" "$JOB_ROOT/pqbin.g" > "$JOB_ROOT/gap"; chmod +x "$JOB_ROOT/gap"
# which binary and which library: stop if the fork's library was asked for and another one was loaded
lib=$(echo 'SetPrintFormattingStatus("*stdout*", false);; Print("anupq ", GAPInfo.PackagesLoaded.anupq[2], " ", GAPInfo.PackagesLoaded.anupq[1], "\n", ANUPQData.binary, "\n");' \
  | "$JOB_ROOT/gap" -q -b); echo "$lib"
if [ -n "$want" ]; then
  got=$(echo "$lib" | sed -n 's/^anupq [^ ]* //p' | sed 's:/*$::')
  [ -n "$got" ] || { echo "pqrun.sh: GAP did not report the anupq library"; exit 1; }
  [ "$(cd "$got" 2>/dev/null && pwd -P)" = "$(cd "$want" && pwd -P)" ] || { echo "pqrun.sh: anupq library $got is not the fork's $want"; exit 1; }
fi
echo "anupq library: $alib"
export GAP="$JOB_ROOT/gap"
cd "$top"; "$@"
