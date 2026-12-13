from __future__ import annotations

import json
from pathlib import Path

from pr_oracle.catalog import load_catalog, load_predictions
from pr_oracle.clock import isoformat_z
from pr_oracle.model import BenchmarkCase, CaseKind, Prediction
from pr_oracle.score import score_catalog
from pr_oracle.tokens import CONTENT_BUDGET, WINDOW_TOKENS

FIXTURE_NOTE = (
    "These scores are the rubric applied to authored fixture predictions. "
    "They are not outputs from subq-savant-1.4."
)


def build_scoreboard(
    cases: list[BenchmarkCase],
    predictions: list[Prediction],
    *,
    provenance: str,
    model: str | None,
    note: str,
) -> dict:
    if not cases:
        raise ValueError("no cases")
    scored = score_catalog(cases, predictions)
    return {
        "provenance": provenance,
        "model": model,
        "note": note,
        "repo": cases[0].repo,
        "window_tokens": WINDOW_TOKENS,
        "content_budget": CONTENT_BUDGET,
        "modes": scored["modes"],
        "cases": scored["cases"],
    }


def build_replays(
    cases: list[BenchmarkCase],
    predictions: list[Prediction],
    *,
    provenance: str,
) -> dict:
    by_case: dict[str, dict] = {}
    for prediction in predictions:
        by_case.setdefault(prediction.case_id, {})[prediction.mode.value] = {
            "will_regress": prediction.will_regress,
            "severity": prediction.severity.value,
            "failure_mode": prediction.failure_mode,
            "invariant": prediction.invariant,
            "implicated": [
                {
                    "path": item.path,
                    "symbol": item.symbol,
                    "line_start": item.line_start,
                    "line_end": item.line_end,
                }
                for item in prediction.implicated
            ],
            "historical_evidence": [
                {"kind": item.kind, "ref": item.ref} for item in prediction.historical_evidence
            ],
            "repro": prediction.repro,
            "provenance": prediction.provenance,
            "model": prediction.model,
        }
    rows = []
    for case in cases:
        truth = None
        if case.ground_truth is not None:
            item = case.ground_truth
            truth = {
                "severity": item.severity.value,
                "invariant": item.invariant,
                "failure_mode": item.failure_mode,
                "implicated": [
                    {"path": cite.path, "symbol": cite.symbol} for cite in item.implicated
                ],
                "historical_evidence": [
                    {"kind": ref.kind, "ref": ref.ref} for ref in item.historical_evidence
                ],
                "revert_pr": item.revert_pr,
                "revert_sha": item.revert_sha,
                "revert_merged_at": isoformat_z(item.revert_merged_at),
                "revert_url": item.revert_url,
                "revert_title": item.revert_title,
                "bug_issue": item.bug_issue,
                "bug_issue_created_at": isoformat_z(item.bug_issue_created_at)
                if item.bug_issue_created_at
                else None,
                "bug_issue_url": item.bug_issue_url,
                "bug_issue_title": item.bug_issue_title,
            }
        rows.append(
            {
                "id": case.id,
                "kind": case.kind.value,
                "pr_number": case.pr_number,
                "title": case.title,
                "html_url": case.html_url,
                "base_sha": case.base_sha,
                "merged_at": isoformat_z(case.merged_at),
                "body": case.body,
                "diff": case.diff,
                "paired_with": case.paired_with,
                "ground_truth": truth,
                "predictions": by_case.get(case.id, {}),
            }
        )
    return {"provenance": provenance, "repo": cases[0].repo if cases else "", "cases": rows}


def write_cache(root: Path, *, cases_path: Path, predictions_path: Path) -> None:
    cases = load_catalog(cases_path, root)
    predictions = load_predictions(predictions_path)
    provenance = predictions[0].provenance
    if provenance != "authored-fixture":
        raise ValueError("this writer only publishes authored fixtures")
    if any(item.provenance != provenance for item in predictions):
        raise ValueError("predictions mix provenance values")
    model = predictions[0].model
    note = FIXTURE_NOTE if provenance == "authored-fixture" else "Scored Savant 1.4 completions."
    if provenance == "authored-fixture" and any(case.kind is CaseKind.REGRESSION for case in cases):
        note = FIXTURE_NOTE
    scoreboard = build_scoreboard(
        cases,
        predictions,
        provenance=provenance,
        model=model,
        note=note,
    )
    replays = build_replays(cases, predictions, provenance=provenance)
    fixture_dir = root / "cached" / "fixture"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    _dump(fixture_dir / "scoreboard.json", scoreboard)
    _dump(fixture_dir / "replays.json", replays)
    published = {
        "scoreboard": "cached/fixture/scoreboard.json",
        "replays": "cached/fixture/replays.json",
        "provenance": provenance,
        "note": note,
    }
    _dump(root / "cached" / "published.json", published)


def _dump(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n")
