
import json, sys, os, time, hashlib, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from savant import complete, parse_json, judge
import prompts_v4 as P
import tiktoken
enc = tiktoken.get_encoding("o200k_base"); ntok = lambda s: len(enc.encode(s, disallowed_special=()))
W = os.environ.get("OPTB_WORK", "."); SPLIT = sys.argv[1]; assert SPLIT == "locked_test_40"
PROMPT_SHA = hashlib.sha256(open(f"{W}/scripts/prompts_v4.py", "rb").read()).hexdigest()
lock = json.load(open(f"{W}/r4v4/lock.json")); assert lock["prompt_sha256"] == PROMPT_SHA, "prompt changed after lock"
OUTD = f"{W}/r5/raw"; os.makedirs(OUTD, exist_ok=True); os.makedirs(OUTD + "_failed", exist_ok=True)
STOP_AT = float(os.environ["STOP_AT"])
cases = json.load(open(f"{W}/datasets/{SPLIT}.json"))["cases"]
def log(m): print(time.strftime("%H:%M:%S"), m, flush=True)
def cap(s, n):
    t = enc.encode(s, disallowed_special=()); return s if len(t) <= n else enc.decode(t[:n]) + "\n[... diff truncated ...]\n"
def job(c):
    key = f'{c["repo"].replace("/","__")}__{c["pr_number"]}'; out = f"{OUTD}/{key}.json"
    if os.path.exists(out): return
    if time.time() > STOP_AT: log(f"skip {key} (past 02:30 stop)"); return "skipped"
    code = open(f"{W}/packs_sc_{SPLIT}/{key}.txt").read()
    header = "\n".join([f'Repository: {c["repo"]}', f'Pull request: {c["html_url"]}', f'Title: {c["title"]}', f'Base commit: {c["base_sha"]}', f'Merged at: {c["merged_at"]} (nothing after this instant is in the context)'])
    body = c["body"] or ""
    m1 = P.p1_messages(header, body, cap(c["diff"], 60000), code); est = ntok(m1[1]["content"]) + 500
    rec = {"repo": c["repo"], "pr": c["pr_number"], "split": SPLIT, "prompt": "v4", "prompt_sha256": PROMPT_SHA, "pack": "source_commits", "is_reverted": c["is_reverted"], "est_tokens": est}
    log(f"start {key} p1 est={est}")
    r1 = complete(m1, est, max_tokens=64000, effort="high", log=lambda m: log(f"{key} p1 {m}"))
    rec.update(usage_p1=r1["usage"], latency_p1=r1["latency_s"], content_p1=r1["content"])
    try:
        hyp = parse_json(r1["content"]).get("hypotheses", [])
    except Exception:
        json.dump(rec, open(f"{OUTD}_failed/{key}_{int(time.time())}.json", "w"), indent=1); raise
    rec["hypotheses"] = hyp
    if hyp:
        m2 = P.p2_messages(header, body, cap(c["diff"], 20000), json.dumps(hyp, indent=1))
        r2 = complete(m2, ntok(m2[1]["content"]) + 500, max_tokens=24000, effort="high", log=lambda m: log(f"{key} p2 {m}"))
        rec.update(usage_p2=r2["usage"], latency_p2=r2["latency_s"], content_p2=r2["content"])
        audit = {a.get("rank"): a for a in parse_json(r2["content"]).get("audit", [])}
    else:
        audit = {}; rec["latency_p2"] = 0
    scored = [(P.p_from_items(audit.get(h.get("rank"), {})), -int(h.get("rank") or 9), h) for h in hyp]
    rec["audit"] = audit; rec["hyp_p"] = [s[0] for s in scored]; rec["p_regress"] = max([s[0] for s in scored], default=0.02)
    prim = max(scored, key=lambda s: (s[0], s[1]))[2] if scored else {}
    rec["primary_text"] = json.dumps({k: prim.get(k) for k in ("hypothesis", "failing_input", "wrong_behavior")})
    rec["latency_s"] = round(rec["latency_p1"] + rec.get("latency_p2", 0), 2)
    if c["is_reverted"]:
        gt = c["ground_truth_reason"] + " (Revert: " + (c.get("revert_title") or "") + ")"
        if prim:
            rec["mechanism_match"], jr = judge(gt, rec["primary_text"]); rec["judge_raw"] = jr["content"]
            anyp = [judge(gt, json.dumps({k: h.get(k) for k in ("hypothesis", "failing_input", "wrong_behavior")}))[0] for h in hyp]
            rec["mechanism_match_any"] = max([x for x in anyp if x is not None], default=None)
        else: rec["mechanism_match"] = 0.0; rec["mechanism_match_any"] = 0.0
    rec["ok"] = True; json.dump(rec, open(out, "w"), indent=1)
    log(f"done {key} tok={(rec['usage_p1'] or {}).get('prompt_tokens')} lat={rec['latency_s']}")
def safe(c):
    key = f'{c["repo"]}#{c["pr_number"]}'
    for attempt in range(2):
        try: return job(c)
        except Exception as e: log(f"FAIL {key} attempt {attempt}: {type(e).__name__}:{str(e)[:80]}")
    log(f"GIVEUP {key}")
with cf.ThreadPoolExecutor(2) as ex: list(ex.map(safe, cases))
log("ALL DONE")
