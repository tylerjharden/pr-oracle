
import json, os, re, subprocess, sys, time, requests
TOK = subprocess.check_output(["gh","auth","token"]).decode().strip()
S = requests.Session(); S.headers.update({"Authorization": f"Bearer {TOK}", "Accept":"application/vnd.github+json"})
def get(url, accept=None, **kw):
    h = {"Accept": accept} if accept else {}
    for i in range(7):
        r = S.get(url, timeout=120, headers=h, **kw)
        if r.status_code in (403,429,502,503,504):
            if r.status_code==403 and "rate limit" not in r.text.lower() and "secondary" not in r.text.lower(): r.raise_for_status()
            time.sleep(min(90, 2**i*4)); continue
        if r.status_code == 404: return None
        r.raise_for_status(); return r
    r.raise_for_status()
_last=[0.0]
def search(q, per_page=100, page=1, kind="issues"):
    dt = time.time()-_last[0]
    if dt < 2.2: time.sleep(2.2-dt)
    _last[0]=time.time()
    return get(f"https://api.github.com/search/{kind}", params={"q": q, "per_page": per_page, "page": page}).json()
CODE_EXT = (".py",".pyx",".pyi",".pxd",".c",".h",".ts",".tsx",".js",".mjs",".cjs",".mts",".vue",".svelte")
def is_code(p):
    pl = p.lower()
    if not pl.endswith(CODE_EXT): return False
    parts = pl.split("/")
    if any(x in ("tests","test","testing","__tests__","docs","doc","docs_src",".github","examples","example","benchmarks","bench","scripts","tools","playgrounds","sites","fixtures","samples") for x in parts[:-1]): return False
    name = parts[-1]
    if name.startswith("test_") or name.endswith(("_test.py",".test.ts",".spec.ts",".test.js",".spec.js",".test.tsx")) or name in ("conftest.py","noxfile.py","setup.py","vitest.config.ts"): return False
    return True
BAD_TITLE = re.compile(r"\b(bump|deps?|dependabot|ci|docs?|typo|pre-commit|release|version|changelog|workflow|readme|lint|ruff|mypy config|build\(|chore)\b", re.I)
def pr(repo, n):
    r = get(f"https://api.github.com/repos/{repo}/pulls/{n}"); return r.json() if r else None
def files(repo, n):
    out=[]; page=1
    while True:
        js = get(f"https://api.github.com/repos/{repo}/pulls/{n}/files", params={"per_page":100,"page":page}).json()
        out += js
        if len(js)<100 or page>=30: break
        page+=1
    return out
