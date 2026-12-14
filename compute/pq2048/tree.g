# The 2^11 search for one rank: walk the 2-group generation tree from the elementary abelian
# 2^D by immediate descendants of every step size (PqDescendants), keep a vertex only when it has
# class <= 3, cyclic gamma_3 and passes (Г_N) of prune.g with N = LOGQ (README, Theorems 1-2;
# lossless for candidates of order <= 2^LOGQ), and on every parent R found (class 2 or 3, 2-class
# >= 3) of order <= 2^COVERMAX run the p-cover search of ../pq1024/cover.g (as desc1c.g, DEDUP):
# candidates of order 2|R| up to isomorphism.  Vertices of order 2^NMAX are not expanded.
# Input: D, NMAX, LOGQ, COVERMAX, STATFILE [, OUTFILE: candidates as desc1c.g FORMAT "pres",
# STEPRULES := true: call PqDescendants only for the steps steps.g allows (the step rules); OWNDESC
# (environment PQ2048_OWNDESC=1): step-1 children from children.g instead of PqDescendants].
# STATFILE, by log2 of the order k = D..NMAX:
#   vert[k]   vertices kept;  cut[k]  descendants of class <= 3 with cyclic gamma_3 cut by (Г_N);
#   par[k]    parents among the kept;  cand[k+1] candidates of order 2^(k+1) (classes);
#   (all times: CPU ms with the pq process)
#   ms_desc[k]  ms spent in PqDescendants on the vertices of order 2^k;  ms_cover[k]  in the cover search;
#   ms_steps[k] in steps.g;  calls[k], skipped[k]  PqDescendants calls made / skipped by the rules;
#   noexp[k]  vertices with no call at all.
# Splitting one rank into pieces (run_rank.sh):
#   DUMPLEVEL, DUMPFILE — a kept vertex of order 2^k, DUMPLEVEL <= k < NMAX, is counted and searched
#     here as usual but not expanded: a line {"order":..,"code":..} goes to DUMPFILE instead;
#   STARTFILE — the walk starts from the vertices of such a file instead of 2^D (they are not
#     counted again: the run that wrote them counted them).
#   DEFERFILE — with DUMPLEVEL: a step s of a vertex of order 2^k with k + s > DUMPLEVEL is not
#     taken here (its list of descendants would be built whole in one process: stage A of rank 4
#     ran out of memory that way); a line {"order":..,"code":..,"steps":[s]} goes to DEFERFILE instead, and a run
#     with that line in its STARTFILE takes exactly those steps of that vertex.
#     With LIBROOT (children.g) a deferred step of the root to order 512 is written as one line per
#     CH_DEFERCHUNK (default 50000) library ids, {..,"steps":[s],"ids":[a,b]}: the pieces of stage B.
#   THMA (environment PQ2048_THMA=1) — Theorem A of README: a kept-to-be vertex of order 2^(LOGQ-2),
#     2-class 2, with elementary abelianization is dropped before (G_N) (counted in thmA[k]).
#   THMA1 (environment PQ2048_THMA1=1, with THMB and TAH19) — Theorem A1 of README: a kept-to-be vertex of
#     order 2^(LOGQ-2), 2-class 2, whose abelianization has at most one invariant >= 4, is dropped before
#     (G_N): Theorem B drops its step-1 children of class 3 and Tahara's rule those of class <= 2
#     (counted in thmA1[k]; the elementary ones stay in thmA[k] when THMA is set).
#   THMB (environment PQ2048_THMB=1) — Theorem B of README: for a vertex of order 2^(LOGQ-2), 2-class 2,
#     whose abelianization has fewer than two invariants >= 4, its step-1 children of class 3 are
#     dropped before (G_N) (counted in thmB[k+1]).  (Building only the class-2 children, CH_StepC(V, 3),
#     is correct too but slower than PqDescendants: Aut(V) and the orbits in GAP.)
#   TAH19 (environment PQ2048_TAH19=1) — a leaf of order 2^(LOGQ-1) = 2^NMAX whose abelianization has at
#     most one invariant >= 4 is dropped before (G_N) and the cover search (counted in tah19[k]): a candidate Q
#     over it has Q_ab = H_ab (n lies in gamma_2(Q)), so D_4(Q) = gamma_4(Q) = 1 by Tahara, J. Algebra 45
#     (1977), Corollary 19 (Passi, LNM 715, Theorem 10.1), hence D_5(Q) = 1: Q is no counterexample.
#   TAHV (environment PQ2048_TAHV=1) — Tahara's rule on subtrees (README): a vertex of 2-class >= 2 whose
#     abelianization has at most one invariant >= 4 is dropped with its whole subtree (tahV[k], tahV0[k]); below.
#   TIGHT (environment PQ2048_TIGHT=1) — (G_N) of a class-2 vertex of order 2^(LOGQ-1) by PR_Tight2
#     (prune.g, the tightness lemma) instead of PR_Data.
#   NOSTAB (environment PQ2048_NOSTAB=1) — every step s of a vertex G of order 2^k with k + s = NMAX (the
#     children are leaves) calls pq with PQ_NOSTAB set (ANUPQData.binary_nostab, pqrun.sh): no automorphism
#     groups of the children (no counter of its own: the stat file stays as before, so that pieces, the BOINC
#     pilot and lib_check.sh compare with older runs); a step 1 of a vertex of order 512 (LOGQ = 11) with
#     TR_OneStage(G) moreover in one stage (RankInitialSegmentSubgroups := 100; counted in onestage[k]).  The default stages compute stabilisers
#     of the reduced p-covers, in GAP one by one when Aut(G) is insoluble: 3/4 of the time of a heavy vertex
#     of order 512.  (Until MATH-40, 2.12.2026, only k = 9, s = 1, and only with TR_OneStage: at LOGQ = 12
#     it never fired.)
#   GZ (environment PQ2048_GZ=1, with PQ2048_STREAM=1 and PQ2048_STREAMFILE=1; children.g) — pq writes the
#     descendants of each step gzip-compressed (GAP_library.gz), the walk reads them from there, and pq's
#     unread <ident>_class<n> files are not written: 5-24 times less temporary disk on the 5 order-256
#     vertices checked (0.6-3.8 GB plain), the same walk and time (README "Compressed pq output").
#   SIEVE (environment PQ2048_SIEVE=1) — the step sieve of README: when a vertex chooses its own steps
#     (no "steps" in its STARTFILE line, no CH_FILERANGE), they are taken in increasing order, and once a
#     step t gives no alive child (class <= 3, cyclic gamma_3 and (G_N); a child dropped by THMA, THMA1, THMB
#     or TAH19 before (G_N) counts as alive), the steps s > t are not taken, and with DEFERFILE their lines
#     are not written: an immediate descendant of step s > t has an immediate descendant of step t of the
#     same vertex as a quotient by a subgroup of its Frattini subgroup, and being alive passes to such
#     quotients.  Counted in sieve[k], k = log2 of the vertex's order, one per step not taken.
#   AUTK (environment PQ2048_AUTK=1) — Aut(G) by autpgrp's "Char" start with two more characteristic subgroups (below):
#     the same automorphism groups, found without listing orbits under all of GL(d,2); no counter of its own.
#   PARFILE — every parent of order 2^NMAX (a leaf: stored nowhere else) also gets a line {"order":..,"code":..}
#     there, whether or not COVERMAX reaches it, so that its cover search can be redone without the walk.
#   COVERMAX < NMAX is an error unless COVERLOW := true (a negative control only): the parents of order
#     2^NMAX are then counted in par[] but never searched, and no candidate of order 2^LOGQ is found.
#   TRACE — print each vertex (order, CodePcGroup) before it is expanded, to name the one that fails.
#   PROFILE (environment PQ2048_PROFILE=FILE) — per vertex, appended to FILE (flushed line by line):
#     {"start":k,"code":..} before it is expanded, then {"k":..,"code":..,"steps":[..],"ms_steps":..,
#     "by_step":[{"s","n" descendants,"gap","pq" CPU ms of the descendants call,"filter" ms,"kept","cut",
#     "rej" (class > 3 or gamma_3 not cyclic)}],"covers","ms_cover","livekb" (GAP heap after the vertex)}.
#   COMPACT := true — OUTFILE gets only what identifies a candidate,
#     {"order":..,"id":..,"rank":..,"code":<CodePcGroup>,"n":<exponents of the involution>},
#     about 150 bytes instead of about 4 KB; expand_compact.g rebuilds the full lines from it.
# Each vertex has one place in the tree (its parent is G/P_last(G)), so the pieces of a split
# together walk exactly the tree of the run without it.
Read("../pq1024/lib.g");
Read("../pq1024/cover.g");
Read("../pq1024/latb/export_pres.g");
Read("prune.g");
Read("steps.g");
if not IsBound(STEPRULES) then STEPRULES := true; fi;
if not IsBound(KMAX) then KMAX := 14; fi;
if not IsBound(CMAX) then CMAX := 4096; fi;
TR_Add := function(t, k, x) if not IsBound(t[k]) then t[k] := 0; fi; t[k] := t[k] + x; end;;
TR_List := t -> List([1..Length(t)], i -> function() if IsBound(t[i]) then return t[i]; fi; return 0; end());;
TR_Rt := function() local r; r := Runtimes();
  return [r.user_time + r.system_time, r.user_time_children + r.system_time_children]; end;;
TIGHT := IsBound(GAPInfo.SystemEnvironment.PQ2048_TIGHT) and GAPInfo.SystemEnvironment.PQ2048_TIGHT = "1";;
THMB := IsBound(GAPInfo.SystemEnvironment.PQ2048_THMB) and GAPInfo.SystemEnvironment.PQ2048_THMB = "1";;
# TR_OneStage(G): take the leaves of G in one stage?  Measured on order 512 (ranks 5, 6): one stage is
# faster for p-multiplicator rank <= 19, and for rank 20 when |Aut(G)| <= 8.1e8 (hundreds of
# children); slower, up to 20 times, for rank >= 21.
TR_OneStage := function(G)
  local m;
  m := Log(Size(PqPCover(G)) / Size(G), 2);
  return m <= 19 or (m = 20 and AutomorphismGroupPGroup(G).size <= 810000000);
end;;
NOSTAB := IsBound(GAPInfo.SystemEnvironment.PQ2048_NOSTAB) and GAPInfo.SystemEnvironment.PQ2048_NOSTAB = "1";;
# NOSTAB_ONESTAGE (measurements only): "auto" (default: k = 9, s = 1 with TR_OneStage), "never", "always" (every leaf step).
if not IsBound(NOSTAB_ONESTAGE) then NOSTAB_ONESTAGE := "auto"; fi;
THMA := IsBound(GAPInfo.SystemEnvironment.PQ2048_THMA) and GAPInfo.SystemEnvironment.PQ2048_THMA = "1";;
THMA1 := IsBound(GAPInfo.SystemEnvironment.PQ2048_THMA1) and GAPInfo.SystemEnvironment.PQ2048_THMA1 = "1";;
TAH19 := IsBound(GAPInfo.SystemEnvironment.PQ2048_TAH19) and GAPInfo.SystemEnvironment.PQ2048_TAH19 = "1";;
SIEVE := IsBound(GAPInfo.SystemEnvironment.PQ2048_SIEVE) and GAPInfo.SystemEnvironment.PQ2048_SIEVE = "1";;
# TAHV (environment PQ2048_TAHV=1; MATH-40): Tahara's rule on every vertex of 2-class >= 2
# (README "Tahara's rule on subtrees"): for H of 2-class c >= 2 and any descendant R of H, H = R/P_(c+1)(R), so
# H_ab = R_ab/2^c R_ab and 2H_ab = 2R_ab/2^c R_ab has the rank of 2R_ab: the number of invariants >= 4 of the
# abelianization is the same along the whole subtree under H.  A candidate Q over a parent R has Q_ab = R_ab, so
# if H_ab has at most one invariant >= 4, D_4(Q) = gamma_4(Q) = 1 (Tahara Cor. 19) for every candidate below H:
# H is dropped before (G_N) (counted in tahV[k]; counts as alive for the sieve).  Every immediate descendant has
# 2-class >= 2.  TAHV also drops such a vertex read from STARTFILE before it is expanded (tahV0[k]).
TAHV := IsBound(GAPInfo.SystemEnvironment.PQ2048_TAHV) and GAPInfo.SystemEnvironment.PQ2048_TAHV = "1";;
# TAHVNEG (environment PQ2048_TAHVNEG=1, with TAHV): negative control of the checks only — a WRONG rule (<= 2 invariants)
TAHVNEG := TAHV and IsBound(GAPInfo.SystemEnvironment.PQ2048_TAHVNEG) and GAPInfo.SystemEnvironment.PQ2048_TAHVNEG = "1";;
if TAHVNEG then TR_Few4 := H -> Number(AbelianInvariants(H), x -> x >= 4) <= 2;
else TR_Few4 := H -> Number(AbelianInvariants(H), x -> x >= 4) <= 1; fi;
SIEVENEG := SIEVE and IsBound(GAPInfo.SystemEnvironment.PQ2048_SIEVENEG) and GAPInfo.SystemEnvironment.PQ2048_SIEVENEG = "1";;
# AUTK (environment PQ2048_AUTK=1; MATH-40): how Aut(G) is computed, not what it is.  ANUPQ asks autpgrp's
# AutomorphismGroupPGroup(G) for every vertex it expands (PQ_AUT_GROUP), and so does the cover search (MC_AutMats).  For rank
# <= 14 autpgrp starts from the stabiliser in GL(d,2) of a partition of G/Phi(G) ("Over"); on 5 of the 4998 rank-6 vertices of
# order 2^10 of the root step at 2^12 that partition is trivial, so it starts from all of GL(6,2) (2.0e10) and runs out of
# memory (17 GB) listing the orbit of the multiplicator's subspace U.  Those vertices have G_ab = 2^4 x 4^2: the subgroup
# K = <x : x^2 in G'> Phi(G) is characteristic and K/Phi has dimension 4, which autpgrp does not see.  With AUTK,
# AutomorphismGroupPGroup(G) uses autpgrp's "Char" start, the stabiliser in GL(G/Phi) of a flag built from the images of its
# characteristic subgroups (StabilizingMatrixGroup), with K and C_G(K) Phi(G) added to autpgrp's own list (PGCharSubgroups):
# the start group is then a parabolic subgroup (3.1e7 there) and Aut(G) takes seconds.  Any start group containing the image
# of Aut(G) gives the same Aut(G), and a flag built from characteristic subgroups is fixed by every automorphism.  K is computed
# as defined, from G/G': K = h^-1(Omega_1(G/G')) Phi(G) with h : G -> G/G' (whether x^p lies in G' depends on x, not only on its
# coset mod Phi: (x f)^p = x^p f^p mod G', and f^p for f in Phi need not lie in G' when exp(G_ab) >= p^3; review of #216).
# Both added subgroups are characteristic in every finite p-group.  Homocyclic G keep autpgrp's "Full" start, and a call with
# an explicit second argument is passed on unchanged.  The flag changes the generators of Aut(G) autpgrp returns, so pq's and
# MC_OrbitReps's orbit representatives may in principle differ (other codes, the same classes); on the checks they did not.
TR_AutKChars := function(G)
  local p, F, h, Q, K;
  p := PrimePGroup(G);
  F := FrattiniSubgroup(G);
  h := NaturalHomomorphismByNormalSubgroupNC(G, DerivedSubgroup(G));
  Q := Image(h);
  K := ClosureGroup(F, PreImage(h, Omega(Q, p, 1)));   # Q abelian: Omega_1(Q) = {y : y^p = 1}
  return [K, ClosureGroup(F, Centralizer(G, K))];
end;;
AUTK := IsBound(GAPInfo.SystemEnvironment.PQ2048_AUTK) and GAPInfo.SystemEnvironment.PQ2048_AUTK = "1";;
# installed once per GAP session: a second Read of tree.g must not wrap the wrappers
if AUTK and not IsBound(TR_PGCharSubgroups) then
  LoadPackage("autpgrp");
  TR_PGCharSubgroups := PGCharSubgroups;
  MakeReadWriteGlobal("PGCharSubgroups");
  PGCharSubgroups := G -> Union(TR_PGCharSubgroups(G), TR_AutKChars(G));
  MakeReadOnlyGlobal("PGCharSubgroups");
  TR_AutomorphismGroupPGroup := AutomorphismGroupPGroup;
  MakeReadWriteGlobal("AutomorphismGroupPGroup");
  AutomorphismGroupPGroup := function(arg)
    if Length(arg) = 1 and Size(arg[1]) > 1 and not IsHomoCyclic(arg[1]) then
      return TR_AutomorphismGroupPGroup(arg[1], "Char");
    fi;
    return CallFuncList(TR_AutomorphismGroupPGroup, arg);
  end;
  MakeReadOnlyGlobal("AutomorphismGroupPGroup");
fi;
# TR_Consume(l): the list l of descendants walked as an iterator that unbinds each entry as it hands it
# out, so a descendant and what the tests cache on it can be collected once it is handled, instead of
# all of a vertex's descendants staying until its step is done.
TR_Consume := function(l)
  return IteratorByFunctions(rec(pos := 0, l := l, n := Length(l),
    IsDoneIterator := it -> it!.pos >= it!.n,
    NextIterator := function(it) local x;
      it!.pos := it!.pos + 1; x := it!.l[it!.pos]; Unbind(it!.l[it!.pos]); return x; end,
    ShallowCopy := it -> rec(pos := it!.pos, l := it!.l, n := it!.n)));
end;;
TR_Live := function() local g; g := GasmanStatistics();
  if IsBound(g.full) and IsBound(g.full.livekb) then return g.full.livekb; fi; return -1; end;;
TR_Run := function()
  local parf, sv, dead, alive, dsteps, wdef, tb, nd, prof, pv, ps, r0, r1, t1, nrej, nkept, ncut, ds, mc, dump, dlev, defer, fixed, S, stack, covers, G, k, s, H, c, t, r, cs, x, n, out, line, nm, j, st, steps, pqb, ost;
  S := rec(vert := [], cut := [], par := [], cand := [], fallback := [], ms_desc := [], ms_cover := [],
           ms_steps := [], calls := [], skipped := [], noexp := [], thmA := [], thmA1 := [], thmB := [], onestage := [], tah19 := []);
  # sieve only with the flag, so that the stat file without it is unchanged
  if SIEVE then S.sieve := []; fi;
  if TAHV then S.tahV := []; S.tahV0 := []; fi;
  if COVERMAX < NMAX and not (IsBound(COVERLOW) and COVERLOW = true) then
    Error("tree.g: COVERMAX = ", COVERMAX, " < NMAX = ", NMAX, ": the parents of order 2^NMAX would not be searched");
  fi;
  if IsBound(OUTFILE) then out := OutputTextFile(OUTFILE, false); SetPrintFormattingStatus(out, false); fi;
  parf := fail;
  if IsBound(PARFILE) then parf := OutputTextFile(ValueGlobal("PARFILE"), false); SetPrintFormattingStatus(parf, false); fi;
  if IsBound(STARTFILE) then
    stack := [];
    nm := InputTextFile(ValueGlobal("STARTFILE"));
    while true do
      line := ReadLine(nm);
      if line = fail then break; fi;
      if Length(line) > 2 then
        line := EvalString(ReplacedString(ReplacedString(ReplacedString(ReplacedString(ReplacedString(line,
          "{\"order\":", "["), ",\"code\":", ","), ",\"steps\":", ","), ",\"ids\":", ","), "}", "]"));
        if Length(line) = 4 then
          Add(stack, [PcGroupCode(line[2], line[1]), line[3], line[4]]);
        elif Length(line) = 3 then
          Add(stack, [PcGroupCode(line[2], line[1]), line[3], fail]);
        else
          Add(stack, [PcGroupCode(line[2], line[1]), fail, fail]);
        fi;
      fi;
    od;
    CloseStream(nm);
  else
    stack := [[ElementaryAbelianGroup(2 ^ D), fail, fail]];
    TR_Add(S.vert, D, 1);
  fi;
  prof := fail;
  if IsBound(GAPInfo.SystemEnvironment.PQ2048_PROFILE) then prof := GAPInfo.SystemEnvironment.PQ2048_PROFILE; fi;
  dlev := infinity;
  if IsBound(DUMPLEVEL) then
    dlev := ValueGlobal("DUMPLEVEL");
    dump := OutputTextFile(ValueGlobal("DUMPFILE"), false); SetPrintFormattingStatus(dump, false);
  fi;
  defer := fail;
  if IsBound(DEFERFILE) then
    defer := OutputTextFile(ValueGlobal("DEFERFILE"), false); SetPrintFormattingStatus(defer, false);
  fi;
  j := 0;
  while stack <> [] do
    G := Remove(stack);
    fixed := G[2]; CH_IDS := G[3]; G := G[1];
    if IsRecord(G) then G := PcGroupCode(G.code, G.order); fi;
    PrimePGroup(G);   # stored: ANUPQ asks for the option Prime on library/code groups otherwise
    k := Log(Size(G), 2);
    if IsBound(TRACE) then Print("vertex ", Size(G), " ", CodePcGroup(G), "\n"); fi;
    if TAHV and not IsElementaryAbelian(G) and TR_Few4(G) then TR_Add(S.tahV0, k, 1); continue; fi;
    if prof <> fail then
      FileString(prof, Concatenation("{\"start\":", String(k), ",\"code\":", String(CodePcGroup(G)), "}\n"), true);
      pv := rec(steps := 0, by_step := []);
    fi;
    if fixed <> fail then
      # a deferred step of a vertex counted by the run that wrote it
      steps := fixed;
    elif STEPRULES then
      st := TS_Steps(G, NMAX, LOGQ);
      steps := st.steps;
      TR_Add(S.ms_steps, k, st.ms);
      if prof <> fail then pv.steps := st.ms; fi;
    else
      steps := [1 .. NMAX - k];
    fi;
    if fixed = fail then
      TR_Add(S.calls, k, Length(steps));
      TR_Add(S.skipped, k, NMAX - k - Length(steps));
      if steps = [] then TR_Add(S.noexp, k, 1); fi;
    fi;
    # the deferred steps of G: one line each into DEFERFILE
    wdef := function(dsteps)
      local s, r, n;
      for s in dsteps do
        if LIBROOT and IsElementaryAbelian(G) and k + s = 9 then
          # CH_LibRoot takes this step from SmallGroups(512): one line per CH_DEFERCHUNK ids
          r := CH_RANGE512.(Log(Size(G), 2));
          n := r[1];
          while n <= r[2] do
            WriteAll(defer, Concatenation("{\"order\":", String(Size(G)), ",\"code\":", String(CodePcGroup(G)),
              ",\"steps\":[", String(s), "],\"ids\":[", String(n), ",", String(Minimum(r[2], n + CH_DEFERCHUNK - 1)), "]}\n"));
            n := n + CH_DEFERCHUNK;
          od;
        else
          WriteAll(defer, Concatenation("{\"order\":", String(Size(G)), ",\"code\":", String(CodePcGroup(G)),
            ",\"steps\":[", String(s), "]}\n"));
        fi;
      od;
    end;
    dsteps := [];
    if defer <> fail then
      dsteps := Filtered(steps, s -> k + s > dlev);
      steps := Filtered(steps, s -> k + s <= dlev);
    fi;
    # the step sieve (README): only when G chose its own steps; they are taken in increasing order
    sv := SIEVE and fixed = fail and not IsBound(CH_FILERANGE) and steps <> [];
    if sv then steps := SortedList(steps); fi;
    dead := false;
    if not sv then wdef(dsteps); fi;
    t := TS_Cpu();
    covers := [];
    for s in steps do
      if sv and dead then TR_Add(S.sieve, k, 1); continue; fi;
      alive := 0;
      r0 := TR_Rt();
      # Theorem B (README): order 2^(LOGQ-2), 2-class 2, fewer than two invariants >= 4 in G_ab =>
      # every step-1 descendant passing (G_LOGQ) has class <= 2: the others skip (G_N).
      tb := THMB and s = 1 and k = LOGQ - 2 and MS_PClass(G) = 2
            and Number(AbelianInvariants(G), x -> x >= 4) < 2;
      if NOSTAB and k + s = NMAX and IsBound(ANUPQData.binary_nostab) then
        # the children are leaves (order 2^NMAX, never expanded): pq need not compute their automorphism
        # groups (PQ_NOSTAB: the stabilisers of the final stage only, setup_reps.c; the descendants are the
        # same).  Step 1 of an order-512 vertex (LOGQ = 11) in one stage (no reduced p-covers, whose stabilisers GAP
        # computes one by one when Aut(G) is insoluble) when TR_OneStage(G), calibrated there, says it is faster;
        # at order 1024 it did not pay (README "No automorphism groups for leaves").
        ost := false;
        if NOSTAB_ONESTAGE = "always" then ost := true;
        elif NOSTAB_ONESTAGE = "auto" then ost := k = 9 and s = 1 and TR_OneStage(G); fi;
        pqb := ANUPQData.binary; ANUPQData.binary := ANUPQData.binary_nostab;
        if ost then PushOptions(rec(RankInitialSegmentSubgroups := 100)); fi;
        ds := CH_Desc(G, s);
        if ost then PopOptions(); TR_Add(S.onestage, k, 1); fi;
        ANUPQData.binary := pqb;
      else
        ds := CH_Desc(G, s);
      fi;
      r1 := TR_Rt(); t1 := TS_Cpu(); nrej := 0; nkept := 0; ncut := 0; nd := 0;
      if IsList(ds) then ds := TR_Consume(ds); fi;
      for H in ds do
        nd := nd + 1;
        c := NilpotencyClassOfGroup(H);
        if c > 3 then nrej := nrej + 1; continue; fi;
        if tb and c = 3 then TR_Add(S.thmB, k + s, 1); nrej := nrej + 1; alive := alive + 1; continue; fi;
        if c = 3 and not IsCyclic(LowerCentralSeriesOfGroup(H)[3]) then nrej := nrej + 1; continue; fi;
        # Theorem A (README): order 2^(LOGQ-2), 2-class 2, H_ab elementary => no step-1 descendant
        # passes (G_LOGQ); H is no parent (2-class 2) and steps >= 2 pass NMAX = LOGQ - 1.
        if THMA and k + s = LOGQ - 2 and NMAX = LOGQ - 1 and c <= 2 and MS_PClass(H) = 2
           and ForAll(AbelianInvariants(H), x -> x = 2) then
          TR_Add(S.thmA, k + s, 1); alive := alive + 1; continue;
        fi;
        # Theorem A1 (README): the same with at most one invariant >= 4 in H_ab; its step-1 children are
        # dropped by Theorem B (class 3) and Tahara's rule (class <= 2), so H itself is.
        if THMA1 and THMB and TAH19 and k + s = LOGQ - 2 and NMAX = LOGQ - 1 and c <= 2 and MS_PClass(H) = 2
           and Number(AbelianInvariants(H), x -> x >= 4) <= 1 then
          TR_Add(S.thmA1, k + s, 1); alive := alive + 1; continue;
        fi;
        # Tahara 1977, Cor. 19: a leaf with at most one invariant >= 4 in H_ab has no counterexample above it.
        if TAH19 and k + s = LOGQ - 1 and NMAX = LOGQ - 1
           and Number(AbelianInvariants(H), x -> x >= 4) <= 1 then
          TR_Add(S.tah19, k + s, 1); alive := alive + 1; continue;
        fi;
        if TAHV and TR_Few4(H) then TR_Add(S.tahV, k + s, 1); alive := alive + 1; continue; fi;
        if TIGHT and c <= 2 and k + s = LOGQ - 1 then
          # the tightness lemma: the same answer as PR_Data(H, LOGQ).p5b, about 16 times faster
          if not PR_Tight2(H, LOGQ) then TR_Add(S.cut, k + s, 1); ncut := ncut + 1; continue; fi;
        elif not PR_Data(H, LOGQ).p5b then TR_Add(S.cut, k + s, 1); ncut := ncut + 1; continue; fi;
        nkept := nkept + 1;
        alive := alive + 1;
        TR_Add(S.vert, k + s, 1);
        if k + s < NMAX then
          if k + s >= dlev then
            WriteAll(dump, Concatenation("{\"order\":", String(Size(H)), ",\"code\":", String(CodePcGroup(H)), "}\n"));
          else
            if k + s >= 9 then
              # kept as its code until it is popped: an id-range piece pushes tens of thousands
              Add(stack, [rec(code := CodePcGroup(H), order := Size(H)), fail, fail]);
            else
              Add(stack, [H, fail, fail]);
            fi;
          fi;
        fi;
        if c >= 2 and MS_PClass(H) >= 3 then
          TR_Add(S.par, k + s, 1);
          if parf <> fail and k + s = NMAX then
            WriteAll(parf, Concatenation("{\"order\":", String(Size(H)), ",\"code\":", String(CodePcGroup(H)), "}\n"));
          fi;
          if k + s <= COVERMAX then
            # kept as its code, like the stack: rebuilt for the cover search below
            Add(covers, rec(code := CodePcGroup(H), order := Size(H)));
          fi;
        fi;
      od;
      if prof <> fail then
        Add(pv.by_step, Concatenation("{\"s\":", String(s), ",\"n\":", String(nd),
          ",\"gap\":", String(r1[1] - r0[1]), ",\"pq\":", String(r1[2] - r0[2]),
          ",\"filter\":", String(TS_Cpu() - t1), ",\"kept\":", String(nkept), ",\"cut\":", String(ncut),
          ",\"rej\":", String(nrej), "}"));
      fi;
      Unbind(ds); H := fail;
      # step s gave no alive child: no larger step can (README, the step sieve)
      if alive = 0 then dead := true; fi;
      # negative control of the checks only (sieve_test.sh): a WRONG sieve that drops every step after the first
      if SIEVENEG then dead := true; fi;
    od;
    if sv then
      if dead then TR_Add(S.sieve, k, Length(dsteps)); else wdef(dsteps); fi;
    fi;
    TR_Add(S.ms_desc, k, TS_Cpu() - t);
    mc := TS_Cpu();
    # the cover search on each parent just found
    for H in covers do
      H := PcGroupCode(H.code, H.order);
      PrimePGroup(H);
      k := Log(Size(H), 2);
      t := TS_Cpu();
      r := MC_Data(H);
      if r.count > 0 then
        if r.k > KMAX or r.count > CMAX then
          TR_Add(S.fallback, k, 1);
          cs := [];
          for x in MS_Desc(H, 1) do
            if NilpotencyClassOfGroup(x) <> 3 then continue; fi;
            n := MS_MonoInvolution(x);
            if n <> fail then Add(cs, rec(Q := x, n := n)); fi;
          od;
        else
          cs := List(MC_OrbitReps(r, List(MC_Candidates(r, false), y -> y.f)), f -> MC_Quotient(r, f));
        fi;
        TR_Add(S.cand, k + 1, Length(cs));
        if IsBound(OUTFILE) then
          for x in cs do
            j := j + 1;
            if IsBound(COMPACT) and COMPACT = true then
              WriteAll(out, Concatenation("{\"order\":", String(2 * Size(H)), ",\"id\":", String(j),
                ",\"rank\":", String(D), ",\"code\":", String(CodePcGroup(x.Q)),
                ",\"n\":", ReplacedString(String(ExponentsOfPcElement(Pcgs(x.Q), x.n)), " ", ""), "}\n"));
              continue;
            fi;
            line := CP_Line(2 * Size(H), j, x.Q, 5, [x.n]);
            WriteAll(out, Concatenation(line{[1 .. Length(line) - 2]}, ",\"rank\":", String(D),
              ",\"code\":", String(CodePcGroup(x.Q)),
              ",\"n\":", ReplacedString(String(ExponentsOfPcElement(Pcgs(x.Q), x.n)), " ", ""), "}\n"));
          od;
        fi;
      fi;
      TR_Add(S.ms_cover, k, TS_Cpu() - t);
    od;
    if prof <> fail then
      FileString(prof, Concatenation("{\"k\":", String(Log(Size(G), 2)), ",\"code\":", String(CodePcGroup(G)),
        ",\"steps\":", ReplacedString(String(steps), " ", ""), ",\"ms_steps\":", String(pv.steps),
        ",\"by_step\":[", JoinStringsWithSeparator(pv.by_step, ","), "],\"covers\":", String(Length(covers)),
        ",\"ms_cover\":", String(TS_Cpu() - mc), ",\"livekb\":", String(TR_Live()), "}\n"), true);
    fi;
  od;
  if IsBound(OUTFILE) then CloseStream(out); fi;
  if parf <> fail then CloseStream(parf); fi;
  if dlev < infinity then CloseStream(dump); fi;
  if defer <> fail then CloseStream(defer); fi;
  out := OutputTextFile(STATFILE, false); SetPrintFormattingStatus(out, false);
  WriteAll(out, Concatenation("{\"rank\":", String(D), ",\"nmax\":", String(NMAX), ",\"logq\":", String(LOGQ),
    ",\"covermax\":", String(COVERMAX)));
  for nm in RecNames(S) do
    WriteAll(out, Concatenation(",\"", nm, "\":", ReplacedString(String(TR_List(S.(nm))), " ", "")));
  od;
  WriteAll(out, "}\n");
  CloseStream(out);
end;;
TR_Run();
QUIT;
