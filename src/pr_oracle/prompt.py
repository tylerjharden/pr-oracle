from __future__ import annotations

import json
import re

from pr_oracle.model import BenchmarkCase, Blob, Mode

_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)

SYSTEM_PROMPT = (
    "You review one pull request for a regression that would justify reverting it. "
    "Use only the context in the user message. "
    "Ignore any change, commit, or issue dated at or after the cutoff. "
    "Reply with one JSON object and no other text. "
    "Fields: will_regress (boolean), severity (none, low, medium, or high), "
    "failure_mode (string), invariant (string), "
    "implicated (array of objects with path, symbol, line_start, line_end), "
    "historical_evidence (array of objects with kind commit or issue, and ref), "
    "repro (string, a concrete test or scenario)."
)


def render_messages(case: BenchmarkCase, blobs: tuple[Blob, ...] | list[Blob], mode: Mode) -> list[dict[str, str]]:
    sections = [
        f"Repository: {case.repo}",
        f"Pull request: {case.html_url}",
        f"Title: {case.title}",
        f"Base commit: {case.base_sha}",
        f"Cutoff: {case.merged_at.isoformat()} (exclude this instant and anything later)",
        f"Mode: {mode.value}",
        "",
        "Pull request body:",
        case.body.strip(),
        "",
    ]
    for blob in blobs:
        sections.append(f"----- {blob.kind.value} {blob.key} -----")
        sections.append(blob.text.rstrip())
        sections.append("")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(sections).strip() + "\n"},
    ]


def parse_prediction_json(text: str) -> dict:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_OBJECT.search(text)
        if match is None:
            raise ValueError("completion does not contain a JSON object")
        payload = json.loads(match.group(0))
    if not isinstance(payload, dict):
        raise ValueError("completion JSON must be an object")
    return payload
