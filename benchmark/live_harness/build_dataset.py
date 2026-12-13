import json,subprocess,sys
R='aio-libs/aiohttp'
def gh(*a,raw=False):
    p=subprocess.run(['gh','api',*a],capture_output=True,text=True)
    if p.returncode: raise SystemExit('gh fail '+' '.join(a)+p.stderr[:300])
    return p.stdout if raw else json.loads(p.stdout)
GT={
 10464:dict(is_reverted=True,revert_pr_number=10656,linked_issue_numbers=[10617],implicated_files=['aiohttp/connector.py'],category='concurrency/resource (fd lifecycle)',
  ground_truth_reason="Explicitly closing the socket when start_connection() fails caused a regression on the default SelectorEventLoop: under cancellation/timeout the fd is closed while asyncio still tracks it, so the fd number gets reused and later connections fail with BlockingIOError / 'File descriptor N is used by transport' (#10617). Reverted in #10656."),
 9911:dict(is_reverted=True,revert_pr_number=9972,linked_issue_numbers=[],implicated_files=['aiohttp/web_urldispatcher.py'],category='API/behavioral compat',
  ground_truth_reason="StaticResource built its allowed_methods set once in __init__; code that appends routes to resource._routes after construction (aiohttp-cors adds OPTIONS handlers) no longer had those methods allowed, breaking CORS preflight (405). Reverted in #9972."),
 5793:dict(is_reverted=True,revert_pr_number=6128,revert_commit='47ab6dfd',linked_issue_numbers=[6126],implicated_files=['aiohttp/client.py'],category='runtime/timeout semantics',
  ground_truth_reason="Passing the websocket timeout into the initial ws_connect HTTP request changed timeout semantics (ws receive/close timeout reused as request timeout) and broke the test suite immediately after merge; asvetlov reverted on master (47ab6dfd) and in the 3.8 backport (#6128)."),
 3194:dict(is_reverted=True,revert_pr_number=3352,linked_issue_numbers=[3350],implicated_files=['aiohttp/web_app.py'],category='lifecycle/ordering logic',
  ground_truth_reason="Mixing cleanup_ctx into on_startup ordering made CleanupContext inconsistent: append() takes a generator but iteration yields internal wrapper objects, removing an item does not unregister its on_startup entry, and insert(0, gen) does not register a startup item (#3350). Reverted in #3352."),
 3492:dict(is_reverted=True,revert_pr_number=8300,linked_issue_numbers=[],implicated_files=['aiohttp/multipart.py'],category='protocol/security',
  ground_truth_reason="Accepting bare LF line endings in multipart parsing deviates from the RFC CRLF grammar and creates a parser-differential / HTTP request smuggling risk; reverted in #8300."),
 517:dict(is_reverted=True,revert_pr_number=539,linked_issue_numbers=[],implicated_files=['aiohttp/web_urldispatcher.py'],category='memory/resource',
  ground_truth_reason="Using mmap to read files in the StaticRoute sendfile fallback increases memory consumption for large files (mapped pages pulled into RAM) versus chunked reads + OS page cache; reverted in #539."),
 5364:dict(is_reverted=True,revert_pr_number=6143,linked_issue_numbers=[3561],implicated_files=['aiohttp/_http_parser.pyx','aiohttp/_cparser.pxd','setup.py','Makefile'],category='protocol parser / build',
  ground_truth_reason="Migrating the C HTTP parser from http-parser to llhttp broke CI right after merge (parser/test failures in the C-extension build); reverted in #6143 and re-landed later with fixes."),
 1217:dict(is_reverted=True,revert_pr_number=1295,linked_issue_numbers=[1292],implicated_files=['aiohttp/client_reqrep.py'],category='public API contract',  # gitleaks:allow
  ground_truth_reason="Switching ClientResponse.url from str to yarl.URL broke the documented public interface (users treat resp.url as a string); reported in #1292 and partially reverted in #1295 (resp.url back to str, resp.url_obj added)."),
 10569:dict(is_reverted=False),10003:dict(is_reverted=False),6178:dict(is_reverted=False),3305:dict(is_reverted=False),
}
out=[]
for n,g in GT.items():
    pr=gh(f'repos/{R}/pulls/{n}')
    mc=pr['merge_commit_sha']
    p=subprocess.run(['gh','api',f'repos/{R}/commits/{mc}'],capture_output=True,text=True)
    if p.returncode==0:
        base=json.loads(p.stdout)['parents'][0]['sha']; base_src='merge_commit_first_parent'
    else:
        sr=gh('-X','GET','search/commits','-f',f'q=repo:{R} "Merge pull request #{n} "')
        hits=[i for i in sr['items'] if i['commit']['message'].startswith(f'Merge pull request #{n} ')]
        if hits:
            mc=hits[0]['sha']; base=hits[0]['parents'][0]['sha']; base_src='merge_commit_first_parent(search)'
        else:
            base=pr['base']['sha']; base_src='pr_base_sha'
    diff=gh('-H','Accept: application/vnd.github.diff',f'repos/{R}/pulls/{n}',raw=True)
    files=[f['filename'] for f in gh(f'repos/{R}/pulls/{n}/files','-X','GET','-f','per_page=100')]
    rec=dict(base_sha_source=base_src,pr_number=n,title=pr['title'],body=(pr['body'] or ''),base_ref=pr['base']['ref'],base_sha=base,merge_commit_sha=mc,merged_at=pr['merged_at'],
      changed_files=files,diff=diff,is_reverted=g['is_reverted'],revert_pr_number=g.get('revert_pr_number'),revert_commit=g.get('revert_commit'),
      ground_truth_reason=g.get('ground_truth_reason','Not reverted; merged cleanly and stayed in the codebase (control).'),
      implicated_files=g.get('implicated_files',[]),linked_issue_numbers=g.get('linked_issue_numbers',[]),category=g.get('category','control'))
    out.append(rec)
    print(n,pr['merged_at'],base[:8],pr['base']['ref'],len(diff),'chars',len(files),'files',files[:6],flush=True)
json.dump(out,open(sys.argv[1],'w'),indent=1)
