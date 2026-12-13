from __future__ import annotations

import json
import urllib.error
import urllib.request

API_URL = "https://api.subq.ai/v1/chat/completions"
MODEL = "subq-savant-1.4"
TEMPERATURE = 1
ALLOWED_EFFORT = frozenset({"low", "high", "max", "minimal", "medium", "xhigh"})


class SavantError(RuntimeError):
    pass


def build_request(
    messages: list[dict[str, str]],
    *,
    reasoning_effort: str = "high",
    max_tokens: int = 16000,
) -> dict:
    if reasoning_effort not in ALLOWED_EFFORT:
        raise ValueError("reasoning_effort must stay enabled")
    if not messages:
        raise ValueError("messages are required")
    return {
        "model": MODEL,
        "temperature": TEMPERATURE,
        "reasoning_effort": reasoning_effort,
        "max_tokens": max_tokens,
        "messages": messages,
    }


def complete(
    messages: list[dict[str, str]],
    api_key: str,
    *,
    reasoning_effort: str = "high",
    max_tokens: int = 16000,
    url: str = API_URL,
    opener=None,
) -> str:
    if not api_key or api_key.strip() != api_key or "\n" in api_key:
        raise ValueError("api key is empty or malformed")
    payload = build_request(
        messages,
        reasoning_effort=reasoning_effort,
        max_tokens=max_tokens,
    )
    data = json.dumps(payload).encode()
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    send = opener or urllib.request.urlopen
    try:
        with send(request, timeout=120) as response:
            raw = response.read().decode()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        detail = detail.replace(api_key, "[redacted]")
        raise SavantError(f"Savant returned HTTP {exc.code}: {detail[:500]}") from None
    return _message_text(json.loads(raw))


def _message_text(payload: dict) -> str:
    choices = payload.get("choices") or []
    if not choices:
        raise SavantError("Savant returned no choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise SavantError("Savant returned an empty completion")
    return content
