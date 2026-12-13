from __future__ import annotations

from pr_oracle.model import (
    BenchmarkCase,
    CaseKind,
    EvidenceRef,
    Mode,
    Prediction,
    Severity,
)


def score_catalog(
    cases: list[BenchmarkCase],
    predictions: list[Prediction],
) -> dict:
    by_key = {(item.case_id, item.mode): item for item in predictions}
    modes = {}
    case_rows = []
    for mode in Mode:
        rows = []
        for case in cases:
            prediction = by_key.get((case.id, mode))
            rows.append(score_case(case, prediction))
        modes[mode.value] = aggregate(rows)
        if not case_rows:
            case_rows = [{"id": row["id"], "kind": row["kind"], "by_mode": {}} for row in rows]
        for case_row, row in zip(case_rows, rows):
            case_row["by_mode"][mode.value] = {
                key: row[key]
                for key in (
                    "will_regress",
                    "path_recall",
                    "symbol_recall",
                    "term_recall",
                    "evidence_recall",
                    "severity_match",
                    "present",
                )
            }
    return {"modes": modes, "cases": case_rows}


def score_case(case: BenchmarkCase, prediction: Prediction | None) -> dict:
    truth = case.ground_truth
    expected_regress = case.kind is CaseKind.REGRESSION
    expected_severity = truth.severity if truth else Severity.NONE
    if prediction is None:
        return {
            "id": case.id,
            "kind": case.kind.value,
            "will_regress": False,
            "path_recall": 0.0 if expected_regress else None,
            "symbol_recall": 0.0 if expected_regress else None,
            "term_recall": 0.0 if expected_regress else None,
            "evidence_recall": 0.0 if truth and truth.historical_evidence else None,
            "severity_match": expected_severity is Severity.NONE,
            "present": False,
        }
    pred_paths = {item.path for item in prediction.implicated}
    pred_symbols = {item.symbol for item in prediction.implicated if item.symbol}
    text = f"{prediction.failure_mode}\n{prediction.invariant}"
    evidence_recall = None
    path_recall = None
    symbol_recall = None
    term_recall = None
    if truth is not None:
        path_recall = _recall(pred_paths, {item.path for item in truth.implicated})
        symbol_recall = _recall(pred_symbols, {item.symbol for item in truth.implicated if item.symbol})
        term_recall = _term_recall(text, truth.term_groups)
        if truth.historical_evidence:
            evidence_recall = _evidence_recall(prediction.historical_evidence, truth.historical_evidence)
    return {
        "id": case.id,
        "kind": case.kind.value,
        "will_regress": prediction.will_regress,
        "path_recall": path_recall,
        "symbol_recall": symbol_recall,
        "term_recall": term_recall,
        "evidence_recall": evidence_recall,
        "severity_match": prediction.severity is expected_severity,
        "present": True,
    }


def aggregate(rows: list[dict]) -> dict:
    regressions = [row for row in rows if row["kind"] == CaseKind.REGRESSION.value]
    controls = [row for row in rows if row["kind"] == CaseKind.CONTROL.value]
    return {
        "cases": len(rows),
        "regression_recall": _mean(1.0 if row["will_regress"] else 0.0 for row in regressions),
        "false_positive_rate": _mean(1.0 if row["will_regress"] else 0.0 for row in controls),
        "path_recall": _mean(row["path_recall"] for row in regressions),
        "symbol_recall": _mean(row["symbol_recall"] for row in regressions),
        "term_recall": _mean(row["term_recall"] for row in regressions),
        "evidence_recall": _mean(
            row["evidence_recall"] for row in regressions if row["evidence_recall"] is not None
        ),
        "severity_match": _mean(1.0 if row["severity_match"] else 0.0 for row in rows),
    }


def _recall(predicted: set[str], truth: set[str]) -> float:
    if not truth:
        return 1.0
    return len(predicted & truth) / len(truth)


def _term_recall(text: str, groups: tuple[tuple[str, ...], ...]) -> float:
    if not groups:
        return 1.0
    haystack = text.lower()
    hits = sum(1 for group in groups if any(term.lower() in haystack for term in group))
    return hits / len(groups)


def _evidence_recall(predicted: tuple[EvidenceRef, ...], truth: tuple[EvidenceRef, ...]) -> float:
    if not truth:
        return 1.0
    hits = 0
    for item in truth:
        if any(
            other.kind == item.kind and _ref_hit(other.ref, item.ref) for other in predicted
        ):
            hits += 1
    return hits / len(truth)


def _ref_hit(predicted: str, truth: str) -> bool:
    left = predicted.strip().lower()
    right = truth.strip().lower()
    if left == right:
        return True
    short, long = (left, right) if len(left) <= len(right) else (right, left)
    return len(short) >= 7 and long.startswith(short)


def _mean(values) -> float | None:
    numbers = [float(value) for value in values]
    if not numbers:
        return None
    return round(sum(numbers) / len(numbers), 6)
