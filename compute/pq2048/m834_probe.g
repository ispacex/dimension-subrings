# m834_probe.g — MATH-834: why the LIBROOT piece of rank 7 at 2^12 stops in pq ("compute_degree may cause integer
# overflow"), and what the root step costs.  The only id of CH_RANGE512.7 kept by TAHV is the abelian
# A = (Z/4)^2 x (Z/2)^5 (README "Tahara's rule on subtrees"); this prints for A: its p-cover (multiplicator rank m,
# nuclear rank), TS_Steps(A, NMAX, LOGQ), (Г_LOGQ) (PR_Data.p5b) and, when STEP is bound, times PqDescendants(A, STEP)
# with the counts of the descendants (pq stops the process if the degree overflows).
# Input: LOGQ, NMAX, [STEP].  Run under pqrun.sh from compute/pq2048.
Read("../pq1024/lib.g");
Read("../pq1024/cover.g");
Read("prune.g");
Read("steps.g");
Rt := function() local r; r := Runtimes(); return r.user_time + r.system_time; end;;
A := Image(IsomorphismPcGroup(AbelianGroup([4, 4, 2, 2, 2, 2, 2])));
A := PcGroupCode(CodePcGroup(A), Size(A));
SetIsPGroup(A, true); SetPrimePGroup(A, 2);
Print("# A: order ", Size(A), " rank ", RankPGroup(A), " invariants ", AbelianInvariants(A), " 2-class ", MS_PClass(A), "\n");
R := PqPCover(A);
Print("# p-cover: order 2^", Log(Size(R), 2), ", multiplicator rank ", Log(Size(R), 2) - Log(Size(A), 2), "\n");
st := TS_Steps(A, NMAX, LOGQ);
Print("# TS_Steps(A, ", NMAX, ", ", LOGQ, "): ", st, "\n");
Print("# (G_", LOGQ, ") p5b: ", PR_Data(A, LOGQ).p5b, "\n");
if IsBound(STEP) then
  t := Rt();
  D := MS_Desc(A, STEP);
  Print("# step ", STEP, ": ", Length(D), " descendants, ", Number(D, IsCapable), " capable, ", Rt() - t, " ms\n");
  Print("# ranks ", Collected(List(D, RankPGroup)), " classes ", Collected(List(D, MS_PClass)), "\n");
fi;
QUIT;
