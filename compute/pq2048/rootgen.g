# rootgen.g — the root step of a rank-D walk to order 2^(LOGQ-2) (MATH-40): the immediate descendants V = R/U of the
# elementary abelian root E = 2^D of step s = LOGV-D (LOGV = LOGQ-2 by default), one per isomorphism class, generated as orbits of GL(D,2)
# instead of by PqDescendants (which does not finish on these steps) or the SmallGroups library (order 2^(LOGQ-2) =
# 1024 for LOGQ = 12 is outside it).  README "The root step to 2^(LOGQ-2) (rootgen.g)".
#
# R = PqPCover(E), M = the multiplicator (the last m pcgs elements of R, m = D(D+1)/2; every one is in the nucleus),
# W = R' <= M (w = D(D-1)/2).  The step-s descendants of E are R/U, U <= M of codimension s (u = m - s), and two are
# isomorphic iff the U are in one orbit of Aut(E) = GL(D,2) acting on M (through lifts of automorphisms to R).  With
# i = dim(U ∩ W), V_ab has i - imin invariants >= 4, imin = w + u - m (roots12.g), so V is dropped by Theorem A
# (i = imin), A1 / TAHV (i = imin + 1) and kept to be tested for i >= imin + 2.
#
# Orbits, in two stages (i fixed):
#   1. the orbits of GL(D,2) on the i-dimensional subspaces A of W, as the orbits on their annihilators Z <= W* (c =
#      w - i dimensional), each a set of 2^c - 1 points of the permutation action on W* \ 0: a ladder (orbit reps of
#      dimension j + 1 are Z + v for a rep Z of dimension j and v over the orbits of Stab(Z) off Z; duplicates removed
#      by RepresentativeAction on sets); with the stabiliser H_A;
#   2. for each A, the orbits of H_A on Y_A = {U : dim U = u, U ∩ W = A}: U/A is the graph of a linear map from a
#      (u - i)-dimensional subspace B of M/W to W/A, so |Y_A| = [D, u-i]_2 * 2^((u-i)(w-i)); all of Y_A is listed and
#      its orbits taken (U and U' with U ∩ W = U' ∩ W = A are conjugate under GL iff under H_A).
# Completeness check, per i: sum over the A reps of |G|/|H_A| = [w, i]_2 (stage 1), and sum over the U reps of
# |G|/|H_A| * |H_A-orbit of U| = 2^((w-i)(u-i)) [w, i]_2 [m-w, u-i]_2 (the exact number of U, as roots12.g).
# NEGCTL := "A" or "U" (negative control only): one A rep, or one U orbit, of the first i with more than one is left out
# before the sums: the check must then fail.
#
# Each class V (built as roots12.g: the quotient, re-coded) is checked (order, rank, 2-class 2, the number of
# invariants >= 4) and filtered exactly as tree.g filters a child of order 2^(LOGQ-2) (class 2 or 1, 2-class 2):
# Theorems A, A1 and TAHV by i, then (Г_LOGQ) (PR_Data(V, LOGQ).p5b; TIGHT acts only on leaves); a kept V gets a dump
# line {"order":2^(LOGQ-2),"code":..} in OUTFILE, the STARTFILE of stage-C pieces of tree.g (which chooses its steps).
#
# Input: D, LOGQ, STATFILE, [LOGV (default LOGQ - 2: the order 2^LOGV of the V; for the checks also lower, where tree.g
#   drops by TAHV only, which is again i <= imin + 1), OUTFILE (dump; none: no V is built), KEEP := "tahv" (i >= imin + 2) or "all" (every i,
#   no filter by i, no (Г): the validation against SmallGroups), GAMMA := true ((Г_LOGQ) on the kept), IDFILE (one
#   line per class with its IdGroup, for order <= 256 only), PART, NPARTS (build only the classes with number
#   = PART mod NPARTS; the counts are always whole), NEGCTL].
# STATFILE: {"D","logq","s","m","w","u","imin","gl","keep","by_i":[{"i","A_orbits","A_sum","A_exact","U_orbits",
#   "U_sum","U_exact","ok"}...],"classes","built","kept","ms":{..},"ok"}.
Read("../pq1024/lib.g");
Read("../pq1024/cover.g");
Read("prune.g");
if not IsBound(LOGV) then LOGV := LOGQ - 2; fi;
if not IsBound(KEEP) then KEEP := "tahv"; fi;
if not KEEP in ["tahv", "all"] then Error("rootgen.g: KEEP must be \"tahv\" or \"all\""); fi;
if not IsBound(GAMMA) then GAMMA := true; fi;
if not IsBound(PART) then PART := 0; fi;
if not IsBound(NPARTS) then NPARTS := 1; fi;
if not IsBound(NEGCTL) then NEGCTL := ""; fi;
RG_Rt := function() local r; r := Runtimes(); return r.user_time + r.system_time; end;;
RG_GB := function(n, k)   # Gaussian binomial [n over k]_2
  local r, j;
  if k < 0 or k > n then return 0; fi;
  r := 1;
  for j in [0 .. k - 1] do r := r * (2 ^ (n - j) - 1) / (2 ^ (j + 1) - 1); od;
  return r;
end;;
RG_Log := function(what, t0, l) Print("# ", what, " ", RG_Rt() - t0, " ms ", l, "\n"); end;;
RG_J := l -> Concatenation("[", JoinStringsWithSeparator(List(l, String), ","), "]");;

# the points of span(rows) \ 0 among the sorted list pts of all nonzero vectors
RG_SpanPts := function(rows, pts)
  local res, v, c;
  res := [];
  for c in Tuples([0, 1], Length(rows)) do
    if ForAny(c, x -> x = 1) then
      v := c * rows;
      if not IsZero(v) then Add(res, PositionSorted(pts, v)); fi;
    fi;
  od;
  return Set(res);
end;;

RG_Run := function()
  local t0, E, R, pcs, n, m, vec, Wb, w, s, u, imin, gl, ilist, GLg, liftmat, MMs, GM, sizeG, gW, WsMats,
        ptsW, P, psi, ladder, j, cand, orbs, o, ZZ, inv, dist, rep, found, zl, A, Arows, ann, Cb, Kb,
        byi, i, c, Ys, t, Bsub, B, phi, U, Ured, sizeH, Uorbs, Asum, Usum, Aexact, Uexact, oki, allok,
        classes, built, kept, out, idf, k, V, gens, hom, keepV, stat, ms, Arep, dropA, dropU, nA, x, a, orbsP, Hg, Hp, h, pl;
  t0 := RG_Rt(); ms := rec();
  s := LOGV - D;
  E := ElementaryAbelianGroup(2 ^ D);
  R := PqPCover(E);
  pcs := Pcgs(R);
  n := D; m := Length(pcs) - n;
  if m <> D * (D + 1) / 2 then Error("rootgen: multiplicator rank ", m); fi;
  vec := y -> ExponentsOfPcElement(pcs, y){[n + 1 .. n + m]} * Z(2);
  Wb := MC_Vecs(pcs, n, m, DerivedSubgroup(R));
  w := Length(Wb);
  u := m - s;
  imin := w + u - m;
  gl := Product([0 .. D - 1], k -> 2 ^ D - 2 ^ k);
  # GL(D,2) on M: a generator g (rows: x_j -> sum_k g[j][k] x_k) lifted to R by the images of pcs[1..n]
  liftmat := function(g)
    local imgs, f;
    imgs := List([1 .. n], j -> Product([1 .. n], k -> pcs[k] ^ IntFFE(g[j][k])));
    f := GroupHomomorphismByImages(R, R, pcs{[1 .. n]}, imgs);
    if f = fail then Error("rootgen: no lift"); fi;
    return List([1 .. m], j -> vec(Image(f, pcs[n + j])));   # row j: the image of the j-th basis vector of M
  end;
  GLg := GeneratorsOfGroup(GL(D, 2));
  MMs := List(GLg, liftmat);
  GM := Group(MMs);
  # restriction to W (W is invariant: rows Wb * MM in span Wb) and the dual action on W* (row functionals phi, phi -> phi * gW^-T)
  gW := MM -> List(Wb, r -> SolutionMat(Wb, r * MM));
  WsMats := List(MMs, MM -> TransposedMat(Inverse(gW(MM))));
  ptsW := Set(Filtered(AsList(GF(2) ^ w), x -> not IsZero(x)), x -> Immutable(x));
  P := Group(List(WsMats, X -> Permutation(X, ptsW, OnRight)));
  # GM is the image of GL(D,2) (lifts), P the image of GM: |P| = |GL| means GL ~ GM ~ P (faithful)
  sizeG := Size(P);
  if sizeG <> gl then Error("rootgen: GL(D,2) acts on W* with order ", sizeG, " <> ", gl); fi;
  psi := GroupHomomorphismByImagesNC(GM, P, MMs, GeneratorsOfGroup(P));
  # psi is a homomorphism (MM -> its restriction to W -> inverse transpose -> permutation): checked on random words
  for k in [1 .. 20] do
    x := Product(List([1 .. 6], j -> Random([1 .. Length(MMs)])), j -> MMs[j]);
    if Permutation(TransposedMat(Inverse(gW(x))), ptsW, OnRight) <> ImagesRepresentative(psi, x) then Error("rootgen: psi"); fi;
  od;
  ms.setup := RG_Rt() - t0;
  RG_Log("setup", t0, ["|P|", Size(P), "m", m, "w", w, "u", u, "imin", imin]);
  # stage 1: the ladder of orbit reps of c-dimensional Z <= W*, c = 0 .. w - (imin or 0)
  ilist := [Maximum(0, imin) .. Minimum(w, u)];
  if KEEP = "tahv" then ilist := Filtered(ilist, i -> i >= imin + 2); fi;
  if ilist = [] then Error("rootgen.g: no i to keep (D, LOGV)"); fi;
  ladder := [[rec(Z := [], S := P)]];   # ladder[j+1]: the reps of dimension j with their stabilisers
  orbsP := List(Orbits(P, [1 .. Length(ptsW)]), Set);
  for j in [1 .. w - Minimum(ilist)] do
    cand := [];
    for zl in ladder[j] do
      orbs := Orbits(zl.S, Difference([1 .. Length(ptsW)], zl.Z));
      for o in orbs do
        ZZ := RG_SpanPts(Concatenation(ptsW{zl.Z}, [ptsW[o[1]]]), ptsW);
        Add(cand, ZZ);
      od;
    od;
    # duplicates: an invariant (how many points of each P-orbit Z holds), then RepresentativeAction
    inv := zs -> List(orbsP, o -> Number(zs, x -> x in o));
    dist := [];
    for ZZ in cand do
      found := false;
      for rep in dist do
        if rep.inv = inv(ZZ) and RepresentativeAction(P, ZZ, rep.Z, OnSets) <> fail then found := true; break; fi;
      od;
      if not found then Add(dist, rec(Z := ZZ, inv := inv(ZZ))); fi;
    od;
    Add(ladder, List(dist, d -> rec(Z := d.Z, S := Stabilizer(P, d.Z, OnSets))));
    RG_Log("ladder", t0, ["dim", j, "candidates", Length(cand), "reps", Length(dist)]);
  od;
  ms.stage1 := RG_Rt() - t0 - ms.setup;
  # a complement Cb of W in M (D rows) and, per A, a complement Kb of A in W
  Cb := [];
  for x in IdentityMat(m, GF(2)) do
    if RankMat(Concatenation(Wb, Cb, [x])) > w + Length(Cb) then Add(Cb, x); fi;
  od;
  byi := []; allok := true; classes := 0; built := 0; kept := 0;
  out := fail; if IsBound(OUTFILE) then out := OutputTextFile(OUTFILE, false); SetPrintFormattingStatus(out, false); fi;
  idf := fail; if IsBound(IDFILE) then idf := OutputTextFile(IDFILE, false); SetPrintFormattingStatus(idf, false); fi;
  dropA := false; dropU := false;
  for i in ilist do
    c := w - i; t := u - i;   # codim of A in W; dim of B in M/W
    Aexact := RG_GB(w, i);
    Uexact := 2 ^ ((w - i) * (u - i)) * RG_GB(w, i) * RG_GB(m - w, u - i);
    Arep := ladder[c + 1];
    if NEGCTL = "A" and not dropA and Length(Arep) > 1 then Arep := Arep{[2 .. Length(Arep)]}; dropA := true; fi;
    Asum := Sum(Arep, a -> sizeG / Size(a.S));
    Usum := 0; nA := 0;
    for a in Arep do
      # A = the annihilator in W of Z (coordinates w.r.t. Wb)
      if a.Z = [] then Arows := ShallowCopy(Wb);
      else
        ann := NullspaceMat(TransposedMat(ptsW{a.Z}));   # coefficient rows x with x * phi^T = 0 for all phi in Z
        Arows := List(ann, x -> x * Wb);
      fi;
      if Length(Arows) <> i then Error("rootgen: dim A ", Length(Arows), " <> ", i); fi;
      Kb := [];
      for x in Wb do
        if RankMat(Concatenation(Arows, Kb, [x])) > i + Length(Kb) then Add(Kb, x); fi;
      od;
      # H_A as matrices on M.  For A = W (c = 0, a.Z = []) H_A is all of GL(D,2): its generators MMs directly, without
      # SmallGeneratingSet and the preimages under psi of P (degree 2^w - 1), which at D = 7 (w = 21, i = 21) ran out of
      # 8 GB (MATH-834, job 20261214-224334-m834-r7-12)
      if a.Z = [] then Hg := MMs; sizeH := sizeG;
      else Hg := List(SmallGeneratingSet(a.S), g -> PreImagesRepresentative(psi, g)); sizeH := Size(a.S); fi;
      # Y_A: B over the t-dim subspaces of GF(2)^D (rows in Cb coordinates), phi over t x c matrices
      Ys := [];
      for Bsub in Subspaces(GF(2) ^ D, t) do
        B := List(BasisVectors(CanonicalBasis(Bsub)), b -> b * Cb);
        if t = 0 then B := []; fi;
        for phi in Tuples(AsList(GF(2) ^ c), t) do
          if c = 0 then U := Concatenation(Arows, B);
          else U := Concatenation(Arows, List([1 .. t], k -> B[k] + phi[k] * Kb)); fi;
          if U = [] then Ured := [];
          else Ured := OnSubspacesByCanonicalBasis(U, One(MMs[1])); fi;
          Add(Ys, Immutable(Ured));
        od;
      od;
      Ys := Set(Ys);
      RG_Log("Y_A", t0, ["i", i, "A", nA + 1, "|Y_A|", Length(Ys), "|H|", sizeH]);
      if Length(Ys) <> RG_GB(D, t) * 2 ^ (t * c) then Error("rootgen: |Y_A| ", Length(Ys)); fi;
      # H_A on Y_A as permutations of the positions in the sorted list Ys (OrbitsDomain on the matrices was ~100x slower)
      Hp := [];
      for h in Hg do
        x := List(Ys, y -> OnSubspacesByCanonicalBasis(y, h));
        pl := List(x, y -> PositionSorted(Ys, y));
        if ForAny([1 .. Length(Ys)], k -> pl[k] > Length(Ys) or Ys[pl[k]] <> x[k]) then
          Error("rootgen: Y_A is not closed under H_A");
        fi;
        Add(Hp, PermList(pl));
      od;
      if Hp = [] then Uorbs := List([1 .. Length(Ys)], k -> [k]);
      else Uorbs := Orbits(Group(Hp), [1 .. Length(Ys)]); fi;
      Uorbs := List(Uorbs, o -> List(o, k -> Ys[k]));
      if NEGCTL = "U" and not dropU and Length(Uorbs) > 1 then Uorbs := Uorbs{[2 .. Length(Uorbs)]}; dropU := true; fi;
      Usum := Usum + Sum(Uorbs, o -> sizeG / sizeH * Length(o));
      RG_Log("orbits", t0, ["i", i, "A", nA + 1, "U orbits", Length(Uorbs)]);
      for o in Uorbs do
        classes := classes + 1;
        if (out <> fail or idf <> fail) and classes mod NPARTS = PART mod NPARTS then
          U := o[1];
          gens := List(U, v -> PcElementByExponentsNC(pcs, Concatenation(ListWithIdenticalEntries(n, 0), IntVecFFE(v))));
          if gens = [] then hom := IdentityMapping(R);
          else hom := NaturalHomomorphismByNormalSubgroupNC(R, SubgroupNC(R, gens)); fi;
          V := Image(hom);
          V := PcGroupCode(CodePcGroup(V), Size(V));
          PrimePGroup(V);
          if Size(V) <> 2 ^ LOGV or RankPGroup(V) <> D or MS_PClass(V) <> 2
             or Number(AbelianInvariants(V), y -> y >= 4) <> i - imin then
            Error("rootgen: bad quotient");
          fi;
          built := built + 1;
          keepV := true;
          if KEEP = "tahv" and GAMMA then keepV := PR_Data(V, LOGQ).p5b; fi;
          if idf <> fail then
            WriteAll(idf, Concatenation("{\"i\":", String(i), ",\"id\":", RG_J(IdGroup(V)), ",\"kept\":", String(keepV), "}\n"));
          fi;
          if keepV then
            kept := kept + 1;
            if out <> fail then
              WriteAll(out, Concatenation("{\"order\":", String(Size(V)), ",\"code\":", String(CodePcGroup(V)), "}\n"));
            fi;
          fi;
        fi;
      od;
      nA := nA + 1;
    od;
    oki := Asum = Aexact and Usum = Uexact;
    allok := allok and oki;
    Add(byi, Concatenation("{\"i\":", String(i), ",\"A_orbits\":", String(Length(Arep)), ",\"A_sum\":\"", String(Asum),
      "\",\"A_exact\":\"", String(Aexact), "\",\"U_sum\":\"", String(Usum), "\",\"U_exact\":\"", String(Uexact),
      "\",\"ok\":", String(oki), "}"));
  od;
  if out <> fail then CloseStream(out); fi;
  if idf <> fail then CloseStream(idf); fi;
  ms.total := RG_Rt() - t0;
  stat := Concatenation("{\"D\":", String(D), ",\"logq\":", String(LOGQ), ",\"logv\":", String(LOGV), ",\"s\":", String(s), ",\"m\":", String(m),
    ",\"w\":", String(w), ",\"u\":", String(u), ",\"imin\":", String(imin), ",\"gl\":\"", String(gl), "\",\"keep\":\"", KEEP,
    "\",\"gamma\":", String(GAMMA), ",\"negctl\":\"", NEGCTL, "\",\"part\":", String(PART), ",\"nparts\":", String(NPARTS),
    ",\"by_i\":[", JoinStringsWithSeparator(byi, ","), "],\"classes\":", String(classes), ",\"built\":", String(built),
    ",\"kept\":", String(kept), ",\"ms\":{\"setup\":", String(ms.setup), ",\"stage1\":", String(ms.stage1),
    ",\"total\":", String(ms.total), "},\"ok\":", String(allok), "}\n");
  FileString(STATFILE, stat);
  Print(stat);
end;;
RG_Run();
QUIT;
