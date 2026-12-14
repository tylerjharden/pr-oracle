
"""Rebuild locked_test_40 after the box replacement wiped /var/tmp. Same 20 positives as the original split (curated list minus the 6 dev pairs),
same control procedure; controls known from the original run are pinned. Dev cases are excluded explicitly."""
import sys, json, re, time, hashlib, os
sys.path.insert(0, os.path.dirname(__file__))
from ghlib import *
W = os.environ.get("OPTB_WORK", ".")
POS = [  # (repo, pr, revert_pr, ground truth)
 ("pydantic/pydantic",13890,13951,"Revert fixes issue #13950 introduced by the change to TypeAdapter.json_schemas() config handling."),
 ("vuejs/core",15347,15362,"Maintainer reverted: the invalid-static-arg handling introduced a breaking change for an ecosystem library (ecosystem-ci)."),
 ("vuejs/core",14985,15094,"Pausing tracking in function refs broke dependency tracking inside function template refs (closes #15039, #15041)."),
 ("prettier/prettier",19273,19274,"Change caused a bug for prettier-ignore'd nodes."),
 ("vuejs/core",14548,14674,"SSR effect-scope cleanup caused a regression reported in #14669."),
 ("vuejs/core",14302,14331,"Kebab-case slot name resolution broke ecosystem-ci downstream suites."),
 ("Kludex/uvicorn",2742,2911,"Running each ASGI request in a fresh contextvars.Context broke valid use cases relying on shared context."),
 ("pytest-dev/pytest",13966,14597,"Cleanup removed code still needed for the indirect parametrization case; revert added a regression test."),
 ("vuejs/core",13397,14062,"Removing TS types from expressions in compiler-core caused regression #14060."),
 ("vitejs/vite",20837,20885,"Draining stdin when not interactive caused regressions #20880 and #20884."),
 ("sveltejs/svelte",12921,12931,"Avoiding extra work in mark_reactions broke reactivity behavior (breaks #12545)."),
 ("nodejs/undici",5811,5860,"Allowing HTTP/2 through Dispatcher1Wrapper passed object-form headers to legacy callbacks; Node fetch lost response headers and stopped following redirects."),
 ("typescript-eslint/typescript-eslint",11616,11663,"Exposing rule name via RuleModule interface caused typing breakage #11662."),
 ("vitest-dev/vitest",7071,7271,"Re-applying default conditions for vite>=6 caused unexpected issues (#7268 and others)."),
 ("pypa/pip",13725,13973,"Removing __pycache__ on uninstall broke downstream tooling (virtualenv); led to a pip patch release."),
 ("sveltejs/svelte",16624,16639,"Immediately unmounting components broke an existing playground example (behavioral regression)."),
 ("vuejs/core",13352,13390,"New compile error for defineModel() without assignment broke previously valid code in a patch release."),
 ("python/mypy",20696,20716,"Second part of ignored-diagnostics refactor caused new false-positive type errors (Home Assistant)."),
 ("sveltejs/svelte",18250,18294,"Replacing arrays with top-level new Set broke tree-shaking of svelte's utils."),
 ("axios/axios",7257,7298,"silentJSONParsing=false change threw JSON parse errors for responses not expected to be JSON."),
]
PINNED = {("pydantic/pydantic",13890):13997, ("vuejs/core",15347):15386, ("vuejs/core",14985):15089, ("prettier/prettier",19273):19083, ("Kludex/uvicorn",2742):2971, ("vuejs/core",13352):13691, ("axios/axios",7257):7520}
DEV = {("prettier/prettier",18081),("prettier/prettier",18186),("psf/black",4883),("psf/black",5021),("vitest-dev/vitest",7555),("vitest-dev/vitest",7499),("honojs/hono",3171),("honojs/hono",3177),("python/mypy",17678),("python/mypy",18523),("sveltejs/svelte",15972),("sveltejs/svelte",16149)}
KNOWN_REVERTS = {("vuejs/core",n) for n in (15362,15094,14674,14331,14062,13390,13406)} | {(r,rv) for r,_,rv,_ in POS}
REF = re.compile(r"(?<![\w/])#(\d+)")
def scrub_body(repo, body, merged_at, own):
    body = re.sub(r"<!--.*?-->", "", body or "", flags=re.S); dropped = []
    for n in sorted({int(x) for x in REF.findall(body)}):
        if n <= own: continue
        it = get(f"https://api.github.com/repos/{repo}/issues/{n}")
        if not it or it.json()["created_at"] >= merged_at:
            body = re.sub(rf"(?<![\w/])#{n}\b", "#[ref-after-cutoff]", body); dropped.append(n)
    body = re.sub(rf"https://github.com/{re.escape(repo)}/(?:pull|issues)/(\d+)", lambda m: m.group(0) if int(m.group(1)) <= own else "[link-scrubbed]", body)
    return body.strip(), dropped
def record(repo, n, label, gt=None, rv=None):
    p = pr(repo, n)
    mc = get(f"https://api.github.com/repos/{repo}/commits/{p['merge_commit_sha']}").json(); base = mc["parents"][0]["sha"]
    bc = get(f"https://api.github.com/repos/{repo}/commits/{base}").json()
    cmp = get(f"https://api.github.com/repos/{repo}/compare/{base}...{p['merge_commit_sha']}").json()
    diff = get(f"https://api.github.com/repos/{repo}/pulls/{n}", accept="application/vnd.github.diff").text
    body, dropped = scrub_body(repo, p.get("body"), p["merged_at"], n)
    checks = {"base_is_first_parent_of_merge_commit": True, "base_commit_date_before_merge": bc["commit"]["committer"]["date"] <= p["merged_at"],
              "merge_commit_directly_ahead_of_base": cmp["status"] == "ahead" and cmp["behind_by"] == 0, "diff_from_pr_only": True, "body_future_refs_scrubbed": True}
    return dict(repo=repo, pr_number=n, html_url=p["html_url"], title=p["title"], body=body, body_refs_scrubbed=dropped, merged_at=p["merged_at"], merge_commit_sha=p["merge_commit_sha"],
                base_sha=base, base_commit_date=bc["commit"]["committer"]["date"], diff=diff, diff_sha256=hashlib.sha256(diff.encode()).hexdigest(),
                changed_files=[f["filename"] for f in files(repo, n)], additions=p["additions"], deletions=p["deletions"], is_reverted=label, revert_pr_number=rv,
                ground_truth_reason=gt or "Not reverted; merged and stayed (control).", post_cutoff_2025plus=p["merged_at"] >= "2025-01-01", split="locked_test",
                leakage_checks=checks, leakage_check="PASS" if all(checks.values()) else "FAIL")
def control_for(repo, merged_at, exclude, win):
    t = time.strptime(merged_at[:10], "%Y-%m-%d")
    lo = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(t)-win*86400)); hi = time.strftime("%Y-%m-%d", time.gmtime(min(time.mktime(t)+win*86400, time.time()-60*86400)))
    js = search(f"repo:{repo} is:pr is:merged merged:{lo}..{hi} -author:app/dependabot -author:app/renovate")
    items = sorted(js.get("items", []), key=lambda i: abs(time.mktime(time.strptime(i["closed_at"][:10], "%Y-%m-%d")) - time.mktime(t)))
    for it in items:
        n = it["number"]
        if (repo, n) in exclude or (repo, n) in KNOWN_REVERTS or re.search(r"revert", it["title"], re.I) or BAD_TITLE.search(it["title"]) or it["user"]["type"] == "Bot": continue
        fs = files(repo, n); code = [f for f in fs if is_code(f["filename"])]; ch = sum(f["additions"]+f["deletions"] for f in code)
        if not code or ch < 3 or ch > 600: continue
        hits = search(f"repo:{repo} {n} revert").get("items", []) + search(f"repo:{repo} {n} regression").get("items", [])
        if any(h["number"] != n and re.search(rf"#{n}\b|/pull/{n}\b", (h.get("body") or "") + h["title"]) for h in hits): continue
        return n
    return None
OUT = f"{W}/datasets/locked_test_40.json"; os.makedirs(f"{W}/datasets", exist_ok=True)
cases = []; exclude = set(DEV) | {(r, p) for r, p, _, _ in POS} | set((r, n) for (r, _), n in PINNED.items())
for repo, n, rv, gt in POS:
    pr_rec = record(repo, n, True, gt, rv); rvp = pr(repo, rv); pr_rec["revert_title"] = rvp["title"]; pr_rec["revert_merged_at"] = rvp["merged_at"]
    cn = PINNED.get((repo, n)); src = "pinned_from_original_run"
    if cn is None:
        cn = control_for(repo, pr_rec["merged_at"], exclude, 60); src = "mined_window_60d"
        if cn is None: cn = control_for(repo, pr_rec["merged_at"], exclude, 180); src = "mined_window_180d"
    assert cn is not None, (repo, n)
    exclude.add((repo, cn)); c = record(repo, cn, False); c["matched_to"] = f"{repo}#{n}"; c["control_source"] = src
    assert (repo, cn) not in DEV
    cases += [pr_rec, c]; print(repo, n, "->", cn, src, pr_rec["leakage_check"], c["leakage_check"], flush=True)
    json.dump({"meta": {"split": "locked_test", "locked": True, "rebuilt": "2026-12-13 after box replacement"}, "cases": cases}, open(OUT, "w"), indent=1)
print("DONE", len(cases), "PASS", sum(c["leakage_check"] == "PASS" for c in cases))
