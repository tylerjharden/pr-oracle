
"""source_commits packs at base_sha (GitHub API only). Cap 1.4M tokens: commits (newest ancestors of base_sha first) up to 420K, source fills the rest."""
import json, sys, io, os, re, tarfile, hashlib, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from ghlib import get
import tiktoken
enc = tiktoken.get_encoding("o200k_base"); ntok = lambda s: len(enc.encode(s, disallowed_special=()))
W = os.environ.get("OPTB_WORK", "."); split = sys.argv[1]
CAP = 1_400_000; COMMIT_BUDGET = 420_000
OUT = f"{W}/packs_sc_{split}"; os.makedirs(OUT, exist_ok=True)
SUF = {".py",".pyi",".pyx",".pxd",".pxi",".c",".h",".cpp",".ts",".tsx",".js",".mjs",".cjs",".mts",".cts",".vue",".svelte",".rst",".md",".toml",".cfg",".ini",".json",".yml",".yaml",".txt"}
SKIP_DIRS = ("node_modules/", "dist/", ".git/", "vendor/", "__snapshots__/")
REF = re.compile(r"#(\d+)")
cases = json.load(open(f"{W}/datasets/{split}.json"))["cases"]
def build(c):
    key = f'{c["repo"].replace("/","__")}__{c["pr_number"]}'
    if os.path.exists(f"{OUT}/{key}.json"): return json.load(open(f"{OUT}/{key}.json"))
    cblobs = []; ctok = 0; page = 1; dropped = 0; maxc = ""; n = 0; done = False
    while not done and page <= 80:
        js = get(f'https://api.github.com/repos/{c["repo"]}/commits', params={"sha": c["base_sha"], "per_page": 100, "page": page}).json()
        if not js: break
        for cm in js:
            d = cm["commit"]["committer"]["date"]
            if d > c["merged_at"]: raise SystemExit(f"LEAK {key} {cm['sha']}")
            msg = cm["commit"]["message"][:1000]
            if any(int(x) > c["pr_number"] for x in REF.findall(msg)): dropped += 1; continue
            blob = f"----- commit {cm['sha'][:12]} {d} -----\n{msg.rstrip()}\n"; t = ntok(blob)
            if ctok + t > COMMIT_BUDGET: done = True; break
            cblobs.append(blob); ctok += t; n += 1; maxc = max(maxc, d)
        page += 1
    r = get(f'https://api.github.com/repos/{c["repo"]}/tarball/{c["base_sha"]}')
    files = []
    with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as t:
        for m in t.getmembers():
            if not m.isfile() or m.size > 400_000: continue
            path = m.name.split("/", 1)[1] if "/" in m.name else m.name
            if any(s in path for s in SKIP_DIRS) or path.endswith(("lock.json", ".lock", "pnpm-lock.yaml")): continue
            ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
            if ext not in SUF: continue
            data = t.extractfile(m).read()
            if b"\0" in data[:8192]: continue
            files.append((path, data.decode("utf-8", "replace")))
    touched = set(c["changed_files"]); tdirs = {p.rsplit("/", 1)[0] for p in touched if "/" in p}
    def rank(p):
        pl = p.lower(); parts = pl.split("/")
        if p in touched: return 0
        if "/" in p and p.rsplit("/", 1)[0] in tdirs: return 1
        is_test = any(x in ("test", "tests", "__tests__", "testing", "fixtures", "samples") for x in parts) or ".test." in pl or ".spec." in pl or parts[-1].startswith("test_")
        is_doc = any(x in ("docs", "doc", "documentation", "changes", "changelog", "news", "newsfragments", "sites", "site", "website", "playground", "playgrounds", "benchmarks", "examples") for x in parts[:-1]) or pl.endswith((".md", ".rst", ".txt"))
        return 4 if is_doc else 3 if is_test else 2
    files.sort(key=lambda f: (rank(f[0]), f[0]))
    sbud = CAP - ctok; chunks = []; stok = 0; inc = 0; drop = 0
    for p, txt in files:
        blob = f"----- file {p} -----\n{txt.rstrip()}\n"; t = ntok(blob)
        if stok + t > sbud: drop += 1; continue
        chunks.append(blob); stok += t; inc += 1
    text = "".join(chunks) + "\n===== COMMITS (ancestors of base_sha, newest first) =====\n" + "".join(cblobs)
    open(f"{OUT}/{key}.txt", "w").write(text)
    row = {"key": key, "repo": c["repo"], "pr_number": c["pr_number"], "base_sha": c["base_sha"], "merged_at": c["merged_at"], "files_included": inc, "files_dropped_budget": drop,
           "tokens_source": stok, "commits": n, "commits_dropped_future_ref": dropped, "tokens_commits": ctok, "tokens_pack": stok + ctok, "max_commit_date": maxc,
           "leakage_check": "PASS" if (maxc <= c["base_commit_date"] <= c["merged_at"]) else "FAIL", "sha256": hashlib.sha256(text.encode()).hexdigest()}
    json.dump(row, open(f"{OUT}/{key}.json", "w")); print(key, stok, n, ctok, row["leakage_check"], flush=True)
    return row
with cf.ThreadPoolExecutor(4) as ex:
    rows = list(ex.map(build, cases))
json.dump(rows, open(f"{OUT}/manifest.json", "w"), indent=1)
print("DONE", len(rows), "leak PASS", sum(r["leakage_check"] == "PASS" for r in rows))
