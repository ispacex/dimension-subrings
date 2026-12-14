"""MATH-40: summary of root12_lat.sh (kimmy/tm/20261214-221040-m40-root12-latsum-95953ec, taken out of the job's command).

    python root12_latsum.py R JOB_CACHE

For ranks 5 and 6: the lattice answers of R/b{r}.jsonl (D4 = 1, D5 = 1, every level equal), the comparison with the
root pilots (JOB_CACHE/m40-rootpilot-r{r}/L: c4096.jsonl, b4096.jsonl) by (code, n) on the lattice answer ("levels"; the
fields "id" and "stats" are the line number and the timings and differ), and negative controls: a pilot line with
D5 != 1 must lower the agreement by one, two broken lines must make the summary fail.
"""
import json, sys, os

def summ(lines):
    a = {"lines": 0, "D4_eq_1": 0, "D5_eq_1": 0, "all_equal": 0}; odd = []
    for line in lines:
        r = json.loads(line); a["lines"] += 1; lv = {x["n"]: x for x in r["levels"]}
        d4 = lv.get(4, {}).get("Dn_order") == 1; d5 = lv.get(5, {}).get("Dn_order") == 1
        e = all(x["equal"] for x in r["levels"])
        a["D4_eq_1"] += d4; a["D5_eq_1"] += d5; a["all_equal"] += e
        if not (d4 and d5 and e): odd.append(r.get("id"))
    a["ok"] = a["lines"] == a["D4_eq_1"] == a["D5_eq_1"] == a["all_equal"]; a["odd"] = odd[:20]; return a

def key(c): c = json.loads(c); return (str(c["code"]), tuple(c["n"]))
def short(v): s = json.dumps(v, sort_keys=True); return s if len(s) < 300 else s[:300] + "..."
def lv(b): return json.dumps(json.loads(b)["levels"], sort_keys=True)
def lv_core(b):
    return json.dumps([{k: x.get(k) for k in ("n", "Dn_order", "equal")} for x in json.loads(b)["levels"]], sort_keys=True)

def main(R, C):
    for r in (5, 6):
        cand = open(f"{R}/cand{r}.jsonl").read().splitlines(); b = open(f"{R}/b{r}.jsonl").read().splitlines()
        assert len(cand) == len(b), (r, len(cand), len(b))
        s = summ(b); s["rank"] = r
        idx = {}
        for i, c in enumerate(cand): idx.setdefault(key(c), i)
        s["distinct_code_n"] = len(idx); print("SUMMARY", json.dumps(s))
        pd = f"{C}/m40-rootpilot-r{r}/L"
        if not (os.path.exists(f"{pd}/c4096.jsonl") and os.path.exists(f"{pd}/b4096.jsonl")):
            print("PILOT", r, "no pilot lattice files in", pd); continue
        pc = open(f"{pd}/c4096.jsonl").read().splitlines(); pb = open(f"{pd}/b4096.jsonl").read().splitlines()
        diffkeys = {}
        for c, x in zip(pc, pb):
            i = idx.get(key(c))
            if i is None: continue
            A, B = json.loads(b[i]), json.loads(x)
            for k in set(A) | set(B):
                if A.get(k) != B.get(k): diffkeys[k] = diffkeys.get(k, 0) + 1
        print("DIFFKEYS", r, json.dumps(diffkeys))
        def cmp(pb):
            m = {"pilot": len(pc), "found": 0, "levels_equal": 0, "core_equal": 0}
            for c, x in zip(pc, pb):
                i = idx.get(key(c))
                if i is None: continue
                m["found"] += 1; m["levels_equal"] += lv(b[i]) == lv(x); m["core_equal"] += lv_core(b[i]) == lv_core(x)
            return m
        print("PILOT", r, json.dumps(cmp(pb)))
        print("PILOT-SUMMARY", r, json.dumps(summ(pb)))
        bad = list(pb); y = json.loads(bad[0]); [l.update(Dn_order=2) for l in y["levels"] if l["n"] == 5]; bad[0] = json.dumps(y)
        print("PILOT-NEG", r, json.dumps(cmp(bad)), "(must have core_equal = found - 1)")
    neg = open(f"{R}/b6.jsonl").read().splitlines()[:5]
    x = json.loads(neg[0]); [l.update(Dn_order=2) for l in x["levels"] if l["n"] == 5]; neg[0] = json.dumps(x)
    y = json.loads(neg[1]); y["levels"][0]["equal"] = False; neg[1] = json.dumps(y)
    print("SUMMARY-NEG", json.dumps(summ(neg)), "(must have ok false, D5_eq_1 = 4, all_equal = 4)")

if __name__ == "__main__":
    main(*sys.argv[1:3])
