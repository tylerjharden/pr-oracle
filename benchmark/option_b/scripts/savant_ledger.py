"""Shared Savant in-flight token ledger for box runners.

Usage:
    from savant_ledger import reserve
    with reserve(est_input_tokens):
        ...make one Savant call...

Each in-flight call writes /var/tmp/savant/savant-inflight/<pid>-<uuid>.json = {"tokens", "started"} and removes it on exit.
A call starts only when sum(live entries) + tokens <= LIMIT (default 4.6M); entries whose pid is dead are ignored and cleaned.
Otherwise it backs off 30 s and retries.
"""
import json, os, time, uuid, contextlib, fcntl
DIR = os.environ.get("SAVANT_LEDGER_DIR", "/var/tmp/savant/savant-inflight")
LIMIT = int(os.environ.get("SAVANT_LEDGER_LIMIT", "4600000"))
BACKOFF = float(os.environ.get("SAVANT_LEDGER_BACKOFF", "30"))
os.makedirs(DIR, exist_ok=True)

def _alive(pid):
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except PermissionError: return True

def inflight():
    total = 0
    for name in os.listdir(DIR):
        if not name.endswith(".json"): continue
        path = os.path.join(DIR, name)
        try:
            pid = int(name.split("-", 1)[0])
            if not _alive(pid):
                os.remove(path); continue
            total += int(json.load(open(path))["tokens"])
        except (ValueError, OSError, KeyError, json.JSONDecodeError):
            continue
    return total

@contextlib.contextmanager
def reserve(tokens, log=None):
    path = os.path.join(DIR, f"{os.getpid()}-{uuid.uuid4().hex}.json")
    lock = open(os.path.join(DIR, ".lock"), "w")
    while True:
        fcntl.flock(lock, fcntl.LOCK_EX)  # check-and-write is atomic across runners
        try:
            used = inflight()
            if used + tokens <= LIMIT:
                tmp = path + ".tmp"
                json.dump({"tokens": int(tokens), "started": time.time()}, open(tmp, "w"))
                os.replace(tmp, path)
                break
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
        if log: log(f"ledger busy: {used:,} in flight + {tokens:,} > {LIMIT:,}; backoff {BACKOFF:.0f}s")
        time.sleep(BACKOFF)
    lock.close()
    try:
        yield
    finally:
        try: os.remove(path)
        except FileNotFoundError: pass
