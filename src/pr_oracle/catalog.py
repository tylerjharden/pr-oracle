from __future__ import annotations

import json
import re
from pathlib import Path

from pr_oracle.clock import parse_timestamp
from pr_oracle.model import (
    BenchmarkCase,
    CaseKind,
    Citation,
    EvidenceRef,
    GroundTruth,
    Mode,
    Prediction,
    Severity,
)

_SHA = re.compile(r"^[0-9a-f]{40}$")
_PROVENANCE = frozenset({"authored-fixture", "savant-1.4"})


def load_catalog(path: Path, root: Path) -> list[BenchmarkCase]:
    payload = json.loads(path.read_text())
    repo = payload["repo"]
    cases = []
    for raw in payload["cases"]:
        cases.append(_case(raw, repo, root))
    ids = {case.id for case in cases}
    for case in cases:
        if case.paired_with is not None and case.paired_with not in ids:
            raise ValueError(f"{case.id} pairs with unknown case {case.paired_with}")
    return cases


def load_predictions(path: Path) -> list[Prediction]:
    payload = json.loads(path.read_text())
    if not isinstance(payload, list):
        raise ValueError("predictions must be a list")
    return [_prediction(item) for item in payload]


def _case(raw: dict, repo: str, root: Path) -> BenchmarkCase:
    kind = CaseKind(raw["kind"])
    merged_at = parse_timestamp(raw["merged_at"])
    base_sha = _sha(raw["base_sha"], "base_sha")
    merge_sha = _sha(raw["merge_commit_sha"], "merge_commit_sha")
    if base_sha == merge_sha:
        raise ValueError(f"{raw['id']} base_sha and merge_commit_sha are the same")
    diff_path = root / raw["diff_path"]
    diff = diff_path.read_text()
    if not diff.startswith("diff --git "):
        raise ValueError(f"{raw['id']} diff is not a unified diff")
    truth = None
    if kind is CaseKind.REGRESSION:
        if raw.get("ground_truth") is None:
            raise ValueError(f"{raw['id']} regression is missing ground truth")
        truth = _truth(raw["ground_truth"], merged_at, base_sha)
    elif raw.get("ground_truth") is not None:
        raise ValueError(f"{raw['id']} control must not carry ground truth")
    return BenchmarkCase(
        id=raw["id"],
        kind=kind,
        repo=repo,
        pr_number=int(raw["pr_number"]),
        title=raw["title"],
        html_url=raw["html_url"],
        base_sha=base_sha,
        merged_at=merged_at,
        merge_commit_sha=merge_sha,
        body=raw["body"],
        diff=diff,
        ground_truth=truth,
        paired_with=raw.get("paired_with"),
    )


def _truth(raw: dict, merged_at, base_sha: str) -> GroundTruth:
    revert_at = parse_timestamp(raw["revert_merged_at"])
    if revert_at <= merged_at:
        raise ValueError("revert is not after the candidate merge")
    revert_sha = _sha(raw["revert_sha"], "revert_sha")
    if revert_sha == base_sha:
        raise ValueError("revert sha matches the candidate base")
    bug_issue = raw.get("bug_issue")
    bug_at = None
    if bug_issue is not None:
        if not raw.get("bug_issue_created_at"):
            raise ValueError("bug issue is missing created_at")
        bug_at = parse_timestamp(raw["bug_issue_created_at"])
        if bug_at <= merged_at:
            raise ValueError("bug issue is not after the candidate merge")
    groups = tuple(tuple(group) for group in raw["term_groups"])
    if not groups or any(not group for group in groups):
        raise ValueError("term_groups need at least one term each")
    return GroundTruth(
        severity=Severity(raw["severity"]),
        invariant=raw["invariant"],
        failure_mode=raw["failure_mode"],
        term_groups=groups,
        implicated=tuple(
            Citation(
                path=item["path"],
                symbol=item["symbol"],
                line_start=item.get("line_start"),
                line_end=item.get("line_end"),
            )
            for item in raw["implicated"]
        ),
        historical_evidence=tuple(
            EvidenceRef(kind=item["kind"], ref=item["ref"])
            for item in raw.get("historical_evidence", [])
        ),
        revert_pr=int(raw["revert_pr"]),
        revert_sha=revert_sha,
        revert_merged_at=revert_at,
        revert_url=raw["revert_url"],
        revert_title=raw["revert_title"],
        bug_issue=int(bug_issue) if bug_issue is not None else None,
        bug_issue_created_at=bug_at,
        bug_issue_url=raw.get("bug_issue_url"),
        bug_issue_title=raw.get("bug_issue_title"),
    )


def _prediction(raw: dict) -> Prediction:
    provenance = raw["provenance"]
    if provenance not in _PROVENANCE:
        raise ValueError(f"unknown provenance {provenance}")
    model = raw.get("model")
    if provenance == "savant-1.4" and model != "subq-savant-1.4":
        raise ValueError("savant provenance requires model subq-savant-1.4")
    if provenance == "authored-fixture" and model is not None:
        raise ValueError("authored fixtures do not name a model")
    if not isinstance(raw["will_regress"], bool):
        raise ValueError("will_regress must be a boolean")
    return Prediction(
        case_id=raw["case_id"],
        mode=Mode(raw["mode"]),
        provenance=provenance,
        model=model,
        will_regress=raw["will_regress"],
        severity=Severity(raw["severity"]),
        failure_mode=raw.get("failure_mode") or "",
        invariant=raw.get("invariant") or "",
        implicated=tuple(
            Citation(
                path=item["path"],
                symbol=item.get("symbol") or "",
                line_start=item.get("line_start"),
                line_end=item.get("line_end"),
            )
            for item in raw.get("implicated", [])
        ),
        historical_evidence=tuple(
            EvidenceRef(kind=item["kind"], ref=item["ref"])
            for item in raw.get("historical_evidence", [])
        ),
        repro=raw.get("repro") or "",
    )


def _sha(value: str, label: str) -> str:
    if not _SHA.fullmatch(value):
        raise ValueError(f"{label} must be a 40-character sha")
    return value
