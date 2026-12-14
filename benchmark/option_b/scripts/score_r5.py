
"""Score the locked v4 run on locked_test_40. Threshold and prompt come from r4v4/lock.json; nothing here is tuned."""
import json, os, glob, statistics, sys
sys.path.insert(0, os.path.dirname(__file__))
from stats import clopper_pearson
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lock = json.load(open(f"{W}/lock.json")); T = float(lock["threshold"])
ds = json.load(open(f"{W}/datasets/locked_test_40.json")); cases = ds["cases"] if isinstance(ds, dict) else ds
rows = []
for c in cases:
    key = f'{c["repo"].replace("/","__")}__{c["pr_number"]}'
    f = f"{W}/r5/raw/{key}.json"
    if os.path.exists(f):
        r = json.load(open(f)); status = "ok"
    else:
        failed = glob.glob(f"{W}/r5/raw_failed/{key}_*.json")
        status = "no_answer" if len(failed) >= 2 and all(json.load(open(x)).get("content_p1") is not None for x in failed) else ("error" if failed else "not_run")
        r = {"p_regress": 0.02, "mechanism_match": 0.0 if c["is_reverted"] else None}
    rows.append({"case": key, "is_reverted": c["is_reverted"], "status": status, "p": float(r.get("p_regress", 0.02)),
                 "mm": r.get("mechanism_match"), "mm_any": r.get("mechanism_match_any"),
                 "tok_p1": (r.get("usage_p1") or {}).get("prompt_tokens"), "tok_p2": (r.get("usage_p2") or {}).get("prompt_tokens"),
                 "lat": r.get("latency_s")})
scored = [x for x in rows if x["status"] in ("ok", "no_answer")]
pos = [x for x in scored if x["is_reverted"]]; neg = [x for x in scored if not x["is_reverted"]]
def rate(xs, thr):
    k = sum(x["p"] >= thr for x in xs); lo, hi = clopper_pearson(k, len(xs)) if xs else (None, None)
    return {"k": k, "n": len(xs), "ci95": [lo and round(lo, 4), hi and round(hi, 4)]}
def auc(P, N):
    if not P or not N: return None
    s = sum((a["p"] > b["p"]) + 0.5 * (a["p"] == b["p"]) for a in P for b in N); return round(s / (len(P) * len(N)), 4)
mm_k = sum((x["mm"] or 0) >= 0.5 for x in pos); mma_k = sum((x["mm_any"] or 0) >= 0.5 for x in pos)
flag_mm = sum(x["p"] >= T and (x["mm"] or 0) >= 0.5 for x in pos)
t1 = [x["tok_p1"] for x in scored if x["tok_p1"]]; t2 = [x["tok_p2"] for x in scored if x["tok_p2"]]; lat = [x["lat"] for x in scored if x["lat"]]
out = {"split": "locked_test_40", "prompt": "v4", "prompt_sha256": lock["prompt_sha256"], "threshold": T, "n_runs": 1,
       "complete": len(scored) == len(rows), "statuses": {s: sum(x["status"] == s for x in rows) for s in ("ok", "no_answer", "error", "not_run")},
       "at_threshold": {"recall": rate(pos, T), "fpr": rate(neg, T)}, "at_p_0_5": {"recall": rate(pos, 0.5), "fpr": rate(neg, 0.5)},
       "mechanism_match_primary": dict(rate([{"p": (x["mm"] or 0)} for x in pos], 0.5)),
       "mechanism_match_any_of_3": {"k": mma_k, "n": len(pos)}, "flagged_and_matched": flag_mm, "auc": auc(pos, neg),
       "tokens": {"p1_mean": round(statistics.mean(t1)) if t1 else None, "p2_mean": round(statistics.mean(t2)) if t2 else None, "total_prompt": sum(t1) + sum(t2)},
       "latency_s": {"mean": round(statistics.mean(lat), 1) if lat else None, "median": round(statistics.median(lat), 1) if lat else None, "max": max(lat) if lat else None},
       "mcnemar_vs_published_full": "not comparable: locked_test_40 shares no cases with the published 12-case run",
       "cases": rows}
json.dump(out, open(f"{W}/results.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "cases"}))
