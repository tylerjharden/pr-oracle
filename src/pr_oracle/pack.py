from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path

from pr_oracle.allocate import (
    MAX_FILE_BYTES,
    CommitCandidate,
    FileCandidate,
    allocate,
    source_allowed,
)
from pr_oracle.clock import parse_timestamp
from pr_oracle.model import BlobKind, ContextPack, IssueRecord, LeakError
from pr_oracle.tokens import CONTENT_BUDGET, count_tokens


def pack_repo(
    repo: Path,
    base_sha: str,
    cutoff: datetime,
    diff: str,
    issues: list[IssueRecord],
    *,
    budget: int = CONTENT_BUDGET,
    repo_name: str | None = None,
) -> ContextPack:
    root = Path(repo)
    resolved = _git(root, "rev-parse", "--verify", f"{base_sha}^{{commit}}").decode().strip()
    files = _read_files(root, resolved)
    commits = _read_commits(root, resolved)
    blobs, report = allocate(
        files=files,
        commits=commits,
        issues=issues,
        diff=diff,
        cutoff=cutoff,
        budget=budget,
    )
    packed = ContextPack(
        repo=repo_name or root.name,
        base_sha=resolved,
        cutoff=cutoff,
        blobs=blobs,
        report=report,
    )
    guard_pack(packed)
    return packed


def guard_pack(pack: ContextPack) -> None:
    total = 0
    for blob in pack.blobs:
        if count_tokens(blob.text) != blob.tokens:
            raise LeakError(f"token count mismatch for {blob.kind.value}:{blob.key}")
        if blob.kind in {BlobKind.COMMIT, BlobKind.ISSUE}:
            if blob.source_date is None or blob.source_date >= pack.cutoff:
                raise LeakError(
                    f"{blob.kind.value} {blob.key} is not strictly before the cutoff"
                )
        total += blob.tokens
    if total > pack.report.budget:
        raise LeakError("pack exceeds its token budget")
    if total != pack.report.total:
        raise LeakError("token report does not match the pack")


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(message or f"git {' '.join(args)} failed")
    return result.stdout


def _read_commits(repo: Path, sha: str) -> list[CommitCandidate]:
    raw = _git(repo, "log", "-z", sha, "--format=%H%x1f%cI%x1f%B")
    commits: list[CommitCandidate] = []
    for chunk in raw.split(b"\0"):
        if not chunk.strip():
            continue
        text = chunk.decode("utf-8", errors="replace")
        sha_text, date_text, body = text.split("\x1f", 2)
        committed_at = parse_timestamp(date_text.strip())
        rendered = f"commit {sha_text}\nDate: {date_text.strip()}\n\n{body}".strip() + "\n"
        commits.append(CommitCandidate(sha_text, committed_at, rendered))
    return commits


def _read_files(repo: Path, sha: str) -> list[FileCandidate]:
    listing = _git(repo, "ls-tree", "-r", "-l", "-z", "--full-tree", sha)
    entries: list[tuple[str, str]] = []
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, path_bytes = entry.split(b"\t", 1)
        parts = meta.split()
        if len(parts) < 4 or parts[1] != b"blob":
            continue
        try:
            size = int(parts[3])
        except ValueError:
            continue
        blob_sha = parts[2].decode()
        path = path_bytes.decode("utf-8", errors="replace")
        if size > MAX_FILE_BYTES:
            continue
        entries.append((path, blob_sha))
    if not entries:
        return []
    spec = "".join(f"{blob}\n" for _, blob in entries).encode()
    raw = _git(repo, "cat-file", "--batch", stdin=spec)
    payloads = _parse_batch(raw, len(entries))
    files: list[FileCandidate] = []
    for (path, _), payload in zip(entries, payloads):
        if payload is None or not source_allowed(path, payload):
            continue
        files.append(FileCandidate(path, payload.decode("utf-8", errors="replace")))
    return files


def _parse_batch(raw: bytes, count: int) -> list[bytes | None]:
    payloads: list[bytes | None] = []
    pos = 0
    for _ in range(count):
        end = raw.find(b"\n", pos)
        if end < 0:
            raise RuntimeError("truncated git cat-file header")
        header = raw[pos:end]
        pos = end + 1
        if header.endswith(b" missing"):
            payloads.append(None)
            continue
        size = int(header.split()[-1])
        payload = raw[pos : pos + size]
        if len(payload) != size:
            raise RuntimeError("truncated git cat-file payload")
        payloads.append(payload)
        pos += size + 1
    return payloads
