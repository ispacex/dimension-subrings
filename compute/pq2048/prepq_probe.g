# MATH-40 (pre-pq cut): invariants of the heavy order-256 vertices of the 2^12 rank-4 walk.
# Input: PROBEIN, a file of lines "NAME {"order":..,"code":..}"; one line per vertex to stdout:
#   NAME cls pcls ab g2 e PR_Data(V, 12) (p5, bud, p5b) TS_Steps (nuc nu4 nu steps) mult (dim M) autsize
Read("../pq1024/lib.g");
Read("../pq1024/cover.g");
Read("prune.g");
Read("steps.g");
PP_Run := function()
  local f, line, sp, nm, js, V, pr, st, aut, m;
  f := InputTextFile(PROBEIN);
  while true do
    line := ReadLine(f);
    if line = fail then break; fi;
    line := Chomp(line);
    if Length(line) < 3 then continue; fi;
    sp := Position(line, ' ');
    nm := line{[1 .. sp - 1]};
    js := EvalString(ReplacedString(ReplacedString(ReplacedString(line{[sp + 1 .. Length(line)]},
      "{\"order\":", "["), ",\"code\":", ","), "}", "]"));
    V := PcGroupCode(js[2], js[1]);
    PrimePGroup(V);
    pr := PR_Data(V, 12);
    st := TS_Steps(V, 11, 12);
    m := Log(Size(PqPCover(V)) / Size(V), 2);
    aut := AutomorphismGroupPGroup(V).size;
    Print(nm, " cls ", NilpotencyClassOfGroup(V), " pcls ", MS_PClass(V), " ab ", AbelianInvariants(V),
      " g2 ", AbelianInvariants(DerivedSubgroup(V)), " e ", Log(Size(MC_Gamma(V, 3)), 2),
      " p5 ", pr.p5, " bud ", pr.bud, " p5b ", pr.p5b, " mult ", m, " nuc ", st.nuc, " nu4 ", st.nu4,
      " nu ", st.nu, " steps ", st.steps, " aut ", aut, "\n");
  od;
end;;
PP_Run();
QUIT;
