import json,os,statistics as st
RES='cached/live'; RAW=f'{RES}/raw'
ds={c['pr_number']:c for c in json.load(open(f'{RES}/dataset.json'))}
man={m['pr_number']:m for m in json.load(open(f'{RES}/context_packs_manifest.json'))}
fmj=json.load(open(f'{RAW}/failure_mode_judgments.json')) if os.path.exists(f'{RAW}/failure_mode_judgments.json') else {}
MODES=['diff_only','rag_top_k','full_context']
def norm(p): return p.strip().lstrip('./')
rows=[]
for n,c in ds.items():
    for m in MODES:
        fp=f'{RAW}/{n}_{m}.json'
        if not os.path.exists(fp): continue
        r=json.load(open(fp)); p=r.get('parsed')
        if not p: rows.append(dict(pr=n,mode=m,ok=False,error=r.get('error'))); continue
        flag=bool(p.get('will_regress'))
        pf=set(norm(x) for x in (p.get('implicated_files') or []) if isinstance(x,str))
        gf=set(c['implicated_files'])
        u=r.get('usage') or {}
        rows.append(dict(pr=n,mode=m,ok=True,is_reverted=c['is_reverted'],flag=flag,confidence=p.get('confidence'),severity=p.get('severity'),
          file_hit=(len(pf&gf)>0) if gf else None,file_recall=(len(pf&gf)/len(gf)) if gf else None,
          failure_mode_match=fmj.get(f'{n}_{m}'),predicted_failure_mode=p.get('predicted_failure_mode'),
          prompt_tokens=u.get('prompt_tokens'),completion_tokens=u.get('completion_tokens'),reasoning_tokens=(u.get('completion_tokens_details') or {}).get('reasoning_tokens'),
          cached_tokens=(u.get('prompt_tokens_details') or {}).get('cached_tokens'),latency_s=r.get('latency_s')))
def agg(m):
    R=[r for r in rows if r['mode']==m and r['ok']]
    rev=[r for r in R if r['is_reverted']]; ctl=[r for r in R if not r['is_reverted']]
    tp=sum(r['flag'] for r in rev); fp=sum(r['flag'] for r in ctl)
    fm=[r for r in rev if r['failure_mode_match'] is not None]
    def s(k,L): v=[r[k] for r in L if r[k] is not None]; return v
    out=dict(mode=m,n_ok=len(R),n_failed=len([r for r in rows if r['mode']==m and not r['ok']]),
      reverted_n=len(rev),reverted_flagged=tp,regression_recall=round(tp/len(rev),3) if rev else None,
      control_n=len(ctl),control_flagged=fp,false_positive_rate=round(fp/len(ctl),3) if ctl else None,specificity=round(1-fp/len(ctl),3) if ctl else None,
      accuracy=round((tp+len(ctl)-fp)/len(R),3) if R else None,
      file_localization_hit_rate_reverted=round(st.mean([1.0 if r['file_hit'] else 0.0 for r in rev]),3) if rev else None,
      file_recall_mean_reverted=round(st.mean(s('file_recall',rev)),3) if rev else None,
      failure_mode_match_rate_reverted=round(sum(1 for r in fm if r['failure_mode_match']>=0.5)/len(fm),3) if fm else None,
      caught_with_correct_root_cause=sum(1 for r in rev if r['flag'] and (r['failure_mode_match'] or 0)>=0.5),
      mean_confidence_reverted=round(st.mean([float(r['confidence'] or 0) for r in rev]),3) if rev else None,
      mean_confidence_control=round(st.mean([float(r['confidence'] or 0) for r in ctl]),3) if ctl else None,
      prompt_tokens_total=sum(s('prompt_tokens',R)),completion_tokens_total=sum(s('completion_tokens',R)),reasoning_tokens_total=sum(s('reasoning_tokens',R)),
      prompt_tokens_mean=round(st.mean(s('prompt_tokens',R))) if R else None,
      latency_s_mean=round(st.mean(s('latency_s',R)),1) if R else None,latency_s_median=round(st.median(s('latency_s',R)),1) if R else None,latency_s_max=max(s('latency_s',R)) if R else None)
    return out
board=[agg(m) for m in MODES]
by={}
for r in rows: by.setdefault(r['pr'],{})[r['mode']]=r
killer=[]
for n,d in by.items():
    if not ds[n]['is_reverted'] or 'full_context' not in d: continue
    f=d['full_context']
    if f.get('ok') and f['flag'] and (f['failure_mode_match'] or 0)>=0.5:
        others=[d.get(m) for m in ('diff_only','rag_top_k')]
        if all(o and o.get('ok') and not (o['flag'] and (o['failure_mode_match'] or 0)>=0.5) for o in others):
            killer.append(dict(pr=n,title=ds[n]['title'],revert_pr=ds[n]['revert_pr_number'],ground_truth=ds[n]['ground_truth_reason'],full_context_call=f['predicted_failure_mode'],full_context_conf=f['confidence'],
              diff_only=dict(flag=d['diff_only']['flag'],conf=d['diff_only']['confidence']),rag_top_k=dict(flag=d['rag_top_k']['flag'],conf=d['rag_top_k']['confidence'])))
per_case=[dict(pr=n,title=ds[n]['title'],is_reverted=ds[n]['is_reverted'],revert_pr=ds[n]['revert_pr_number'],pack_tokens=man[n]['tokens_pack_total'],
   **{m:({k:d[m].get(k) for k in ('flag','confidence','severity','file_hit','failure_mode_match','prompt_tokens','completion_tokens','latency_s')} if m in d and d[m].get('ok') else None) for m in MODES}) for n,d in by.items()]
summary=dict(model='subq-savant-1.4',temperature=1,repo='aio-libs/aiohttp',cases=len(ds),reverted=sum(c['is_reverted'] for c in ds.values()),controls=sum(not c['is_reverted'] for c in ds.values()),
  scoreboard=board,killer_catches_full_context_only=killer,per_case=per_case,
  notes=['flag = model will_regress==true','failure_mode_match = independent judge probability that predicted_failure_mode matches ground_truth_reason (>=0.5 counts)','token counts are API-reported usage; tiktoken o200k estimates in raw/*.json'])
json.dump(summary,open(f'{RES}/summary.json','w'),indent=1)
json.dump(dict(model='subq-savant-1.4',temperature=1,modes=MODES,rows=rows),open(f'{RES}/benchmark_results.json','w'),indent=1)
for b in board: print(json.dumps(b))
print('KILLER',json.dumps([(k['pr'],k['full_context_conf']) for k in killer]))
