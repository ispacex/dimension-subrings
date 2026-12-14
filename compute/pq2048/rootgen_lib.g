# rootgen_lib.g — the reference for rootgen.g from SmallGroups (MATH-40): the groups of order N = 2^LOGV <= 512 of
# 2-class 2, by rank; per group its id, rank d, the number a of invariants >= 4 of G_ab, and (for a >= 2, if GAMMA)
# (Г_LOGQ) = PR_Data(G, LOGQ).p5b.  Input: LOGV, LOGQ, DS (the ranks wanted), OUTF, [IDS (a range of ids, default all),
# GAMMA := true].  One line per group of a wanted rank: {"id","d","a","p5b"}.
Read("../pq1024/lib.g"); Read("prune.g");
if not IsBound(GAMMA) then GAMMA := true; fi;
RL_Run := function()
  local N, out, k, G, d, a, p5, ids;
  N := 2 ^ LOGV;
  out := OutputTextFile(OUTF, false); SetPrintFormattingStatus(out, false);
  if IsBound(IDS) then ids := IDS; else ids := [1 .. NrSmallGroups(N)]; fi;
  for k in ids do
    G := SmallGroup(N, k);
    d := RankPGroup(G);
    if d in DS and MS_PClass(G) = 2 then
      a := Number(AbelianInvariants(G), x -> x >= 4);
      p5 := "null";
      if a >= 2 and GAMMA then p5 := String(PR_Data(G, LOGQ).p5b); fi;
      WriteAll(out, Concatenation("{\"id\":", String(k), ",\"d\":", String(d), ",\"a\":", String(a), ",\"p5b\":", p5, "}\n"));
    fi;
  od;
  CloseStream(out);
end;;
RL_Run();
QUIT;
