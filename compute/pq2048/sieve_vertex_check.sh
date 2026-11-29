#!/bin/bash
# sieve_vertex_check.sh LIST REFDIR OUTDIR [PAR] [TIMEOUT] — the heavy vertices of LIST ("NAME {json}" lines) walked
# again by gz_vertex.sh (mode gz) with the step sieve (PQ2048_SIEVE=1) into OUTDIR/gz and compared with their
# results without it in REFDIR (gz_compare.sh with IGNORE="cut calls sieve thmA thmA1 thmB tah19": all other stat counts, the sorted
# candidate lines and the sorted dump lines must agree).  Run under pqrun.sh with PQ2048_GZ=1.  Exit 1 on a difference.
here=$(cd "$(dirname "$0")" && pwd)
list=$1 ref=$2 out=$3 par=${4:-2} to=${5:-6h}
PQ2048_SIEVE=1 "$here/gz_vertex.sh" "$list" "$out" gz "$par" "$to"
IGNORE="cut calls sieve thmA thmA1 thmB tah19" "$here/gz_compare.sh" "$ref" "$out/gz" $(cut -d' ' -f1 "$list")
