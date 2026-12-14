
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from savant_ledger import reserve
import json, os, time, requests, random, fcntl
API = "https://api.subq.ai/v1/chat/completions"; MODEL = "subq-savant-1.4"
KEY = os.environ["SUBQ_API_KEY"]
BIG = 1_500_000
SLOT_DIR = os.environ.get("OPTB_WORK", ".") + "/locks"; os.makedirs(SLOT_DIR, exist_ok=True)
class Gate:
    """Two cross-process slots (max 2 of my calls in flight). A call over 1.5M takes both."""
    def __init__(self, est): self.est = est; self.fds = []
    def __enter__(self):
        need = 2 if self.est > BIG else 1
        while True:
            fds = []
            for i in range(2):
                fd = os.open(f"{SLOT_DIR}/slot{i}", os.O_CREAT | os.O_RDWR)
                try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); fds.append(fd)
                except BlockingIOError: os.close(fd)
                if len(fds) == need: break
            if len(fds) == need: self.fds = fds; return self
            for fd in fds: fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)
            time.sleep(float(os.environ.get("GATE_SLEEP", "3")) + random.random()*2)
    def __exit__(self, *a):
        for fd in self.fds: fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)
def complete(messages, est_tokens, max_tokens=16000, effort="high", log=print):
    payload = {"model": MODEL, "temperature": 1, "reasoning_effort": effort, "max_tokens": max_tokens, "messages": messages, "stream": True, "stream_options": {"include_usage": True}}
    deadline = float(os.environ.get("CALL_DEADLINE", "1800"))
    for attempt in range(9):
        with Gate(est_tokens), reserve(est_tokens, log=log):
            t0 = time.time()
            try:
                r = requests.post(API, json=payload, headers={"Authorization": f"Bearer {KEY}"}, stream=True, timeout=(60, 600))
                if r.status_code == 429 or r.status_code >= 500:
                    body = r.text[:300].replace(KEY, "[redacted]"); r.close()
                    wait = min(600, 20 * 2**attempt) + random.uniform(0, 10); log(f"HTTP {r.status_code} attempt {attempt} wait {wait:.0f}s: {body[:120]}"); err = wait
                elif r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300].replace(KEY,'[redacted]')}")
                else:
                    content = []; usage = None
                    for line in r.iter_lines(decode_unicode=True):
                        if time.time() - t0 > deadline: r.close(); raise requests.Timeout("wall deadline")
                        if not line or not line.startswith("data:"): continue
                        data = line[5:].strip()
                        if data == "[DONE]": break
                        ev = json.loads(data)
                        if ev.get("usage"): usage = ev["usage"]
                        for ch in ev.get("choices") or []:
                            d = ch.get("delta") or {}
                            if d.get("content"): content.append(d["content"])
                    if not "".join(content).strip() and usage is None:
                        wait = min(300, 20 * 2**attempt); log(f"empty stream attempt {attempt} wait {wait}s"); err = wait
                    else:
                        return {"content": "".join(content), "usage": usage, "latency_s": round(time.time()-t0, 2), "attempts": attempt+1}
            except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
                wait = min(600, 20 * 2**attempt); log(f"net error {type(e).__name__} attempt {attempt} wait {wait}s"); err = wait
        time.sleep(err)
    raise RuntimeError("exhausted retries")
def parse_json(text):
    import re
    try: return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if not m: raise ValueError("no json")
        return json.loads(m.group(0))
JUDGE_SYS = "You grade whether a predicted failure mode matches a recorded root cause of a reverted pull request. Same mechanism counts even if worded differently; a different bug in the same file does not count. Reply with one JSON object: {\"match_probability\": number between 0 and 1, \"reason\": short string}."
def judge(gt, pred_text, log=print):
    msgs = [{"role": "system", "content": JUDGE_SYS}, {"role": "user", "content": f"Recorded root cause:\n{gt}\n\nPredicted failure mode:\n{pred_text}\n"}]
    r = complete(msgs, 5000, max_tokens=4000, effort="medium", log=log)
    try: return float(parse_json(r["content"])["match_probability"]), r
    except Exception: return None, r
