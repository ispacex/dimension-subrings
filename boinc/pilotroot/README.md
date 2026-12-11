# Root-step pieces for checking an image (MATH-40)

Six start vertices of order 2^10 of the root step at 2^12 (`compute/pq2048/rootgen.g`, LOGQ 12, filtered as
`tree.g` with TAHV and (Г_12)): four of rank 5 from the native pilot `kimmy/tm/20261210-133808-m40-rootpilot-r5-74c0e54`
and two of rank 6 from `kimmy/tm/20261210-160106-m40-rootpilot-r6-fda974d`, three with candidates of order 2^12 and
three without (picked by `kimmy/tm/20261211-125055-m40-rootpilot-refs-nogit`). For each: `NAME.piece.txt` (the
`run_piece.sh` input with the flags of those runs), `NAME.stat.json` (the pilot's STATFILE without `ms_*`) and, in
`refs.tsv`, the sha256 of its candidate lines (compact). `.github/workflows/boinc-root-check.yml` runs them in a
published image and compares with `boinc/pilot12/check.py`. The pilots ran `tree.g` natively (GAP 4.15 on kimmy, the
fork's ANUPQ library) with `PQ2048_GZ` as well; GZ only changes how pq's files are stored.
