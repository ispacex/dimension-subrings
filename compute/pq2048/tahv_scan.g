# tahv_scan.g — MATH-40 LIBROOT research: the groups of order 512, rank D, 2-class 2 (the LIBROOT step 2^D -> 512,
# children.g CH_RANGE512) that Tahara's rule on subtrees (tree.g TAHV) keeps: at least two invariants >= 4 in
# G_ab.  Input: D, IDFROM, IDTO, STRIDE, OUTF (one line per kept id), STATF.  Per kept id: class, gamma_3 cyclic,
# (G_N) for LOGQ (PR_Data(G, LOGQ).p5b) and its time.  STATF: n, counts by the number a of invariants >= 4, kept, ms.
Read("../pq1024/lib.g"); Read("prune.g");
if not IsBound(LOGQ) then LOGQ := 12; fi;
TS := function() local r; r := Runtimes(); return r.user_time + r.system_time; end;;
SC_Run := function()
  local out, i, G, inv, a, cnt, n, kept, t0, msg, msp, t, pd, p5;
  out := OutputTextFile(OUTF, false); SetPrintFormattingStatus(out, false);
  cnt := [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]; n := 0; kept := 0; msg := 0; msp := 0; p5 := 0;
  for i in [IDFROM, IDFROM + STRIDE .. IDFROM + STRIDE * QuoInt(IDTO - IDFROM, STRIDE)] do
    t0 := TS();
    G := SmallGroup(512, i);
    inv := AbelianInvariants(G);
    a := Number(inv, x -> x >= 4);
    msg := msg + TS() - t0;
    n := n + 1; cnt[a + 1] := cnt[a + 1] + 1;
    if Length(inv) <> D then Error("rank ", i); fi;
    if a >= 2 then
      kept := kept + 1;
      t := TS(); pd := PR_Data(G, LOGQ); t := TS() - t; msp := msp + t;
      if pd.p5b then p5 := p5 + 1; fi;
      WriteAll(out, Concatenation("{\"id\":", String(i), ",\"a\":", String(a), ",\"inv\":", ReplacedString(String(inv), " ", ""),
        ",\"cls\":", String(pd.cls), ",\"p5b\":", String(pd.p5b), ",\"ms\":", String(t), "}\n"));
    fi;
  od;
  CloseStream(out);
  FileString(STATF, Concatenation("{\"D\":", String(D), ",\"from\":", String(IDFROM), ",\"to\":", String(IDTO), ",\"stride\":", String(STRIDE),
    ",\"n\":", String(n), ",\"by_a\":", ReplacedString(String(cnt), " ", ""), ",\"kept\":", String(kept), ",\"p5b\":", String(p5),
    ",\"ms_lib_inv\":", String(msg), ",\"ms_prdata_kept\":", String(msp), "}\n"));
end;;
SC_Run();
QUIT;
