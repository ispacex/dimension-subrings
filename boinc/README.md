# boinc — the $2^{11}$ and $2^{12}$ searches as volunteer-computing jobs

The search for candidates of order $2^{11}$ ([`../compute/pq2048/`](../compute/pq2048/README.md),
section "Search by one rank") is already split into independent pieces by `run_rank.sh`. This
directory packs one piece into one job for [BOINC](https://boinc.berkeley.edu/) through
[BUDA](https://github.com/BOINC/boinc/wiki/BUDA-overview), the BOINC framework for Docker apps:
one input file in, one output file out, the same bytes on every host. The same pieces of the
search at $2^{12}$ (MATH-40) go the same way from `boinc-v6` on: section "$2^{12}$" below.

| File | What it is |
|---|---|
| `Dockerfile` | the image: GAP 4.15.1 and ANUPQ from our fork (correctness fixes + PQ_NOSTAB, pinned commit), the search code copied in at build time |
| `run_piece.sh` | the entry point inside the image: a piece file → a result file |
| `buda/Dockerfile.intel`, `buda/Dockerfile.arm`, `buda/main.sh` | the BUDA variants `intel_cpu` and `arm_cpu`: their Dockerfiles (the published image by digest) and the main program BUDA runs |
| `buda/ds12/` | the same for app `ds12`, the search at $2^{12}$ (image `boinc-v7` since 11.12.2026, before it `boinc-v6`; `desc.json`, `Dockerfile.intel`, `Dockerfile.arm`, `main_ds12.sh`) |
| `pilotroot/` | six root-step pieces at $2^{12}$ with the native pilots' results, for checking an image (`.github/workflows/boinc-root-check.yml`) |
| `buda/desc.json` | the BUDA science app as the "Add science app" form records it |
| `make_batch.sh` | split files of `run_rank.sh` → a BUDA batch directory (one job per piece and replica) and its manifest |
| `collect.sh` | the batch's output files → compared replicas, checked against the manifest → the layout of a `run_rank.sh` run |
| `boinc-merge.sh` | `collect.sh`'s results → the `B/` of a running `run_rank.sh` run, only for the pieces that have no stat file there yet (never overwrites; the log says `boinc`) |
| `boinc-cmp.sh` | `collect.sh`'s results against an older run's `B/` pieces: counters without `ms_*`, candidates, dump |
| `../.github/workflows/boinc-image.yml` | builds the image for x86_64 and aarch64 on a `boinc-v*` tag and pushes it to the GitHub registry |

## A piece is a job

`run_rank.sh D OUTDIR` walks rank $D$ in stages: **A** (one process from $2^D$, vertices of
order $\ge 2^{L_1}$ written out instead of expanded), **B** (those of order $< 2^{L_2}$,
`BCHUNK` per piece, their subtrees down to $2^{L_2}$), **C** (the vertices of order
$\ge 2^{L_2}$, `CHUNK` per piece: step 1 to the parents of order $2^{10}$ and the cover search on
them) and **L** (the sums and the lattices). Every piece of B and C is one `tree.g` run that
starts from a list of vertices (`STARTFILE`); the pieces are independent and together walk
exactly the tree of one run. A and L are short and stay on one machine.

A BOINC job is one B or C piece:

```
piece.txt  ──►  run_piece.sh  ──►  result.txt
```

**Input** (`piece.txt`): a header line and the piece's vertex lines exactly as `run_rank.sh`
writes them (each vertex is its order and its `CodePcGroup` code):

```
# piece v1 name=c_0236 rank=4 nmax=10 logq=11 covermax=10 steprules=true compact=true
{"order":512,"code":2545205939215099486623156405135}
...
```

A B piece adds `dumplevel=9` (`L_2`): its vertices of order $\ge 2^9$ are returned, not
expanded, and become the input of C pieces. A B piece made from a step that stage A deferred
(`B/in_dNNNNN`, see `../compute/pq2048/README.md`, "One rank in pieces") has one line
`{"order":..,"code":..,"steps":[s]}`: only that step of that vertex is taken. `run_piece.sh`
accepts only vertex lines of exactly these shapes (they are evaluated by GAP) and only numbers
in the header.

`compact=true` (what `make_batch.sh` writes) makes the candidates `tree.g`'s compact lines,
`{"order":2048,"id":..,"rank":..,"code":..,"n":[..]}`: the pc code of the candidate and the
exponents of its involution, ≈ 160 bytes instead of ≈ 4 KB. `../compute/pq2048/expand_compact.g`
rebuilds the full lines (presentation and tests for the lattice) from them, byte for byte the
lines `tree.g` writes without `compact` (pilot below); `run_rank.sh` with `COMPACT=true` does it
in stage L. Without `compact` the piece writes the full lines.

**Output** (`result.txt`):

```
# dimension-subrings piece result v1
# name c_0236
# input-sha256 7be5de57…
# code <commit of the search code in the image>
# stat {"rank":4,…,"vert":[…],"cut":[…],"par":[…],"cand":[…],…}
# candidates 17
{"order":2048,"id":1,…}          ← tree.g's OUTFILE: candidates of order 2^11, one per line (compact or full)
...
# dump 0
...                                ← tree.g's DUMPFILE (B pieces): vertices for stage C
# end
```

The `stat` line is `tree.g`'s `STATFILE` without the `ms_*` CPU timings, so nothing in the file
depends on the host: the walk, the pq calls and GAP's random sources are deterministic for a
given input, GAP version and set of loaded packages. Timings and peak memory go to stderr, which
BOINC returns separately. Two results of one piece are compared byte for byte; the trailing
`# end` tells a complete file from a truncated one.

**Replication.** BUDA uses BOINC's trivial validator (`min_quorum` 1): it accepts any result
that a host returns. `make_batch.sh` therefore puts every piece into the batch twice
(`c_0236.1`, `c_0236.2`), BOINC sends them to different hosts, and `collect.sh` accepts a piece
only when the two results are identical; a piece with a mismatch or a missing replica is
resubmitted.

**Back into a run.** `make_batch.sh` writes a manifest beside the batch directory
(`batch_c.manifest`): the parameters, the shuffle of stage C (below) and each piece's name with the
sha256 of its `piece.txt`. `collect.sh` matches every result to its piece by the name and the
input hash in the result's header — the order of jobs and files does not matter — lists pieces
with no or disagreeing results and results for no piece of the manifest, and writes the agreed
ones as `C/<name>.json`, `C/<name>.jsonl` (and `B/…`, `B/dump_<id>.jsonl`), the files
`rank_sum.py` and the next stage read, so stage C is split from B's dumps and stage L runs as for
a local run.

**Shuffled stage C.** The dump of stages A and B lists the children of a vertex together, and
neighbours cost about the same, so split in order a few pieces take most of the time.
`run_rank.sh` with `CSEED=N` (or `../compute/pq2048/shuffle_split.py` directly) orders the
vertices by `sha256(seed, line)` before the split — the same order on every machine — and records
the seed and every piece in `Cin/split.json`, which `make_batch.sh` copies into the manifest. The
stat counters are sums over vertices and every candidate belongs to the parent it was found on, so
the grouping does not change the result.

## The image

`Dockerfile` (build from the repository root):

```bash
docker build -f boinc/Dockerfile --build-arg CODE_COMMIT=$(git rev-parse HEAD) -t dimension-subrings-boinc .
```

* Debian 12 (pinned by digest), GAP 4.15.1 from the release tarball (pinned by SHA-256), built
  with the system GMP; IO compiled from the same tarball; **ANUPQ** from our fork ispacex/anupq at a pinned commit (up to `boinc-v5`; for `boinc-v6` see "$2^{12}$" below: branch `uf-nostab-v4`: `correctness` b7deefa — the correctness fixes proposed upstream, gap-packages/anupq #96–#121, and the union-find orbits of insoluble automorphism groups, [D5-30](https://math.kaiku.tech/issue/D5-30), less memory — with the `PQ_NOSTAB` switch on top), replacing the release's 3.3.2 — the fixes change `PqDescendants` output for input groups not in pq's own pcp and for 127 or more automorphisms (#96, #99).
* Of the 160-odd packages in the tarball only those GAP loads are kept: its start-up set plus
  `LoadPackage("anupq")` (29 packages, listed in `/opt/gap/loaded-packages.txt`). The set of
  loaded packages is what can change method selection and so the bytes of a result; it is the set
  of a full GAP installation, and the build checks that it loads again in the final image.
* The search code: `compute/pq1024/{lib,cover}.g`, `latb/export_pres.g` and
  `compute/pq2048/{tree,prune,steps,pcover}.g`, copied at build time; the commit is in
  `/opt/ds/COMMIT` and in every result. One image is one version of the code.
* Size: **≈ 245 MB to download** (compressed layers), ≈ 490 MB unpacked. Build time: ≈ 4 min
  (download of the 580 MB tarball and the GAP build on 4 cores); the same on an Apple-silicon
  laptop for aarch64.

Run it directly:

```bash
docker run --rm -v "$PWD:/app" dimension-subrings-boinc piece.txt result.txt
```

**aarch64.** The same Dockerfile builds natively on aarch64 (GAP, ANUPQ and IO compile without
changes) and gives byte-identical results to x86_64 on the pieces tried (table below). BUDA
variants are per CPU type (`intel` / `arm`), so the ARM variant is the same `buda/` files with
the `-arm64` image; the workflow builds both on native runners.

## BUDA

BUDA builds the variant's Dockerfile on the volunteer's host and runs it with the job's directory
(the app files and the input file) mounted at `/app`. Building GAP on every host would take
minutes and download 580 MB, so `buda/Dockerfile.intel` and `.arm` only name the prebuilt image **by digest**
and reset its entry point; `buda/main.sh` (an app file) calls `run_piece.sh piece.txt
result.txt`.

1. **Publish the image.** Push a tag `boinc-vN`: the workflow `.github/workflows/boinc-image.yml`
   builds `ghcr.io/ispacex/dimension-subrings-boinc:boinc-vN-amd64` and `-arm64` and writes their
   digests into the job summary. Put them into `buda/Dockerfile.intel` and `buda/Dockerfile.arm` (for $2^{12}$: `buda/ds12/`).
   The package must be public in the registry's settings.

   | tag | code | amd64 (`intel_cpu`) | arm64 (`arm_cpu`) |
   |---|---|---|---|
   | `boinc-v1` | `71b4842` | `sha256:68a7a3854b7cac4cf213eb610eaed5fd73d713790109cd3c3c18fa6284c22e4f` | `sha256:5a033a08d31a87e85f6738788e58be68cbb7b8ea8d2dd3d6d5b796a2ab5c7819` |
   | `boinc-v2` | `97cb2ec` | `sha256:a4e169d844d19a5a971d44737dbcc2ba630fe473be7781ef2bc8819c81628e1c` | `sha256:7ccf9780f0f4e6cb5c41e21fc658097e26a777bfbb53f0c8a4620ff76dd9d9f8` |
   | `boinc-v3` | `20247a3` | `sha256:49b169a9a396087ac3542506d80bfce2ecb1d57fffa093e0624b7594fe8ef5dc` | `sha256:34568d602464776e6f35004b7f6603e51050f5f7bc3721df058dcfc8ffea299b` |
   | `boinc-v5` | `bab60fa` | `sha256:e5d4d2b91115b7546fb257ccd4b58c065c9cf095c7f9130599663bf111a64110` | `sha256:4109cd6b5928b3850de13c520aae96dc7eec06406fef045a724e3eea3bfe9070` |
   | `boinc-v6` | `512050c` | `sha256:d897923d3555fd037ad9a566558177df6dbfcfd4151003725960e826113daadf` | `sha256:0a2b93b75c4ffc3de3ed63b1bb185e458427e9c0ec806db8060dde7f460b79d2` |
   | `boinc-v7` | `fda974d` | `sha256:e7735f2e091d64b923566789445c16e164ed0dec9728b73edc03d065bd9710d5` | `sha256:6de74ea2a15b8c0517d7b6f7025d10fb1ba5b39be863c87f517201f9069eab56` |

   `boinc-v1` does not read deferred-step lines and ignores `compact=true` (it writes the full
   lines); `boinc-v2` adds deferred steps and compact candidates; `boinc-v3` (ANUPQ with our
   correctness fixes and union-find, ispacex/anupq `uf-nostab`; the `flags=` header field;
   `children.g`); `boinc-v5` (ANUPQ = `correctness` b7deefa + PQ_NOSTAB, GAP workspace 16g; boinc-v4 was skipped: its image still set GAPMEM=4g) is the one the variants of app `dsubrings` ($2^{11}$) use; `boinc-v6` (section "$2^{12}$") the variants of app `ds12` until 11.12.2026; `boinc-v7` (section "The root step to $2^{10}$") the variants of `ds12` since.
2. **Science app** ("Manage BUDA apps" → "Add science app"), the fields of `buda/desc.json`:
   input file names `piece.txt`, output file names `result.txt`, max output size 64 MB, gzip
   output on, max delay 7 days.
3. **Variants** ("Add variant"): CPU type Intel, plan class empty (one CPU), Dockerfile
   `buda/Dockerfile.intel`, app files `main.sh` (uploaded to the file sandbox first); CPU type
   ARM the same with `buda/Dockerfile.arm`.
4. **Batch.** From the split files of `run_rank.sh` (stage B: `OUTDIR/B/in_*` with `-d 9`;
   stage C: `OUTDIR/Cin/c_*`):

   ```bash
   boinc/make_batch.sh -d 9 5 batch_b OUT/B/in_*          # stage B of rank 5, 2 replicas
   boinc/make_batch.sh 5 batch_c OUT/Cin/c_*              # stage C (run_rank.sh with CSEED)
   (cd batch_c && zip -qr ../batch_c.zip .)
   ```

   Submit the zip on "Submit jobs" → BUDA → the app, with the expected and the maximum run time
   (below). The job's command line may set GAP's workspace limit (`6g`; the default is `16g`).
5. **Collect.** Download the batch's output zip, unpack it, and

   ```bash
   boinc/collect.sh batch_c_out/ OUT batch_c.manifest   # writes OUT/C/*; lists the pieces to resubmit
   ```

## Pilot: rank 4 through the container

Sixteen pieces of the rank-4 run (`run_rank.sh 4 OUT 7 8 9 40 20`), chosen across the
distribution of their CPU time: nine C pieces (40 vertices of order 512 each) and seven B pieces
(20 vertices of orders 256, dump at $2^9$), the three heaviest of each stage among them. Each ran
through the BUDA variant's container exactly as BUDA starts it (job directory at `/app`,
`main.sh`), one CPU (`--cpus 1`), 6 GB limit, on an x86_64 server; the reference is the same
pieces of the original run, made with a GAP installed natively on another x86_64 machine.

**Result: 16 of 16 identical** — the counters of the stat file, the candidate lines (byte for
byte, in the same order) and, for B, the dumped vertices. Three pieces (`c_0236`, `c_0309`,
`b_0023`) were also run in the aarch64 image: `result.txt` byte-identical to x86_64.

| piece | candidates | dumped | CPU, s | peak memory, MB (GAP + pq, cgroup) |
|---|---|---|---|---|
| c_0531 | 0 | – | 1 | 139 |
| c_0468 | 0 | – | 4 | 139 |
| c_0236 | 17 | – | 6 | 139 |
| c_0440 | 0 | – | 24 | 142 |
| c_0309 | 518 | – | 69 | 174 |
| c_0297 | 210 | – | 102 | 162 |
| c_0287 | 345 | – | 253 | 164 |
| c_0289 | 1674 | – | 270 | 194 |
| c_0294 | 2064 | – | 280 | 189 |
| b_0234 | 0 | 8 | 1 | 139 |
| b_0177 | 0 | 0 | 3 | 139 |
| b_0054 | 0 | 0 | 18 | 202 |
| b_0023 | 59 | 150 | 68 | 292 |
| b_0004 | 35 | 282 | 275 | 2572 |
| b_0048 | 27 | 46 | 288 | 2610 |
| b_0000 | 265 | 1305 | 584 | 2202 |

CPU is user + system time of GAP and the pq process, as BOINC would count it; this core is about
2.1 times faster than the one of the reference run (2246 s against 4756 s for the 16 pieces).

* **Stage C** is light: under 200 MB and at most ~5 minutes per 40 vertices. It is the bulk of
  the work and suits volunteer hosts as it is.
* **Stage B** needs up to 2.6 GB: a vertex of order 256 is expanded by whole steps, and
  `PqDescendants` keeps the list of descendants of a step in memory. BUDA's job form sets no
  memory bound, so B is better run on our own machines (for rank 5 it is a small part of the
  time, see below) and only C sent out.
* The largest result is 8 MB (`c_0294`: 2064 candidates; a candidate line carries its
  presentation, ≈ 4 KB), 330 KB with compact candidates (next section). With gzip on, BOINC
  uploads it compressed.

### Compact candidates, deferred steps, shuffle

The same pieces with the later `tree.g` (`compact=true`), together with five pieces of stage B made
from steps deferred by stage A (`b_d…`, the heaviest of them and every one with candidates or
dumps among the 289), on the same machine:

| piece | identical | candidates | dumped | compact, bytes | full, bytes | CPU, s | peak memory, MB |
|---|---|---|---|---|---|---|---|
| c_0236 | yes | 17 | – | 2 595 | 64 572 | 6 | 139 |
| c_0309 | yes | 518 | – | 82 359 | 1 748 861 | 72 | 170 |
| c_0297 | yes | 210 | – | 32 184 | 681 284 | 98 | 161 |
| c_0287 | yes | 345 | – | 51 397 | 1 058 799 | 248 | 165 |
| c_0289 | yes | 1674 | – | 267 533 | 5 342 357 | 229 | 193 |
| c_0294 | yes | 2064 | – | 334 114 | 8 120 975 | 231 | 182 |
| b_0023 | yes | 59 | 150 | 8 182 | 163 507 | 73 | 291 |
| b_0004 | yes | 35 | 282 | 4 735 | 129 907 | 396 | 2 574 |
| b_d00007 | yes | 0 | 0 | 0 | 0 | 8 | 358 |
| b_d00282 | yes | 33 | 0 | 4 720 | 96 489 | 21 | 156 |
| b_d00283 | yes | 16 | 562 | 1 901 | 40 170 | 27 | 175 |
| b_d00284 | yes | 322 | 0 | 48 980 | 1 050 250 | 309 | 2 144 |
| b_d00149 | yes | 0 | 0 | 0 | 0 | 453 | 11 991 |

"Identical": the stat counters and the dump as in the reference run, and the compact candidates
expanded by `expand_compact.g` byte for byte the reference's full lines (5 293 candidates). The
compact lines are 22 times smaller, ≈ 160 bytes per candidate. The deferred step of `b_d00149`
(one vertex of order 128, three steps at once) needs 12 GB — one more reason to keep stage B
local.

The nine C pieces of the first pilot (336 vertices) shuffled with seed 7 into nine new pieces of
40, each sent as two replicas, went through `collect.sh` with the manifest: all agreed, the
summed counters and the 4828 candidates (as a set, the ids aside) are those of the original
pieces, and the CPU per piece became 48–175 s instead of 1–280 s (maximum / median 1.7 instead of
4.1).

## Rank 5 at $2^{11}$: how many jobs

What is known (`../compute/pq2048/README.md`, "Estimate for $2^{11}$" and "Vertices without
descendants"): ≈ 5.87 million vertices of rank 5 and order 512 pass (Г$_{11}$) and have to be
expanded; with the step rules of `steps.g`, 919 of 1173 sampled vertices are discarded in 25 ms
and 254 are expanded in ≈ 1.5 s, which gives ≈ 2008 parents of order $2^{10}$ per 1173 vertices.
The levels above 512 (≈ 26 thousand vertices of rank 5 of orders 64–256) are hours.

* **Stage C** per vertex of order 512: ≈ 0.34 s of expansion + ≈ 1.7 parents × ≈ 0.18 s of cover
  search (the rank-4 cost per parent) ≈ **0.65 s**, so ≈ **1 000 CPU-hours** on the core of the
  rank-4 run, with the factor 2–3 of the sample either way (500–3 000 CPU-hours; the older
  estimate without the step rules, 84 CPU-days ≈ 2 000 hours, is inside this range). A current
  desktop core is up to twice as fast (pilot above).
* **Jobs.** At `CHUNK` = 5000 vertices a piece is ≈ 1 hour on that core, which is the usual
  BOINC job length: **≈ 1 200 pieces, ≈ 2 400 jobs with the two replicas**, ≈ 2 000 CPU-hours
  on the volunteers' side (1 000–6 000). The input of a piece is ≈ 250 KB.
* **Duration.** Typical ≈ 1 hour; in rank 4 the heaviest pieces of 40 vertices took 40 times
  the median, because the dump was split in the order the walk wrote it. Shuffled (`CSEED`) the
  pieces even out (maximum / median 1.7 on the pilot); a maximum of ≈ 10 hours is a safe
  run-time bound for the submit form (expected 1 h, maximum 10 h).
* **Memory.** Stage C stayed under 200 MB in rank 4; for rank 5 expect well under 1 GB, with
  GAP's workspace capped at 4 GB by default. The exception is the fallback of `tree.g` (a cover
  with `k > KMAX`, done by `PqDescendants`), which can be heavy; it occurred for 230 parents in
  rank 4 and finished in all pieces.
* **Output.** In rank 4 there was about one candidate per parent of order $2^{10}$ (52 568 for
  52 181). If rank 5 is similar, that is up to $10^7$ candidates: tens of GB as full lines
  (≈ 4 KB each), **≈ 1.6 GB as compact lines** (≈ 160 bytes; ≈ 1.4 MB per piece of 5000
  vertices before gzip), uploaded twice for the replicas. Expanding them for the lattice is
  local work (`expand_compact.g`, part of stage L).
* **Stages A and B** stay local: A is one process, and B for rank 5 is hours of CPU plus about a
  day to generate the 5.87 million vertices of order 512, with up to a few GB per process.

## $2^{12}$: the library step of rank 4 (MATH-40, `boinc-v6`)

The search at $2^{12}$ (`run_rank.sh` of branch `math40-est12` with `NMAX = 11`, `LOGQ = 12`) runs
with `LIBROOT`: the step of the root $2^4$ (elementary abelian, rank 4) to order 512 is not a pq
call but the SmallGroups library, ids **60904–67612** of order 512 (rank 4, 2-class 2,
`CH_RANGE512` of `children.g`; 6709 groups). Stage A writes it as lines
`{"order":16,"code":0,"steps":[5],"ids":[a,b]}`; such a piece walks the subtree of each of its
groups down to the candidates of order $2^{12}$ itself (no dump, no stage C). These pieces are the
part of rank 4 that suits volunteer hosts: on the pilot (kimmy, `m40-heavy-test`) ids
60904–60913 took 27 minutes of one core, 0.35 GB of GAP and 0.8 GB of pq's temporary files, with
`STREAM` and `STREAMFILE` (descendants read from pq's file one at a time). The other pieces of rank
4 at $2^{12}$ (vertices of order 256 whose pq step writes tens of GB) stay on our machines.

`boinc-v6` differs from `boinc-v5` in:

* **ANUPQ** `0690fc2` of `pq-gz-library`: the audit fixes, union-find and PQ_NOSTAB (`ecdf1a7`)
  plus PQ_GZ and PQ_NOCLASSFILE, which are unused here. Its pq *binary* is the one of the $2^{12}$
  runs on our machines (`pqrun.sh` with `anupq-src` = `ecdf1a7`; the GZ code is off without the
  environment switches). Its *GAP library* is not: those runs keep the library of the anupq 3.3.2
  release, the image has the fork's (3.3.3dev, with e.g. 0018fb5, automorphisms sent in pq's own
  pcp). The groups handed to pq here are SmallGroups and pq's own output, already in pq's pcp, so
  the results are expected to agree; the pilot piece checks it rather than assume it.
  (`boinc-v5` has the `correctness` line, `c05b729`, used for $2^{11}$.)
* **`run_piece.sh`** accepts the `"ids":[a,b]` field after `"steps"`, and the flags `THMA1`,
  `STREAM`, `STREAMFILE`; `PQ_BINARY` names the pq behind `binary_nostab` for a run outside the
  image (at $2^{12}$ the one-stage NOSTAB path is not reached: `onestage` stays empty; since MATH-40, 2.12.2026, every step
  into the leaves runs with PQ_NOSTAB, which leaves the pieces byte for byte the same and adds no stat key).
* **`make_batch.sh -q 12`** writes `nmax=11 logq=12` into the header (the default stays 11).
* **The workflow** builds the image, runs the pilot piece (ids 60904–60913) in it on both
  architectures and pushes only if `pilot12/check.py` finds the stat counters (without `ms_*`) and
  the sha256 of the candidate lines equal to the reference run on kimmy
  (`kimmy/tm/20261122-193259-m40-heavy-test-8cc20e4`: 118 candidates, `00af71cd…`, the counters in
  `pilot12/b_dL10.stat.json`; since MATH-40 of 30.11.2026 the header has `covermax=11` and the reference is
  `kimmy/tm/20261129-210648-m40-cov-pilotref-8ba829c`: the same counters plus 312 candidates of order $2^{12}$, 430 lines,
  `f01c922d…`; `boinc-v6` itself was built against the old one). A failed pilot publishes no image of that architecture (the other
one may already be pushed: then redo the tag; BUDA needs both digests). Every later tag runs the same
  check: a code change that alters this piece needs a new reference.

The batch: one piece per 10 ids (671 pieces, the last one 9 ids), two replicas, flags
`THMA,THMA1,THMB,TAH19,TIGHT,LIBROOT,NOSTAB,STREAM,STREAMFILE` (those of the pilot):

```bash
i=60904; k=0
while [ $i -le 67612 ]; do j=$((i + 9)); [ $j -le 67612 ] || j=67612
  printf '{"order":16,"code":0,"steps":[5],"ids":[%d,%d]}\n' $i $j > in/in_dL$(printf %04d $k)
  i=$((j + 1)); k=$((k + 1)); done
boinc/make_batch.sh -q 12 -F THMA,THMA1,THMB,TAH19,TIGHT,LIBROOT,NOSTAB,STREAM,STREAMFILE 4 batch_dL in/in_dL*
```

≈ 300 CPU-hours for one replica (the pilot's rate; the ids are not uniform), ≈ 600 with both.

**On BOINC Central** (26.11.2026): BUDA app `ds12` ("Dimension subgroups: the 2-group search of
order 2^12"; input `piece.txt`, output `result.txt`, 64 MB, gzip, 7 days), variants `intel_cpu`
and `arm_cpu` from `buda/ds12/` (sandbox names `Dockerfile_ds12_{intel,arm}_v6`, `main_ds12.sh`:
not `main.sh`, which the other apps' variants use), image `boinc-v6` (code `512050c`; amd64
`sha256:d897923d…`, arm64 `sha256:0a2b93b7…`, both pilots equal to the reference). **Batch 195**
(`buda_38542_1795678473`): `ds12-dL-v1.zip`, 1342 jobs, expected 0.03 days, maximum 0.5 days
(on BOINC's 4.3 GFLOPS reference host); manifest and zip on kimmy in `/srv/boinc-inputs/ds12-dL-v1/`,
results collected by boinc-fetcher into `/srv/boinc-results/195/`.

Disk and time per piece are known only for the pilot (0.8 GB of pq's files in the container's
`/tmp`, 27 minutes); a piece that fails or is cut off on volunteer hosts is resubmitted, or run
on our machines in the image itself (the same digest, under docker, podman or apptainer), which
gives a replica `collect.sh` accepts. A native run (`run_piece.sh` under `pqrun.sh`, `GAP` = its
wrapper) is not such a replica: it writes `# code unknown` unless `COMMIT` is written beside the
code, and it uses the 3.3.2 GAP library of ANUPQ, so agreement there is expected, not guaranteed.

**Back into the run.** The run's own LIBROOT piece is the one line of stage A
(`B/in_dNNNNN`, one line for all 6709 ids at the default `CH_DEFERCHUNK`) or its hand-cut
parts. Before `boinc-merge.sh`, put the 671 `in_dL####` files into the run's `B/` and move the
run's own LIBROOT pieces (and any of their `b_*` results) out of `B/` (to `held/`): otherwise
`run_rank.sh` walks those ids again and `rank_sum.py` (`B/b_*.json`) counts them twice. These
pieces have no dump: `make_batch.sh` is called without `-d`.

## $2^{12}$: the root step to $2^{10}$ of ranks 5 and 6 (MATH-40, `boinc-v7`)

At $2^{12}$ the step of the elementary abelian root $2^d$ ($d = 5, 6$) straight to order $2^{10}$ is neither a pq call
(it does not finish) nor the SmallGroups library (1024 is outside it): `compute/pq2048/rootgen.g` lists its classes as
orbits of $GL(d,2)$ and filters them as `tree.g` would (TAHV, $(\Gamma_{12})$). Every kept vertex
`{"order":1024,"code":…}` is the start of one walk to the candidates of order $2^{12}$, like a piece of stage C.
The rest of ranks 5 and 6 at $2^{12}$ (stages A–C, LIBROOT ranges) was done on our machines.

* **Image `boinc-v7`** = code `fda974d` (branch `math40-est12`): `tree.g` with TAHV, SIEVE and NOSTAB for leaves;
  `run_piece.sh` takes the flags `TAHV`, `SIEVE`. The workflow's pilot (LIBROOT ids 60904–60913) agrees with the
  reference on both architectures. `pilotroot/` holds six root-step vertices (four of rank 5, two of rank 6; four with
  candidates) with the native pilots' stat and candidate sha256 (`kimmy/tm/20261210-133808-m40-rootpilot-r5-74c0e54`,
  `kimmy/tm/20261210-160106-m40-rootpilot-r6-fda974d`): in `boinc-v7` all six agree on amd64 and arm64 (workflow
  `boinc-root-check`, branch `boinc-check/v7`, run 48802996525: 6 of 6 on each architecture, and both negative controls — a wrong sha256, a changed stat counter — refused).
* **The vertices**: `ax42/tm/20261211-124857-m40-roots12-gen-fda974d` (all classes built, `NPARTS=1`): rank 5 —
  62 503 classes, all kept, `dump.jsonl` sha256 `a97e0497…`; the pilot's sample (classes ≡ 37 mod 200) sits at
  those lines. Durable copy: `$JOB_CACHE/m40-roots-r{5,6}/` on ax42.
* **The batch** (rank 5): 100 consecutive dump lines per piece (626 pieces, `c_r5_0000` … `c_r5_0625`), two replicas,
  flags of the run:

  ```bash
  split -l 100 -a 4 -d dump.jsonl in5/c_r5_
  boinc/make_batch.sh -q 12 -F THMA,THMA1,THMB,TAH19,TIGHT,LIBROOT,NOSTAB,STREAM,STREAMFILE,TAHV,SIEVE 5 ds12-root-r5-v1 in5/c_r5_*
  ```

  `c_r5_0000` run in `boinc-v7` under docker on kimmy as BUDA runs it (`kimmy/tm/20261211-135555-m40-root-boinc-piece-test-nogit`,
  one CPU): input sha256 = the manifest's, wall 1 406 s, peak memory 233 MB, 326 candidates. This piece is light (59
  parents of order $2^{11}$ per vertex against 322 on average in the pilot, 14 s per vertex against 33.7 s), so the
  estimate comes from the pilot: ≈ 0.04 days per piece on average, ≈ 580 CPU-hours per replica. Submit bounds:
  expected 0.05 days, maximum 0.5 days.
* **Rank 6**: 4 998 classes, all kept, `dump.jsonl` sha256 `6e1088c2…` (pilot sample at lines ≡ 37 mod 100); 10 vertices
  per piece (500 pieces `c_r6_0000` … `c_r6_0499`; by the pilot ≈ 1.1 CPU-hours per piece on average (median ≈ 0.6),
  the heaviest vertex 1 567 s, ≈ 560 CPU-hours per replica; no full rank-6 piece was timed in the image):

  ```bash
  split -l 10 -a 4 -d dump.jsonl in6/c_r6_
  boinc/make_batch.sh -q 12 -F THMA,THMA1,THMB,TAH19,TIGHT,LIBROOT,NOSTAB,STREAM,STREAMFILE,TAHV,SIEVE 6 ds12-root-r6-v1 in6/c_r6_*
  ```

* Zips and manifests: kimmy `/srv/boinc-inputs/ds12-root-r{5,6}-v1/` (zip sha256 `44c3df9b…` and `0aa66023…`).
* **Back into the run.** These pieces have no dump; their stat files and candidates are those of stage C for the
  removed root step (`B/root_*.removed` of `$JOB_CACHE/m40-r{5,6}-12t` on ax42, where `m40-r56-12t-prod` ran). The candidates go through the lattice (variant B)
  as in stage L of `run_rank.sh`.

* **Five vertices that no memory was enough for (`AUTK`).** Batches 244/245 (BOINC, 2026-12-11): 626 + 500 pieces; after a
  rerun on kimmy (`kimmy/tm/20261213-080140-m40-root12-rerun-f24baf1`) every piece but `c_r6_0483`, `0484`, `0490`, `0492`
  agreed in two replicas or has one (`c_r6_0355`). Those four ran out of 17 GB whole. Split into one-vertex pieces
  (`kimmy/tm/20261213-200936-m40-root12-vsplit-f24baf1`), 35 of the 40 vertices took 1–15 min and < 200 MB, and five
  (dump lines 4836, 4839, 4843, 4909, 4924) ran out of 3.5 and 17 GB with pq idle: the memory goes to autpgrp's
  `AutomorphismGroupPGroup` (called by ANUPQ's `PQ_AUT_GROUP`), whose "Over" start (the stabiliser of a partition of
  $G/\Phi(G)$) is all of GL(6,2) there (2.0e10), so it lists the orbit of the multiplicator's subspace $U$ in a hash table
  (`ax42/tm/20261214-005646-m40-heavyvert-diag`, `…-020516-m40-heavyvert-aut`); the "Char" start does no better
  (`…-022305-m40-heavyvert-autchar`). These vertices have $G_{ab} = 2^4 \times 4^2$: $K = \langle x : x^2 \in G' \rangle \Phi(G)$
  is characteristic with $K/\Phi$ of dimension 4 (computed as $h^{-1}(\Omega_1(G/G'))\,\Phi(G)$, $h: G \to G/G'$). The flag `AUTK` of `tree.g` adds $K$ and $C_G(K)\Phi(G)$ to autpgrp's
  characteristic subgroups and uses its "Char" start: the start group is a parabolic subgroup (3.1e7) and Aut(G) takes
  0.2–25 s (`…-024826-m40-heavyvert-autk`; on two light vertices the order of Aut(G) equals "Over"'s). Checks
  of this `tree.g` (c980b90): the order of Aut(G) with `AUTK` equals "Over"'s on all SmallGroups of order 64, 128, 243,
  625, those of order 256 with number $\equiv 1 \pmod{41}$ and four more (4050 groups listed, homocyclic ones skipped;
  0 differences), while a non-characteristic maximal subgroup in place of $K$ gives 318 differences
  (`ax42/tm/20261214-064846-m40-autk-cmp4-c980b90`; for the nine dump vertices only the order with `AUTK` is printed:
  "Over" does not finish on the heavy ones);
  with the image and this `tree.g` and `run_piece.sh` mounted (`ax42/tm/20261214-040844-m40-autk-check2-c980b90`), the six
  `pilotroot/` pieces with `AUTK` = their references (stat and candidate sha256, four with 1–3 candidates), four light
  vertices with and without `AUTK` byte for byte the same, the five heavy vertices 5–11 min, < 160 MB, no candidates.
  The four pieces whole with `AUTK` (`ax42/tm/20261214-040904-m40-root12-autk-pieces-c980b90`): 1.6–2.6 h, < 0.8 GB,
  no candidates; there too `c_r6_0355` got its second replica (no `AUTK`), equal to kimmy's but for the `# code` line.
  Equality with and without `AUTK` would hold as well if the flag were silently not installed; that it was is shown by the
  heavy vertices, which finish only with it.
  The next image (`boinc-v8`) carries `AUTK` in its `tree.g`; `boinc-v7` pieces stay as they are (`AUTK` changes how
  Aut(G) is found, not Aut(G); its generators differ, so orbit representatives, i.e. the codes of children and candidates,
  may differ in principle — the same classes and stat counters; on the checks above the results were byte for byte equal).

## Limits

* The variants name the image by digest, and the package has to be public for volunteers' hosts
  to pull it. Every change of the code in the image is a new tag `boinc-vN` and new digests in
  both variants.
* BUDA has no replication of its own and no memory requirement per job; both are handled here by
  two replicas per piece and by keeping stage B local.
