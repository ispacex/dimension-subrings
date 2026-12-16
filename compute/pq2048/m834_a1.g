# m834_a1.g — MATH-834: the step-1 descendants of A = (Z/4)^2 x (Z/2)^5 (the only rank-7 LIBROOT id kept by TAHV), as
# STARTFILE lines {"order":1024,"code":..} for tree.g (stage C); step 2 of A is not here (pq: compute_degree overflow).
# Input: OUTFILE.  Run under pqrun.sh from compute/pq2048 with the run's flags.
Read("../pq1024/lib.g");
A := Image(IsomorphismPcGroup(AbelianGroup([4, 4, 2, 2, 2, 2, 2])));
A := PcGroupCode(CodePcGroup(A), Size(A));
SetIsPGroup(A, true); SetPrimePGroup(A, 2);
D := MS_Desc(A, 1);
out := OutputTextFile(OUTFILE, false); SetPrintFormattingStatus(out, false);
for V in D do
  if Size(V) <> 1024 or RankPGroup(V) <> 7 then Error("m834_a1: bad descendant"); fi;
  WriteAll(out, Concatenation("{\"order\":1024,\"code\":", String(CodePcGroup(V)), "}\n"));
od;
CloseStream(out);
Print("# ", Length(D), " step-1 descendants of A\n");
QUIT;
