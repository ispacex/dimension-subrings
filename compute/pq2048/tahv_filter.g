# tahv_filter.g — the candidate lines of INF (COMPACT, tree.g) as "order code n" without their "id" (which numbers the
# candidates of a run), to OUTF; with FILTER := true only those whose Q_ab has at least two invariants >= 4 (what
# Tahara's rule on subtrees, tree.g TAHV, must keep exactly).
F_Run := function()
  local i, o, l, r, Q;
  i := InputTextFile(INF); o := OutputTextFile(OUTF, false); SetPrintFormattingStatus(o, false);
  while true do
    l := ReadLine(i); if l = fail then break; fi;
    if Length(l) < 3 then continue; fi;
    r := EvalString(ReplacedString(ReplacedString(ReplacedString(ReplacedString(ReplacedString(ReplacedString(
      Chomp(l), "{\"order\":", "["), ",\"id\":", ","), ",\"rank\":", ","), ",\"code\":", ","), ",\"n\":", ","), "}", "]"));
    if FILTER then
      Q := PcGroupCode(r[4], r[1]);
      if Number(AbelianInvariants(Q), x -> x >= 4) < 2 then continue; fi;
    fi;
    WriteAll(o, Concatenation(String(r[1]), " ", String(r[4]), " ", ReplacedString(String(r[5]), " ", ""), "\n"));
  od;
  CloseStream(i); CloseStream(o);
end;;
F_Run();
QUIT;
