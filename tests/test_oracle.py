from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

import pytest
import tiktoken

from pr_oracle.catalog import load_catalog, load_predictions
from pr_oracle.clock import parse_timestamp
from pr_oracle.model import (
    Blob,
    BlobKind,
    ContextPack,
    IssueComment,
    IssueRecord,
    LeakError,
    Mode,
    TokenReport,
)
from pr_oracle.modes import select_mode
from pr_oracle.pack import guard_pack, pack_repo
from pr_oracle.prompt import render_messages
from pr_oracle.publish import build_scoreboard
from pr_oracle.savant import MODEL, SavantError, build_request, complete
from pr_oracle.score import score_catalog
from pr_oracle.tokens import CONTENT_BUDGET, ENCODING_NAME, WINDOW_TOKENS, count_tokens

ROOT = Path(__file__).resolve().parents[1]


def git(repo: Path, *args: str, env: dict | None = None) -> str:
    merged = os.environ.copy()
    merged.update(
        {
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        }
    )
    if env:
        merged.update(env)
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=merged,
        text=True,
    )
    return result.stdout.strip()


def commit(repo: Path, when: str, message: str, files: dict[str, str]) -> str:
    for name, content in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        git(repo, "add", "--", name)
    git(
        repo,
        "commit",
        "-m",
        message,
        env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
    )
    return git(repo, "rev-parse", "HEAD")


def init_repo(path: Path) -> Path:
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    return path


def test_token_counter_uses_o200k_base():
    assert ENCODING_NAME == "o200k_base"
    assert WINDOW_TOKENS == 4_000_000
    assert CONTENT_BUDGET == 3_500_000
    sample = "def _wrap_create_connection(sock):\n    sock.close()\n"
    assert count_tokens(sample) == len(tiktoken.get_encoding("o200k_base").encode(sample))
    assert count_tokens("") == 0


def test_pack_drops_commits_and_issues_at_or_after_the_cutoff(tmp_path: Path):
    repo = init_repo(tmp_path / "repo")
    commit(repo, "2020-01-01T00:00:00Z", "start", {"keep.py": "ALPHA\n"})
    future = commit(
        repo,
        "2022-01-01T00:00:00Z",
        "FUTURE_LEAK ancestor",
        {"note.py": "note\n"},
    )
    base = commit(
        repo,
        "2020-08-01T00:00:00Z",
        "base subject\n\nbody with \x1f MARKER_BODY",
        {"a.py": "BETA\n", "pic.png": "PNG_MARKER\n"},
    )
    git(repo, "checkout", "-q", "-b", "side", "HEAD~2")
    side_sha = commit(repo, "2020-02-01T00:00:00Z", "SIDE_LEAK", {"side.py": "SIDE_LEAK\n"})
    git(repo, "checkout", "-q", "main")
    later = commit(repo, "2021-01-01T00:00:00Z", "GAMMA_LEAK", {"a.py": "GAMMA_LEAK\n"})
    cutoff = parse_timestamp("2020-09-01T00:00:00Z")
    issues = [
        IssueRecord(
            7,
            "old",
            "OLD_ISSUE",
            parse_timestamp("2020-03-01T00:00:00Z"),
            (IssueComment(parse_timestamp("2020-12-01T00:00:00Z"), "COMMENT_LEAK"),),
        ),
        IssueRecord(
            99,
            "new",
            "POST_ISSUE",
            parse_timestamp("2020-10-01T00:00:00Z"),
            (),
        ),
    ]
    diff = "diff --git a/a.py b/a.py\n"
    packed = pack_repo(repo, base, cutoff, diff, issues, budget=20_000)
    text = "\n".join(blob.text for blob in packed.blobs)
    keys = {blob.key for blob in packed.blobs}
    assert "BETA" in text
    assert "MARKER_BODY" in text
    assert "OLD_ISSUE" in text
    assert "ALPHA" in text
    assert "GAMMA_LEAK" not in text
    assert "FUTURE_LEAK" not in text
    assert "SIDE_LEAK" not in text
    assert "POST_ISSUE" not in text
    assert "COMMENT_LEAK" not in text
    assert "PNG_MARKER" not in text
    assert future not in keys
    assert later not in keys
    assert side_sha not in keys
    assert "99" not in keys
    assert packed.report.total <= packed.report.budget
    file_blob = next(blob for blob in packed.blobs if blob.key == "a.py")
    assert file_blob.text == "BETA\n"


def test_pack_skips_gitlinks(tmp_path: Path):
    repo = init_repo(tmp_path / "links")
    commit(repo, "2020-01-01T00:00:00Z", "base", {"a.py": "KEEP_FILE\n"})
    head = git(repo, "rev-parse", "HEAD")
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor/lib")
    commit(repo, "2020-06-01T00:00:00Z", "link", {})
    base = git(repo, "rev-parse", "HEAD")
    packed = pack_repo(
        repo,
        base,
        parse_timestamp("2020-07-01T00:00:00Z"),
        "diff --git a/a.py b/a.py\n",
        [],
        budget=5_000,
    )
    assert "KEEP_FILE" in "\n".join(blob.text for blob in packed.blobs)
    assert "vendor/lib" not in {blob.key for blob in packed.blobs}


def test_pack_keeps_the_touched_file_when_the_budget_is_tight(tmp_path: Path):
    repo = init_repo(tmp_path / "tight")
    commit(
        repo,
        "2020-01-01T00:00:00Z",
        "files",
        {"a.py": "TOUCHED_FILE\n", "other.py": "OTHER_FILE\n" * 40},
    )
    base = git(repo, "rev-parse", "HEAD")
    diff = "diff --git a/a.py b/a.py\n"
    budget = count_tokens(diff) + count_tokens("TOUCHED_FILE\n")
    packed = pack_repo(
        repo,
        base,
        parse_timestamp("2020-02-01T00:00:00Z"),
        diff,
        [],
        budget=budget,
    )
    text = "\n".join(blob.text for blob in packed.blobs)
    assert "TOUCHED_FILE" in text
    assert "OTHER_FILE" not in text
    assert packed.report.total <= budget


def test_modes_keep_diff_only_to_touched_files_and_rag_can_leave_them(tmp_path: Path):
    repo = init_repo(tmp_path / "modes")
    commit(
        repo,
        "2020-01-01T00:00:00Z",
        "code",
        {
            "aiohttp/connector.py": "SelectorEventLoop socket close\n",
            "aiohttp/web.py": "unrelated poetry about clouds\n",
        },
    )
    base = git(repo, "rev-parse", "HEAD")
    diff = "diff --git a/aiohttp/web.py b/aiohttp/web.py\n+SelectorEventLoop socket close\n"
    packed = pack_repo(repo, base, parse_timestamp("2021-01-01T00:00:00Z"), diff, [], budget=20_000)
    diff_only = select_mode(packed, Mode.DIFF_ONLY)
    rag = select_mode(packed, Mode.RAG, k=1)
    full = select_mode(packed, Mode.FULL_CONTEXT)
    assert {blob.key for blob in diff_only if blob.kind == BlobKind.FILE} == {"aiohttp/web.py"}
    assert any(blob.key == "aiohttp/connector.py" for blob in rag)
    assert any(blob.key == "aiohttp/connector.py" for blob in full)
    assert len(full) == len(packed.blobs)


def test_guard_rejects_a_commit_that_is_not_before_the_cutoff():
    cutoff = datetime(2020, 1, 1, tzinfo=timezone.utc)
    blob = Blob(
        BlobKind.COMMIT,
        "abc",
        "commit abc\n",
        count_tokens("commit abc\n"),
        False,
        cutoff,
    )
    report = TokenReport(0, blob.tokens, 0, 0, blob.tokens, 100, WINDOW_TOKENS, 0, 0, 0, 1, 0, 0, 0)
    pack = ContextPack("demo", "a" * 40, cutoff, (blob,), report)
    with pytest.raises(LeakError):
        guard_pack(pack)


def test_score_separates_recall_from_a_wrong_file_and_counts_control_false_positives():
    cases = load_catalog(ROOT / "benchmark/cases/aiohttp.json", ROOT)
    predictions = load_predictions(ROOT / "benchmark/cases/authored_predictions.json")
    board = score_catalog(cases, predictions)
    full = board["modes"]["full_context"]
    diff_only = board["modes"]["diff_only"]
    rag = board["modes"]["rag"]
    assert full["regression_recall"] == 1
    assert full["false_positive_rate"] == 0
    assert full["path_recall"] == 1
    assert full["evidence_recall"] == 1
    assert diff_only["regression_recall"] < full["regression_recall"]
    assert diff_only["false_positive_rate"] > full["false_positive_rate"]
    assert rag["regression_recall"] > diff_only["regression_recall"]
    assert rag["path_recall"] < rag["regression_recall"]


def test_catalog_rejects_a_bug_issue_filed_before_the_merge(tmp_path: Path):
    raw = json.loads((ROOT / "benchmark/cases/aiohttp.json").read_text())
    raw["cases"] = [raw["cases"][0]]
    raw["cases"][0]["ground_truth"]["bug_issue_created_at"] = "2020-01-01T00:00:00Z"
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="bug issue"):
        load_catalog(path, ROOT)


def test_savant_request_fixes_temperature_and_keeps_reasoning_on():
    body = build_request([{"role": "user", "content": "ping"}])
    assert body["model"] == MODEL == "subq-savant-1.4"
    assert body["temperature"] == 1
    assert body["reasoning_effort"] == "high"
    with pytest.raises(ValueError):
        build_request([{"role": "user", "content": "ping"}], reasoning_effort="none")


def test_savant_error_does_not_echo_the_api_key():
    secret = "unit-test-token"

    def opener(request, timeout):
        raise HTTPError(
            "https://api.subq.ai/v1/chat/completions",
            401,
            "unauthorized",
            hdrs=None,
            fp=BytesIO(f"bad {secret}".encode()),
        )

    with pytest.raises(SavantError) as caught:
        complete([{"role": "user", "content": "ping"}], secret, opener=opener)
    assert secret not in str(caught.value)


def test_prompt_includes_the_cutoff_and_only_the_selected_blobs():
    cases = load_catalog(ROOT / "benchmark/cases/aiohttp.json", ROOT)
    case = cases[0]
    blobs = (
        Blob(BlobKind.DIFF, "pr.diff", "DIFF_MARKER", count_tokens("DIFF_MARKER"), False, None),
    )
    messages = render_messages(case, blobs, Mode.DIFF_ONLY)
    user = messages[1]["content"]
    assert case.merged_at.isoformat() in user
    assert "DIFF_MARKER" in user
    assert "POST_ISSUE" not in user
    assert "subq" not in messages[0]["content"].lower() or "JSON" in messages[0]["content"]


def test_fixture_cache_matches_the_scorer():
    cases = load_catalog(ROOT / "benchmark/cases/aiohttp.json", ROOT)
    predictions = load_predictions(ROOT / "benchmark/cases/authored_predictions.json")
    fresh = build_scoreboard(
        cases,
        predictions,
        provenance="authored-fixture",
        model=None,
        note="These scores are the rubric applied to authored fixture predictions. They are not outputs from subq-savant-1.4.",
    )
    committed = json.loads((ROOT / "cached/fixture/scoreboard.json").read_text())
    assert committed["provenance"] == "authored-fixture"
    assert committed["model"] is None
    assert "not outputs from subq-savant-1.4" in committed["note"]
    assert fresh["modes"] == committed["modes"]
    published = json.loads((ROOT / "cached/published.json").read_text())
    assert published["provenance"] == "savant-1.4"
    assert published["model"] == "subq-savant-1.4"
    assert published["summary"] == "cached/live/summary.json"


def test_aiohttp_pack_measurement_is_inside_the_window():
    payload = json.loads((ROOT / "cached/measurements/aiohttp-10464.json").read_text())
    report = payload["report"]
    assert payload["provenance"] == "local-pack"
    assert payload["encoding"] == "o200k_base"
    assert payload["base_sha"] == "e29d98945304051d884e60be2b251aab3b9a33e8"
    assert payload["issues_fetched"] == 126
    assert "not a Savant completion" in payload["note"]
    assert "blobs" not in payload
    assert report["source"] + report["commits"] + report["issues"] + report["diff"] == report["total"]
    assert report["total"] == report["budget"] == CONTENT_BUDGET
    assert report["window"] == WINDOW_TOKENS
    assert report["total"] <= report["window"]
    assert 2_500_000 <= report["total"] <= 3_500_000
    assert report["files_omitted"] == 0
    assert report["commits_omitted"] == 0
    assert report["issues"] > 0
    assert report["issues_omitted"] > 0
