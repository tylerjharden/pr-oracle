import json,os,re,io,tarfile,subprocess,sys,hashlib
from collections import deque
import tiktoken
W=os.environ.get('PR_ORACLE_WORK','work'); RES='cached/live'
enc=tiktoken.get_encoding('o200k_base')
def ntok(s): return len(enc.encode(s,disallowed_special=()))
ds=json.load(open(f'{RES}/dataset.json'))
commits={}
for l in open(f'{W}/commits.jsonl'):
    c=json.loads(l); commits[c['sha']]=c
issues=[json.loads(l) for l in open(f'{W}/issues.jsonl')]
issues.sort(key=lambda x:x['number'])
EXT=('.py','.pyx','.pxd','.c','.h','.rst','.md','.txt','.toml','.cfg','.ini','.in')
SKIP_DIR=('vendor/','docs/_static','.git/')
def order(p):
    for i,pre in enumerate(['aiohttp/','tests/','examples/','setup.py','docs/','CHANGES']):
        if p.startswith(pre): return (i,p)
    return (5,p)
REF=re.compile(r'(?:#|/(?:issues|pull)/)(\d{2,6})\b')
def scrub(text,maxnum):
    bad=[int(m) for m in REF.findall(text) if int(m)>maxnum]
    return bad
BUDGET=int(sys.argv[1]) if len(sys.argv)>1 else 2_900_000
os.makedirs(f'{W}/packs',exist_ok=True); os.makedirs(f'{W}/tar',exist_ok=True)
manifest=[]
for case in ds:
    n=case['pr_number']; base=case['base_sha']; T=case['merged_at']
    tp=f'{W}/tar/{base}.tar.gz'
    if not os.path.exists(tp):
        with open(tp,'wb') as f: subprocess.run(['gh','api',f'repos/aio-libs/aiohttp/tarball/{base}'],stdout=f,check=True)
    files=[]
    with tarfile.open(tp) as tf:
        for m in tf.getmembers():
            if not m.isfile(): continue
            p=m.name.split('/',1)[1] if '/' in m.name else m.name
            if any(s in p for s in SKIP_DIR) or not p.endswith(EXT) or m.size>300_000: continue
            if p.startswith('requirements/') or 'lock' in p.lower(): continue
            b=tf.extractfile(m).read()
            try: t=b.decode('utf-8')
            except UnicodeDecodeError: continue
            files.append((p,t))
    files.sort(key=lambda x:order(x[0]))
    # ancestry of base
    seen=set(); q=deque([base]); anc=[]
    while q:
        s=q.popleft()
        if s in seen or s not in commits: continue
        seen.add(s); anc.append(commits[s]); q.extend(commits[s]['parents'])
    assert base in commits, f'base {base} not in master graph'
    anc.sort(key=lambda c:c['date'])
    tree_commit_date=commits[base]['date']
    iss=[i for i in issues if i['created_at']<T and i['number']!=n]
    maxnum=max(i['number'] for i in iss)
    leak_dropped=[]; clean=[]
    for i in iss:
        bad=scrub(i['title']+' '+i['body'],maxnum)
        if bad: leak_dropped.append(i['number']); continue
        clean.append(i)
    canc=[]; cdrop=0
    for c in anc:
        if scrub(c['msg'],maxnum): cdrop+=1; continue
        canc.append(c)
    # leakage asserts
    assert max(c['date'] for c in canc)<T and max(c['adate'] for c in canc)<T
    assert max(i['created_at'] for i in clean)<T
    assert tree_commit_date<T
    # build sections with progressive trimming
    def render(ib,cb,drop_old_issues,drop_docs):
        src=''.join(f'\n=== FILE: {p} ===\n{t}' for p,t in files if not (drop_docs and (p.startswith('docs/') or p.startswith('CHANGES'))))
        com=''.join(f"\n--- commit {c['sha'][:10]} | {c['date']} | {c['author']}\n{c['msg'][:cb]}" for c in canc)
        ii=clean[drop_old_issues:]
        isu=''.join(f"\n--- {'PR' if i['pr'] else 'issue'} #{i['number']} | opened {i['created_at']} | {i['title']}\n{i['body'][:ib]}" for i in ii)
        return src,com,isu,len(ii)
    plans=[(600,2000,0,False),(250,2000,0,False),(250,600,0,False),(120,300,0,False)]
    for k in range(1,15): plans.append((120,300,int(len(clean)*k/15),False))
    plans.append((120,300,int(len(clean)*0.9),True))
    for plan in plans:
        src,com,isu,ni=render(*plan)
        ts,tc,ti=ntok(src),ntok(com),ntok(isu)
        if ts+tc+ti<=BUDGET: break
    pack=(f'# aiohttp temporal-safe context pack (snapshot {base}, strictly before {T})\n'
          f'## SECTION 1: SOURCE TREE at {base}\n{src}\n\n## SECTION 2: COMMIT HISTORY (ancestors of {base}, oldest first)\n{com}\n\n'
          f'## SECTION 3: ISSUES & PRs opened before {T} (title + opening text)\n{isu}\n')
    open(f'{W}/packs/{n}.txt','w').write(pack)
    m=dict(pr_number=n,base_sha=base,merged_at=T,tree_commit_date=tree_commit_date,files=len(files),commits=len(canc),commits_dropped_future_ref=cdrop,
           issues=ni,issues_dropped_future_ref=len(leak_dropped),max_issue_number_before_merge=maxnum,trim_plan=dict(zip(['issue_body_chars','commit_msg_chars','oldest_issues_dropped','docs_dropped'],plan)),
           tokens_source=ts,tokens_commits=tc,tokens_issues=ti,tokens_pack_total=ntok(pack),
           max_commit_date=max(c['date'] for c in canc),max_commit_author_date=max(c['adate'] for c in canc),max_issue_created=max(i['created_at'] for i in clean[plan[2]:]),
           leakage_check='PASS', pack_sha256=hashlib.sha256(pack.encode()).hexdigest())
    manifest.append(m); print(json.dumps(m),flush=True)
json.dump(manifest,open(f'{RES}/context_packs_manifest.json','w'),indent=1)
