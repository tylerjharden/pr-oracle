import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "cached" / "live"
MATCH_AT = 0.5


def _load(name: str):
    return json.loads((LIVE / name).read_text())


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_published_cache_is_the_live_savant_run():
    published = json.loads((ROOT / "cached" / "published.json").read_text())
    assert published["provenance"] == "savant-1.4"
    assert published["model"] == "subq-savant-1.4"
    assert published["summary"] == "cached/live/summary.json"
    assert published["dataset"] == "cached/live/dataset.json"
    assert published["results"] == "cached/live/benchmark_results.json"
    assert published["manifest"] == "cached/live/context_packs_manifest.json"
    assert published["judgments"] == "cached/live/failure_mode_judgments.json"
    assert "will_regress" in published["note"]
    assert "authored" not in published["note"]


def test_live_rows_match_the_summary_counts():
    summary = _load("summary.json")
    results = _load("benchmark_results.json")
    dataset = _load("dataset.json")
    manifest = _load("context_packs_manifest.json")
    judgments = _load("failure_mode_judgments.json")

    assert summary["model"] == results["model"] == "subq-savant-1.4"
    assert summary["temperature"] == results["temperature"] == 1
    assert summary["repo"] == "aio-libs/aiohttp"
    assert summary["cases"] == 12
    assert summary["reverted"] == 8
    assert summary["controls"] == 4

    rows = results["rows"]
    assert len(rows) == 36
    assert {row["mode"] for row in rows} == {"diff_only", "rag_top_k", "full_context"}
    assert all(row["ok"] for row in rows)
    assert len({row["pr"] for row in rows}) == 12
    assert {item["pr_number"] for item in dataset} == {row["pr"] for row in rows}
    assert {item["pr_number"] for item in manifest} == {row["pr"] for row in rows}

    reverted = {item["pr_number"] for item in dataset if item["is_reverted"]}
    controls = {item["pr_number"] for item in dataset if not item["is_reverted"]}
    assert len(reverted) == 8
    assert len(controls) == 4

    expected = {
        "diff_only": {"flagged": 4, "matches": 1, "caught": 1, "file_hits": 8, "prompt_tokens": 59787},
        "rag_top_k": {"flagged": 3, "matches": 1, "caught": 1, "file_hits": 8, "prompt_tokens": 165102},
        "full_context": {"flagged": 2, "matches": 2, "caught": 1, "file_hits": 7, "prompt_tokens": 22207699},
    }
    for mode, want in expected.items():
        mode_rows = [row for row in rows if row["mode"] == mode]
        rev = [row for row in mode_rows if row["is_reverted"]]
        ctl = [row for row in mode_rows if not row["is_reverted"]]
        flagged = [row for row in rev if row["flag"]]
        matches = [row for row in rev if row["failure_mode_match"] >= MATCH_AT]
        caught = [row for row in flagged if row["failure_mode_match"] >= MATCH_AT]
        file_hits = [row for row in rev if row["file_hit"] is True]
        assert len(flagged) == want["flagged"]
        assert len(matches) == want["matches"]
        assert len(caught) == want["caught"]
        assert len(file_hits) == want["file_hits"]
        assert sum(row["prompt_tokens"] for row in mode_rows) == want["prompt_tokens"]
        assert not any(row["flag"] for row in ctl)
        published_row = next(item for item in summary["scoreboard"] if item["mode"] == mode)
        assert published_row["reverted_flagged"] == want["flagged"]
        assert published_row["control_flagged"] == 0
        assert published_row["false_positive_rate"] == 0.0
        assert published_row["failure_mode_match_rate_reverted"] == want["matches"] / 8
        assert published_row["caught_with_correct_root_cause"] == want["caught"]
        assert published_row["prompt_tokens_total"] == want["prompt_tokens"]

    by_key = {(row["pr"], row["mode"]): row for row in rows}
    assert set(judgments) == {f"{pr}_{mode}" for pr in reverted for mode in expected}
    for pr in reverted:
        for mode in expected:
            key = f"{pr}_{mode}"
            assert judgments[key] == by_key[(pr, mode)]["failure_mode_match"]
            assert judgments[key] == next(
                item[mode]["failure_mode_match"] for item in summary["per_case"] if item["pr"] == pr
            )


def test_live_manifest_dates_are_before_merge():
    dataset = {item["pr_number"]: item for item in _load("dataset.json")}
    for pack in _load("context_packs_manifest.json"):
        pr = pack["pr_number"]
        merged = _parse(pack["merged_at"])
        assert pack["leakage_check"] == "PASS"
        assert _parse(pack["max_commit_date"]) < merged
        assert _parse(pack["max_issue_created"]) < merged
        assert _parse(pack["tree_commit_date"]) < merged
        assert pack["base_sha"] == dataset[pr]["base_sha"]
        assert pack["merged_at"] == dataset[pr]["merged_at"]
        parts = pack["tokens_source"] + pack["tokens_commits"] + pack["tokens_issues"]
        assert parts <= pack["tokens_pack_total"] <= 4_000_000


def test_standout_cases_are_the_recorded_calls():
    results = _load("benchmark_results.json")
    summary = _load("summary.json")
    rows = {(row["pr"], row["mode"]): row for row in results["rows"]}

    full = rows[(5793, "full_context")]
    diff = rows[(5793, "diff_only")]
    rag = rows[(5793, "rag_top_k")]
    assert full["flag"] is True and full["confidence"] == 0.82
    assert diff["flag"] is False and diff["confidence"] == 0.12
    assert rag["flag"] is False and rag["confidence"] == 0.08
    assert "ClientWSTimeout" in full["predicted_failure_mode"]
    assert "ClientTimeout" in full["predicted_failure_mode"]
    assert "TimeoutHandle" in full["predicted_failure_mode"]
    catch = summary["killer_catches_full_context_only"]
    assert [item["pr"] for item in catch] == [5793]
    assert catch[0]["full_context_call"] == full["predicted_failure_mode"]
    assert "35 min" in catch[0]["ground_truth"]

    partial = rows[(9911, "full_context")]
    assert partial["flag"] is False
    assert partial["confidence"] == 0.2
    assert partial["failure_mode_match"] >= MATCH_AT
    assert "allowed_methods" in partial["predicted_failure_mode"]
    assert rows[(9911, "diff_only")]["flag"] is True
    assert rows[(9911, "rag_top_k")]["flag"] is True

    notes = "\n".join(summary["notes"])
    assert "will_regress" in notes
    assert "confidence in its verdict" in notes
    assert "5M concurrent-input-token cap" in notes
    assert "10003/10464/10569/5793" in notes
    prompts = [row["prompt_tokens"] for row in results["rows"] if row["mode"] == "full_context"]
    assert sum(prompts) == 22_207_699
    assert max(prompts) == 3_004_209
