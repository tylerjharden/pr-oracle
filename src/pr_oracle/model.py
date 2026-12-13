from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class CaseKind(str, Enum):
    REGRESSION = "regression"
    CONTROL = "control"


class Mode(str, Enum):
    DIFF_ONLY = "diff_only"
    RAG = "rag"
    FULL_CONTEXT = "full_context"


class Severity(str, Enum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class BlobKind(str, Enum):
    FILE = "file"
    COMMIT = "commit"
    ISSUE = "issue"
    DIFF = "diff"


class LeakError(RuntimeError):
    pass


@dataclass(frozen=True)
class Citation:
    path: str
    symbol: str
    line_start: int | None = None
    line_end: int | None = None


@dataclass(frozen=True)
class EvidenceRef:
    kind: str
    ref: str


@dataclass(frozen=True)
class GroundTruth:
    severity: Severity
    invariant: str
    failure_mode: str
    term_groups: tuple[tuple[str, ...], ...]
    implicated: tuple[Citation, ...]
    historical_evidence: tuple[EvidenceRef, ...]
    revert_pr: int
    revert_sha: str
    revert_merged_at: datetime
    revert_url: str
    revert_title: str
    bug_issue: int | None
    bug_issue_created_at: datetime | None
    bug_issue_url: str | None
    bug_issue_title: str | None


@dataclass(frozen=True)
class BenchmarkCase:
    id: str
    kind: CaseKind
    repo: str
    pr_number: int
    title: str
    html_url: str
    base_sha: str
    merged_at: datetime
    merge_commit_sha: str
    body: str
    diff: str
    ground_truth: GroundTruth | None
    paired_with: str | None


@dataclass(frozen=True)
class IssueComment:
    created_at: datetime
    body: str


@dataclass(frozen=True)
class IssueRecord:
    number: int
    title: str
    body: str
    created_at: datetime
    comments: tuple[IssueComment, ...]


@dataclass(frozen=True)
class Blob:
    kind: BlobKind
    key: str
    text: str
    tokens: int
    truncated: bool
    source_date: datetime | None


@dataclass(frozen=True)
class TokenReport:
    source: int
    commits: int
    issues: int
    diff: int
    total: int
    budget: int
    window: int
    files_included: int
    files_omitted: int
    files_truncated: int
    commits_included: int
    commits_omitted: int
    issues_included: int
    issues_omitted: int


@dataclass(frozen=True)
class ContextPack:
    repo: str
    base_sha: str
    cutoff: datetime
    blobs: tuple[Blob, ...]
    report: TokenReport


@dataclass(frozen=True)
class Prediction:
    case_id: str
    mode: Mode
    provenance: str
    model: str | None
    will_regress: bool
    severity: Severity
    failure_mode: str
    invariant: str
    implicated: tuple[Citation, ...]
    historical_evidence: tuple[EvidenceRef, ...]
    repro: str
