import json,os,re,sys,time,urllib.request,urllib.error,concurrent.futures as cf
from rank_bm25 import BM25Okapi
import tiktoken
W=os.environ.get('PR_ORACLE_WORK','work'); RES='cached/live'
RAW=f'{RES}/raw'; os.makedirs(RAW,exist_ok=True)
enc=tiktoken.get_encoding('o200k_base')
ds={c['pr_number']:c for c in json.load(open(f'{RES}/dataset.json'))}
man={m['pr_number']:m for m in json.load(open(f'{RES}/context_packs_manifest.json'))}
URL='https://api.subq.ai/v1/chat/completions'; MODEL='subq-savant-1.4'
REF=re.compile(r'(#|/(?:issues|pull)/)(\d{2,6})\b')
def scrub_body(t,maxnum):
    return REF.sub(lambda m: m.group(0) if int(m.group(2))<=maxnum else '[future-ref-redacted]', t or '')
SYS=("You are PR Oracle, a principal maintainer of the aiohttp library. A pull request has just been merged. "
 "Predict whether it will cause a regression serious enough that maintainers will need to revert it (behavioral, runtime, protocol, security, "
 "memory, concurrency, API-compatibility or test/build breakage). Most merged PRs are fine: only set will_regress=true if you would bet on a revert. "
 "Respond with ONLY a JSON object, no prose, with keys: will_regress (bool), confidence (0-1 float, probability that it regresses), "
 "severity (one of none|low|medium|high|critical), predicted_failure_mode (string, concrete), implicated_files (list of repo paths), "
 "historical_references (list of strings citing commits/issues/PRs or code from the provided context that support the call; empty if none), "
 "repro_test_idea (string).")
def pr_block(c):
    body=scrub_body(c['body'],man[c['pr_number']]['max_issue_number_before_merge'])
    return f"## MERGED PR UNDER REVIEW\nTitle: {c['title']}\nTarget branch: {c['base_ref']}\nDescription:\n{body}\n\nDiff:\n{c['diff']}\n"
def tokenize(s): return re.findall(r'[A-Za-z_][A-Za-z0-9_]{2,}',s.lower())
def chunks_of(pack):
    out=[]; lines=pack.split('\n'); cur=[]; size=0; hdr=''
    for ln in lines:
        if ln.startswith('=== FILE:') or ln.startswith('--- commit') or ln.startswith('--- PR') or ln.startswith('--- issue') or ln.startswith('## SECTION'):
            if cur: out.append('\n'.join(cur)); cur=[]; size=0
            hdr=ln
        cur.append(ln); size+=len(ln)+1
        if size>1800:
            out.append('\n'.join(cur)); cur=[hdr+' (cont.)'] if hdr else []; size=0
    if cur: out.append('\n'.join(cur))
    return [c for c in out if c.strip()]
def build(n,mode):
    c=ds[n]; pb=pr_block(c); meta={}
    if mode=='diff_only': ctx=''
    else:
        pack=open(f'{W}/packs/{n}.txt').read()
        if mode=='full_context': ctx=pack
        else:
            ch=chunks_of(pack); bm=BM25Okapi([tokenize(x) for x in ch])
            q=tokenize(c['title']+' '+c['body']+' '+c['diff'])[:4000]
            sc=bm.get_scores(q); top=sorted(range(len(ch)),key=lambda i:-sc[i])[:20]
            meta['bm25_chunks_total']=len(ch); meta['bm25_top20_headers']=[ch[i].split('\n',1)[0][:120] for i in top]
            ctx='# Top-20 BM25-retrieved chunks from the temporal-safe aiohttp pack (source/commits/issues)\n'+'\n\n'.join(f'[chunk {r+1}]\n{ch[i]}' for r,i in enumerate(top))
    user=(ctx+'\n\n' if ctx else '')+pb+'\nReturn the JSON object now.'
    meta['prompt_tokens_tiktoken_o200k']=len(enc.encode(SYS+user,disallowed_special=()))
    return user,meta
import threading
_cv=threading.Condition(); _inflight=[0]; CAP=int(os.environ.get('TOKCAP','4700000'))
def call(user):
    est=int(len(user)/3.2)+2000
    with _cv:
        _cv.wait_for(lambda: _inflight[0]==0 or _inflight[0]+est<=CAP)
        _inflight[0]+=est
    try: return _call(user)
    finally:
        with _cv:
            _inflight[0]-=est; _cv.notify_all()
def _call(user):
    key=os.environ['SUBQ_API_KEY']
    stream=os.environ.get('STREAM','0')=='1'
    payload={'model':MODEL,'temperature':1,'messages':[{'role':'system','content':SYS},{'role':'user','content':user}]}
    if stream: payload.update(stream=True,stream_options={'include_usage':True})
    req=urllib.request.Request(URL,data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    t=time.time()
    with urllib.request.urlopen(req,timeout=1800) as r:
        if not stream: return json.loads(r.read()),time.time()-t
        parts=[]; usage=None; rid=None; model=None; fin=None
        for raw in r:
            ln=raw.decode('utf-8','replace').strip()
            if not ln.startswith('data:'): continue
            dat=ln[5:].strip()
            if dat=='[DONE]': break
            ev=json.loads(dat); rid=ev.get('id',rid); model=ev.get('model',model)
            if ev.get('usage'): usage=ev['usage']
            for ch in ev.get('choices') or []:
                c=(ch.get('delta') or {}).get('content')
                if c: parts.append(c)
                if ch.get('finish_reason'): fin=ch['finish_reason']
    d={'id':rid,'model':model,'usage':usage,'streamed':True,'choices':[{'message':{'content':''.join(parts)},'finish_reason':fin}]}
    return d,time.time()-t
def parse(txt):
    if not txt: return None
    m=re.search(r'\{.*\}',txt,re.S)
    if not m: return None
    try: return json.loads(m.group(0))
    except Exception: return None
def job(n,mode):
    fp=f'{RAW}/{n}_{mode}.json'
    if os.path.exists(fp):
        old=json.load(open(fp))
        if old.get('parsed') is not None: return f'cached {n} {mode}'
    user,meta=build(n,mode); err=None
    for att in range(4):
        try:
            d,lat=call(user); txt=d['choices'][0]['message'].get('content'); p=parse(txt)
            rec=dict(pr_number=n,mode=mode,model=d.get('model'),response_id=d.get('id'),temperature=1,latency_s=round(lat,2),usage=d.get('usage'),
                     finish_reason=d['choices'][0].get('finish_reason'),raw_content=txt,parsed=p,attempt=att+1,**meta,
                     ts=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
            json.dump(rec,open(fp,'w'),indent=1)
            if p is not None: return f'ok {n} {mode} {lat:.0f}s {d.get("usage",{}).get("prompt_tokens")}'
            err='unparsed'
        except urllib.error.HTTPError as e: err=f'HTTP {e.code} {e.read()[:300]!r}'
        except Exception as e: err=f'{type(e).__name__}: {str(e)[:200]}'
        print('retry',n,mode,err,flush=True); time.sleep(30*(att+1))
    json.dump(dict(pr_number=n,mode=mode,error=err,parsed=None,**meta),open(fp,'w'),indent=1)
    return f'FAIL {n} {mode} {err}'
if __name__=='__main__':
    modes=sys.argv[1].split(','); prs=[int(x) for x in sys.argv[2].split(',')] if len(sys.argv)>2 else list(ds)
    workers=int(os.environ.get('WORKERS','4'))
    with cf.ThreadPoolExecutor(workers) as ex:
        fs=[ex.submit(job,n,m) for m in modes for n in prs]
        for f in cf.as_completed(fs): print(f.result(),flush=True)
