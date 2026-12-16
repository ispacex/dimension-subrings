# stepnuc.g — MATH-834: the immediate descendants of step s = (nuclear rank) of a finite abelian 2-group A, one per
# isomorphism class, as orbits of Aut(A) instead of PqDescendants (whose permutation degree overflows: for
# A = (Z/4)^2 x (Z/2)^5, the rank-7 LIBROOT vertex, there are ~2^52 allowable subgroups, pq stops in compute_degree).
#
# R = PqPCover(A), M = its multiplicator (the last m pcgs elements), N = P_{c+1}(R) the nucleus (c = 2-class of A),
# s = dim N.  The step-s descendants are R/U with U <= M, U + N = M, i.e. U a complement of N (dim U = m - s); two are
# isomorphic iff the U lie in one orbit of Aut(A) acting on M through lifts to R (p-group generation, as rootgen.g).
# In a basis (C; Nb) of M with C a complement of N, U = graph of f in Hom(C, N) (an (m-s) x s matrix), and an
# automorphism with M-matrix [[a, b], [0, d]] maps f to a^-1 (b + f d): an affine action on V = GF(2)^((m-s)s).
#
# Orbits by layers: V_0 = V > V_1 > ... > 0, the composition series of the linear part (MeatAxe); for each layer, every
# representative r (a coset r + V_j) with its stabiliser S acts on the fibre (r + V_j)/V_{j+1} (2^k points), whose
# S-orbits give the next representatives and stabilisers.  Checks: per representative the orbit lengths in its fibre
# add up to 2^k (each stabiliser has the right index); the final sum |G| / |Stab| = 2^dim V follows from these by
# telescoping, so it is a consistency check, not an independent one.  Neither can catch a wrong model of the action:
# the evidence for that is the comparison with PqDescendants (PQCHECK) on small A.
# Each class V = R/U is built, checked (order |A| 2^s, rank, 2-class c+1, |P_{c+1}| = 2^s) and written.
#
# Input: INVS (the abelian invariants of A, powers of 2), [OUTFILE (dump lines {"order":..,"code":..}), IDFILE (one
#   line per class with its IdGroup; small orders only), STATFILE, PQCHECK := true (also PqDescendants(A, s) and
#   compare: the number of classes, and the IdGroups when IDFILE is wanted), NEGCTL := true (drop one orbit of the
#   last layer before the sum: the sum must then fail), LAYERSONLY := true (print the layers and stop)].
# Run under pqrun.sh from compute/pq2048.
Read("../pq1024/lib.g");
Read("../pq1024/cover.g");
if not IsBound(PQCHECK) then PQCHECK := false; fi;
if not IsBound(NEGCTL) then NEGCTL := false; fi;
if not IsBound(LAYERSONLY) then LAYERSONLY := false; fi;
SN_Rt := function() local r; r := Runtimes(); return r.user_time + r.system_time; end;;
SN_Log := function(what, t0, l) Print("# ", what, " ", SN_Rt() - t0, " ms ", l, "\n"); end;;
SN_J := l -> Concatenation("[", JoinStringsWithSeparator(List(l, String), ","), "]");;

SN_Run := function()
  local t0, A0, R, pcs, d, n, m, c, vec, Mg, hom, Abar, AutA, iso, Gp, gensGp, auts, liftmat, Ms, Nb, s, C, B, Binv,
        aff, affs, rho, k, x, y, g, h, dimV, lin, gmod, ser, Bv, Bvinv, affB, cuts, reps, j, lo, hi, kk, pts, nr,
        rep, S, sg, perms, Am, img, orbs, o, st, newreps, act, sum, total, sizeG, out, idf, classes, U, f, gens, Vq,
        ids, pqids, pqn, stat, i, nm, fib, lay;
  t0 := SN_Rt();
  A0 := Image(IsomorphismPcGroup(AbelianGroup(INVS)));
  R := PqPCover(A0);
  pcs := Pcgs(R);
  d := RankPGroup(R);
  n := Log(Size(A0), 2);
  m := Length(pcs) - n;
  c := MS_PClass(A0);
  if Size(Group(pcs{[1 .. d]})) <> Size(R) then
    Error("stepnuc: pcs[1..d] do not generate R");
  fi;
  vec := y -> ExponentsOfPcElement(pcs, y){[n + 1 .. n + m]} * Z(2);
  Mg := SubgroupNC(R, pcs{[n + 1 .. n + m]});
  if not IsElementaryAbelian(Mg) or not IsSubset(Centre(R), Mg) then Error("stepnuc: M"); fi;
  hom := NaturalHomomorphismByNormalSubgroupNC(R, Mg);
  Abar := Image(hom);
  if AbelianInvariants(Abar) <> SortedList(INVS) then Error("stepnuc: R/M is not A"); fi;
  Nb := MC_Vecs(pcs, n, m, PCentralSeries(R, 2)[c + 1]);
  s := Length(Nb);
  # the automorphism group of A, faithful on the 2^n points of A
  AutA := AutomorphismGroup(Abar);
  iso := IsomorphismPermGroup(AutA);
  Gp := Image(iso);
  sizeG := Size(Gp);
  gensGp := SmallGeneratingSet(Gp);
  auts := List(gensGp, g -> PreImagesRepresentative(iso, g));
  liftmat := function(alpha)
    local imgs, fh;
    imgs := List([1 .. d], j -> PreImagesRepresentative(hom, Image(alpha, Image(hom, pcs[j]))));
    fh := GroupHomomorphismByImages(R, R, pcs{[1 .. d]}, imgs);
    if fh = fail then Error("stepnuc: no lift"); fi;
    return List([1 .. m], j -> vec(Image(fh, pcs[n + j])));
  end;
  Ms := List(auts, liftmat);
  # a complement C of N in M and the basis B = (C; Nb)
  C := [];
  for x in IdentityMat(m, GF(2)) do
    if RankMat(Concatenation(Nb, C, [x])) > s + Length(C) then Add(C, x); fi;
  od;
  B := Concatenation(C, Nb); Binv := B ^ -1;
  dimV := (m - s) * s;
  if dimV = 0 then Error("stepnuc: N = M (cyclic or elementary A): the only step-s descendant is R itself"); fi;
  if NEGCTL and IsBound(OUTFILE) then Error("stepnuc: NEGCTL with OUTFILE would write a truncated dump"); fi;
  # the affine matrix ((dimV+1) x (dimV+1), row vectors [f, 1]) of an M-matrix X: f -> a^-1 (b + f d)
  aff := function(X)
    local Xb, a, b, dd, ai, L, t, e, F, row;
    Xb := B * X * Binv;
    if not IsZero(Xb{[m - s + 1 .. m]}{[1 .. m - s]}) then Error("stepnuc: N is not invariant"); fi;
    a := Xb{[1 .. m - s]}{[1 .. m - s]}; b := Xb{[1 .. m - s]}{[m - s + 1 .. m]}; dd := Xb{[m - s + 1 .. m]}{[m - s + 1 .. m]};
    ai := a ^ -1;
    L := [];
    for e in [1 .. dimV] do
      F := NullMat(m - s, s, GF(2)); F[QuoInt(e - 1, s) + 1][RemInt(e - 1, s) + 1] := One(GF(2));
      Add(L, Concatenation(ai * F * dd));
    od;
    t := Concatenation(ai * b);
    row := List(L, r -> Concatenation(r, [Zero(GF(2))]));
    Add(row, Concatenation(t, [One(GF(2))]));
    return ImmutableMatrix(GF(2), row);
  end;
  affs := List(Ms, aff);
  rho := GroupHomomorphismByImagesNC(Gp, Group(affs), gensGp, affs);
  # rho is a homomorphism: checked on random products (the lifts' action on M is well defined)
  for i in [1 .. 20] do
    x := Product(List([1 .. 5], j -> Random(gensGp)));
    y := Product(List([1 .. 5], j -> Random(gensGp)));
    if aff(liftmat(PreImagesRepresentative(iso, x * y))) <> ImagesRepresentative(rho, x) * ImagesRepresentative(rho, y) then
      Error("stepnuc: rho is not a homomorphism");
    fi;
  od;
  SN_Log("setup", t0, ["|A|", Size(Abar), "d", d, "m", m, "s", s, "dimV", dimV, "|Aut(A)|", sizeG]);
  # the composition series of the linear part, and a basis of V adapted to it (V_j = the span of the last rows)
  lin := List(affs, X -> X{[1 .. dimV]}{[1 .. dimV]});
  gmod := GModuleByMats(lin, GF(2));
  ser := MTX.BasesCompositionSeries(gmod);   # increasing: [] = 0 < ... < V
  ser := Reversed(ser);                     # V = V_0 > V_1 > ... > 0
  Bv := [];
  cuts := [0];
  for j in [2 .. Length(ser)] do
    for x in ser[j - 1] do
      if RankMat(Concatenation(ser[j], Bv, [x])) > Length(ser[j]) + Length(Bv) then Add(Bv, x); fi;
    od;
    Add(cuts, Length(Bv));
  od;
  if Length(Bv) <> dimV then Error("stepnuc: adapted basis"); fi;
  Bv := ImmutableMatrix(GF(2), Bv); Bvinv := Bv ^ -1;
  lay := List([1 .. Length(cuts) - 1], j -> cuts[j + 1] - cuts[j]);
  SN_Log("layers", t0, ["dims", lay]);
  if LAYERSONLY then return; fi;
  # affine matrices in the adapted coordinates: [w, 1] with w = v * Bv^-1
  affB := function(X)
    local L, t;
    L := Bv * X{[1 .. dimV]}{[1 .. dimV]} * Bvinv;
    t := X[dimV + 1]{[1 .. dimV]} * Bvinv;
    return rec(L := L, t := t);
  end;
  reps := [rec(r := ListWithIdenticalEntries(dimV, Zero(GF(2))), S := Gp)];
  for j in [1 .. Length(lay)] do
    lo := cuts[j]; hi := cuts[j + 1]; kk := hi - lo;
    # GF(2)^kk in lexicographic order, which is the order of NumberFFVector (checked)
    pts := List(Tuples([Zero(GF(2)), One(GF(2))], kk), v -> ImmutableVector(GF(2), v));
    if ForAny([1 .. Length(pts)], i -> NumberFFVector(pts[i], 2) <> i - 1) then Error("stepnuc: NumberFFVector order"); fi;
    newreps := [];
    for rep in reps do
      S := rep.S;
      sg := SmallGeneratingSet(S);
      if sg = [] then sg := [One(S)]; fi;
      perms := [];
      for g in sg do
        Am := affB(ImagesRepresentative(rho, g));
        # the fibre point r + (0..0, x, 0..0) mod V_{j+1} goes to (r + x)L + t truncated to [1..hi]
        img := [];
        for x in pts do
          y := ShallowCopy(rep.r); y{[lo + 1 .. hi]} := x;
          y := y * Am.L + Am.t;
          if y{[1 .. lo]} <> rep.r{[1 .. lo]} then Error("stepnuc: S does not stabilise the coset"); fi;
          Add(img, NumberFFVector(y{[lo + 1 .. hi]}, 2) + 1);
        od;
        Add(perms, PermList(img));
      od;
      if ForAny(perms, p -> p = fail) then Error("stepnuc: not a permutation"); fi;
      act := GroupHomomorphismByImagesNC(S, Group(perms), sg, perms);
      orbs := Orbits(Image(act), [1 .. Length(pts)]);
      sum := 0;
      for o in orbs do
        st := PreImage(act, Stabilizer(Image(act), o[1]));
        sum := sum + Size(S) / Size(st);
        y := ShallowCopy(rep.r); y{[lo + 1 .. hi]} := pts[o[1]];
        Add(newreps, rec(r := Immutable(y), S := st));
      od;
      if sum <> 2 ^ kk then Error("stepnuc: fibre sum ", sum, " <> 2^", kk); fi;
    od;
    reps := newreps;
    SN_Log("layer", t0, ["j", j, "dim", kk, "reps", Length(reps)]);
  od;
  if NEGCTL then
    if Length(reps) < 2 then Error("stepnuc: NEGCTL needs at least 2 classes"); fi;
    reps := reps{[2 .. Length(reps)]};
  fi;
  total := Sum(reps, rp -> sizeG / Size(rp.S));
  SN_Log("sum", t0, ["classes", Length(reps), "sum", total, "exact", 2 ^ dimV, "ok", total = 2 ^ dimV]);
  if not NEGCTL and total <> 2 ^ dimV then Error("stepnuc: orbit sum ", total, " <> 2^", dimV); fi;
  # build the classes
  out := fail; if IsBound(OUTFILE) then out := OutputTextFile(OUTFILE, false); SetPrintFormattingStatus(out, false); fi;
  idf := fail; if IsBound(IDFILE) then idf := OutputTextFile(IDFILE, false); SetPrintFormattingStatus(idf, false); fi;
  ids := [];
  for rep in reps do
    f := rep.r * Bv;   # back to the coordinates of Hom(C, N)
    U := List([1 .. m - s], i -> C[i] + f{[(i - 1) * s + 1 .. i * s]} * Nb);
    gens := List(U, v -> PcElementByExponentsNC(pcs, Concatenation(ListWithIdenticalEntries(n, 0), IntVecFFE(v))));
    Vq := Image(NaturalHomomorphismByNormalSubgroupNC(R, SubgroupNC(R, gens)));
    Vq := PcGroupCode(CodePcGroup(Vq), Size(Vq));
    if Size(Vq) <> Size(Abar) * 2 ^ s or RankPGroup(Vq) <> d or MS_PClass(Vq) <> c + 1
       or Size(PCentralSeries(Vq, 2)[c + 1]) <> 2 ^ s then
      Error("stepnuc: bad quotient");
    fi;
    if out <> fail then WriteAll(out, Concatenation("{\"order\":", String(Size(Vq)), ",\"code\":", String(CodePcGroup(Vq)), "}\n")); fi;
    if idf <> fail then Add(ids, IdGroup(Vq)); WriteAll(idf, Concatenation(SN_J(IdGroup(Vq)), "\n")); fi;
  od;
  if out <> fail then CloseStream(out); fi;
  if idf <> fail then CloseStream(idf); fi;
  pqn := -1;
  if PQCHECK then
    pqids := MS_Desc(A0, s);
    pqn := Length(pqids);
    SN_Log("pq", t0, ["PqDescendants step", s, "count", pqn, "ours", Length(reps)]);
    if pqn <> Length(reps) then Error("stepnuc: PqDescendants count ", pqn, " <> ", Length(reps)); fi;
    if idf <> fail then
      pqids := List(pqids, IdGroup);
      Print("# ids equal: ", SortedList(pqids) = SortedList(ids), ", ours distinct: ", Length(Set(ids)) = Length(ids), "\n");
      if SortedList(pqids) <> SortedList(ids) or Length(Set(ids)) <> Length(ids) then Error("stepnuc: IdGroups differ"); fi;
    fi;
  fi;
  stat := Concatenation("{\"invs\":", SN_J(INVS), ",\"m\":", String(m), ",\"s\":", String(s), ",\"dimV\":", String(dimV),
    ",\"aut\":\"", String(sizeG), "\",\"layers\":", SN_J(lay), ",\"classes\":", String(Length(reps)), ",\"sum\":\"", String(total),
    "\",\"exact\":\"", String(2 ^ dimV), "\",\"ok\":", String(total = 2 ^ dimV), ",\"negctl\":", String(NEGCTL),
    ",\"pq\":", String(pqn), ",\"ms\":", String(SN_Rt() - t0), "}\n");
  if IsBound(STATFILE) then FileString(STATFILE, stat); fi;
  Print(stat);
end;;
SN_Run();
QUIT;
