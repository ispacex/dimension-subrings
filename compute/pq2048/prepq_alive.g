# MATH-40 (pre-pq cut), probe: for a vertex V, which step-1 children V*/ker f (f a functional on the
# multiplicator M vanishing on G4 = gamma_4(V*), f|N <> 0) are alive (class <= 3, gamma_3 cyclic,
# PR_Data(., LOGQ).p5b), by Aut(V)-orbits as in children.g CH_StepC; the span of the alive f; and how many
# 2-dimensional spaces of functionals are "allowable for step 2" (injective on N) with all 3 non-zero
# vectors alive (an upper bound for the step-2 children that can be alive, Q1 of the step-1 sieve).
# Input: PROBEIN (lines "NAME {"order":..,"code":..}"), LOGQ, KMAX (default 20).  Output: one line per vertex.
Read("../pq1024/lib.g");
Read("../pq1024/cover.g");
Read("prune.g");
Read("steps.g");
if not IsBound(KMAX) then KMAX := 20; fi;
PA_Vec := function(x, k) local a;
  a := CoefficientsQadic(x, 2);
  a := Reversed(Concatenation(a, ListWithIdenticalEntries(k - Length(a), 0))) * Z(2);
  ConvertToVectorRep(a, 2); return a; end;;
PA_One := function(nm, V)
  local t, Rs, pcs, n, m, M, c, N, G4, Y, k, P, r, mats, gens, A, tot, seen, alive, orb, b, a, x, H,
        cls, ok, norb, nall, nal, span, AL, i, j, w, n2, n2a, Pn, rk;
  t := Runtime();
  Rs := PC_Cover(V); pcs := Pcgs(Rs); n := Length(Pcgs(V)); m := Length(pcs) - n;
  M := SubgroupNC(Rs, pcs{[n + 1 .. n + m]});
  c := MS_PClass(V);
  N := MC_Vecs(pcs, n, m, PCentralSeries(Rs, 2)[c + 1]);
  G4 := MC_Vecs(pcs, n, m, MC_Gamma(Rs, 4));
  if G4 = [] then Y := IdentityMat(m, GF(2)); else Y := NullspaceMat(TransposedMat(G4)); fi;
  k := Length(Y);
  Print(nm, " m ", m, " nuc ", Length(N), " g4 ", Length(G4), " k ", k);
  if k > KMAX then Print(" k>KMAX\n"); return; fi;
  P := Y * TransposedMat(N);
  r := rec(Rs := Rs, pcs := pcs, n := n, m := m, M := M);
  mats := MC_AutMats(r);
  gens := List(mats, T -> List(Y * T, row -> SolutionMat(Y, row)));
  gens := Filtered(gens, g -> g <> IdentityMat(k, GF(2)));
  for b in gens do ConvertToMatrixRep(b, 2); od;
  if gens <> [] then A := Group(gens); fi;
  tot := 2 ^ k;
  seen := BlistList([1 .. tot], []); alive := BlistList([1 .. tot], []);
  norb := 0; nall := 0; nal := 0;
  for x in [1 .. tot - 1] do
    if seen[x + 1] then continue; fi;
    a := PA_Vec(x, k);
    if IsZero(a * P) then seen[x + 1] := true; continue; fi;
    if gens = [] then orb := [a]; else orb := Orbit(A, a, OnRight); fi;
    norb := norb + 1; nall := nall + Length(orb);
    H := MC_Quotient(r, a * Y).Q;
    cls := NilpotencyClassOfGroup(H);
    ok := cls <= 3 and (cls < 3 or IsCyclic(LowerCentralSeriesOfGroup(H)[3])) and PR_Data(H, LOGQ).p5b;
    for b in orb do seen[NumberFFVector(b, 2) + 1] := true; if ok then alive[NumberFFVector(b, 2) + 1] := true; fi; od;
    if ok then nal := nal + Length(orb); fi;
  od;
  AL := List(ListBlist([0 .. tot - 1], alive), y -> PA_Vec(y, k));
  if AL = [] then rk := 0; else rk := RankMat(AL); fi;
  Print(" orbits ", norb, " allowable ", nall, " alive ", nal, " span ", rk);
  # 2-spaces {0, u, w, u + w} with u, w, u + w all alive and injective on N (rank of [u; w] P is 2)
  n2 := 0; n2a := 0;
  if nal <= 20000 then
    for i in [1 .. Length(AL)] do
      for j in [i + 1 .. Length(AL)] do
        w := AL[i] + AL[j];
        if not alive[NumberFFVector(w, 2) + 1] then continue; fi;
        n2 := n2 + 1;
        if RankMat([AL[i] * P, AL[j] * P]) = 2 then n2a := n2a + 1; fi;
      od;
    od;
    Print(" alive2spaces ", n2 / 3, " allowable2 ", n2a / 3);
  fi;
  Print(" sec ", Int((Runtime() - t) / 1000), "\n");
end;;
PA_Run := function()
  local f, line, sp, js, V;
  f := InputTextFile(PROBEIN);
  while true do
    line := ReadLine(f);
    if line = fail then break; fi;
    line := Chomp(line);
    if Length(line) < 3 then continue; fi;
    sp := Position(line, ' ');
    js := EvalString(ReplacedString(ReplacedString(ReplacedString(line{[sp + 1 .. Length(line)]},
      "{\"order\":", "["), ",\"code\":", ","), "}", "]"));
    V := PcGroupCode(js[2], js[1]); PrimePGroup(V);
    PA_One(line{[1 .. sp - 1]}, V);
  od;
end;;
PA_Run();
QUIT;
