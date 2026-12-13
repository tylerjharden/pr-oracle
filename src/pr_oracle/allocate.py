from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pr_oracle.diff import neighbor_paths, touched_paths
from pr_oracle.model import Blob, BlobKind, IssueRecord, TokenReport
from pr_oracle.tokens import CONTENT_BUDGET, WINDOW_TOKENS, count_tokens

SOURCE_SUFFIXES = {
    ".py",
    ".pyi",
    ".pyx",
    ".pxd",
    ".pxi",
    ".c",
    ".h",
    ".cpp",
    ".rst",
    ".md",
    ".toml",
    ".cfg",
    ".ini",
    ".txt",
    ".yml",
    ".yaml",
    ".json",
    ".in",
    ".mako",
    ".typed",
}
MAX_FILE_BYTES = 2_000_000


@dataclass(frozen=True)
class FileCandidate:
    path: str
    text: str


@dataclass(frozen=True)
class CommitCandidate:
    sha: str
    committed_at: datetime
    text: str


def source_allowed(path: str, payload: bytes) -> bool:
    if b"\0" in payload[:8192]:
        return False
    if len(payload) > MAX_FILE_BYTES:
        return False
    suffix = ""
    if "." in path.rsplit("/", 1)[-1]:
        suffix = "." + path.rsplit(".", 1)[-1].lower()
    return suffix in SOURCE_SUFFIXES


def fit_text(text: str, budget: int) -> tuple[str, int, bool]:
    if budget <= 0:
        return "", 0, bool(text)
    tokens = count_tokens(text)
    if tokens <= budget:
        return text, tokens, False
    lo = 0
    hi = len(text)
    best = ""
    best_tokens = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        if mid == 0:
            lo = 1
            continue
        piece = text[:mid]
        piece_tokens = count_tokens(piece)
        if piece_tokens <= budget:
            best = piece
            best_tokens = piece_tokens
            lo = mid + 1
        else:
            hi = mid - 1
    return best, best_tokens, True


def render_issue(issue: IssueRecord, cutoff: datetime) -> str | None:
    if issue.created_at >= cutoff:
        return None
    lines = [
        f"issue #{issue.number}",
        f"Date: {issue.created_at.isoformat()}",
        issue.title,
        "",
        issue.body,
    ]
    for comment in issue.comments:
        if comment.created_at >= cutoff:
            continue
        lines.extend(["", f"comment {comment.created_at.isoformat()}", comment.body])
    return "\n".join(lines).strip() + "\n"


def _file_rank(path: str, touched: set[str], neighbors: set[str]) -> tuple[int, str]:
    if path in touched:
        return (0, path)
    if path in neighbors:
        return (1, path)
    top = path.split("/", 1)[0]
    if any(item.split("/", 1)[0] == top for item in touched):
        return (2, path)
    return (3, path)


def allocate(
    *,
    files: list[FileCandidate],
    commits: list[CommitCandidate],
    issues: list[IssueRecord],
    diff: str,
    cutoff: datetime,
    budget: int = CONTENT_BUDGET,
    window: int = WINDOW_TOKENS,
) -> tuple[tuple[Blob, ...], TokenReport]:
    if budget < 0:
        raise ValueError("budget must be >= 0")
    blobs: list[Blob] = []
    remaining = budget
    file_map = {item.path: item.text for item in files}
    touched = set(touched_paths(diff))
    neighbors = neighbor_paths(file_map, touched & set(file_map))

    diff_text, diff_tokens, diff_truncated = fit_text(diff, remaining)
    if diff_text or diff:
        blobs.append(
            Blob(BlobKind.DIFF, "pr.diff", diff_text, diff_tokens, diff_truncated, None)
        )
        remaining -= diff_tokens

    ordered = sorted(files, key=lambda item: _file_rank(item.path, touched, neighbors))
    files_included = 0
    files_omitted = 0
    files_truncated = 0
    source_tokens = 0
    for item in ordered:
        if remaining <= 0:
            files_omitted += 1
            continue
        text, tokens, truncated = fit_text(item.text, remaining)
        if tokens <= 0:
            files_omitted += 1
            continue
        blobs.append(Blob(BlobKind.FILE, item.path, text, tokens, truncated, None))
        remaining -= tokens
        source_tokens += tokens
        files_included += 1
        if truncated:
            files_truncated += 1

    commit_tokens = 0
    commits_included = 0
    commits_omitted = 0
    for commit in sorted(commits, key=lambda item: item.committed_at, reverse=True):
        if commit.committed_at >= cutoff:
            commits_omitted += 1
            continue
        if remaining <= 0:
            commits_omitted += 1
            continue
        text, tokens, truncated = fit_text(commit.text, remaining)
        if tokens <= 0:
            commits_omitted += 1
            continue
        blobs.append(
            Blob(
                BlobKind.COMMIT,
                commit.sha,
                text,
                tokens,
                truncated,
                commit.committed_at,
            )
        )
        remaining -= tokens
        commit_tokens += tokens
        commits_included += 1

    banded = sorted(
        issues,
        key=lambda issue: (
            0
            if any(
                path in f"{issue.title}\n{issue.body}" or path.rsplit("/", 1)[-1] in f"{issue.title}\n{issue.body}"
                for path in touched
            )
            else 1,
            -issue.created_at.timestamp(),
        ),
    )
    issue_tokens = 0
    issues_included = 0
    issues_omitted = 0
    for issue in banded:
        rendered = render_issue(issue, cutoff)
        if rendered is None:
            issues_omitted += 1
            continue
        if remaining <= 0:
            issues_omitted += 1
            continue
        text, tokens, truncated = fit_text(rendered, remaining)
        if tokens <= 0:
            issues_omitted += 1
            continue
        blobs.append(
            Blob(BlobKind.ISSUE, str(issue.number), text, tokens, truncated, issue.created_at)
        )
        remaining -= tokens
        issue_tokens += tokens
        issues_included += 1

    report = TokenReport(
        source=source_tokens,
        commits=commit_tokens,
        issues=issue_tokens,
        diff=diff_tokens,
        total=source_tokens + commit_tokens + issue_tokens + diff_tokens,
        budget=budget,
        window=window,
        files_included=files_included,
        files_omitted=files_omitted,
        files_truncated=files_truncated,
        commits_included=commits_included,
        commits_omitted=commits_omitted,
        issues_included=issues_included,
        issues_omitted=issues_omitted,
    )
    return tuple(blobs), report

