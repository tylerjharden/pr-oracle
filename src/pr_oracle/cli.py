from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from pr_oracle.catalog import load_catalog
from pr_oracle.clock import parse_timestamp
from pr_oracle.model import Blob, BlobKind, IssueComment, IssueRecord, Mode
from pr_oracle.pack import pack_repo
from pr_oracle.prompt import parse_prediction_json, render_messages
from pr_oracle.publish import write_cache
from pr_oracle.savant import complete
from pr_oracle.tokens import CONTENT_BUDGET


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pr-oracle")
    sub = parser.add_subparsers(dest="command", required=True)

    pack = sub.add_parser("pack", help="pack a repository at a base commit")
    pack.add_argument("--repo", type=Path, required=True)
    pack.add_argument("--base-sha", required=True)
    pack.add_argument("--cutoff", required=True)
    pack.add_argument("--diff", type=Path, required=True)
    pack.add_argument("--issues", type=Path)
    pack.add_argument("--budget", type=int)
    pack.add_argument("--out", type=Path, required=True)
    pack.add_argument("--summary", action="store_true")
    pack.set_defaults(func=cmd_pack)

    score = sub.add_parser("score", help="score predictions and write the fixture cache")
    score.add_argument("--root", type=Path, default=Path("."))
    score.add_argument("--cases", type=Path, default=Path("benchmark/cases/aiohttp.json"))
    score.add_argument("--predictions", type=Path, default=Path("benchmark/cases/authored_predictions.json"))
    score.set_defaults(func=cmd_score)

    prompt = sub.add_parser("prompt", help="print Savant messages for one packed mode")
    prompt.add_argument("--cases", type=Path, required=True)
    prompt.add_argument("--root", type=Path, default=Path("."))
    prompt.add_argument("--case", required=True)
    prompt.add_argument("--pack", type=Path, required=True)
    prompt.add_argument("--mode", required=True)
    prompt.set_defaults(func=cmd_prompt)

    run = sub.add_parser("run", help="send one prompt file to Savant")
    run.add_argument("--messages", type=Path, required=True)
    run.add_argument("--effort", default="high")
    run.set_defaults(func=cmd_run)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


def cmd_pack(args: argparse.Namespace) -> int:
    issues = []
    if args.issues is not None:
        for raw in json.loads(args.issues.read_text()):
            issues.append(
                IssueRecord(
                    number=int(raw["number"]),
                    title=raw["title"],
                    body=raw.get("body") or "",
                    created_at=parse_timestamp(raw["created_at"]),
                    comments=tuple(
                        IssueComment(parse_timestamp(item["created_at"]), item.get("body") or "")
                        for item in raw.get("comments", [])
                    ),
                )
            )
    cutoff = parse_timestamp(args.cutoff)
    if not isinstance(cutoff, datetime):
        raise ValueError("cutoff is invalid")
    packed = pack_repo(
        args.repo,
        args.base_sha,
        cutoff,
        args.diff.read_text(),
        issues,
        budget=args.budget if args.budget is not None else CONTENT_BUDGET,
    )
    payload = {
        "repo": packed.repo,
        "base_sha": packed.base_sha,
        "cutoff": packed.cutoff.isoformat(),
        "report": packed.report.__dict__,
        "blobs": [
            {
                "kind": blob.kind.value,
                "key": blob.key,
                "tokens": blob.tokens,
                "truncated": blob.truncated,
                "source_date": blob.source_date.isoformat() if blob.source_date else None,
                **({} if args.summary else {"text": blob.text}),
            }
            for blob in packed.blobs
        ],
    }
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(
        f"tokens={packed.report.total} source={packed.report.source} "
        f"commits={packed.report.commits} issues={packed.report.issues} diff={packed.report.diff}"
    )
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    write_cache(root, cases_path=args.cases, predictions_path=args.predictions)
    print(f"wrote {root / 'cached' / 'fixture' / 'scoreboard.json'}")
    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    cases = load_catalog(args.cases, args.root.resolve())
    case = next((item for item in cases if item.id == args.case), None)
    if case is None:
        raise ValueError(f"unknown case {args.case}")
    pack = json.loads(args.pack.read_text())
    blobs = tuple(
        Blob(
            kind=BlobKind(item["kind"]),
            key=item["key"],
            text=item.get("text") or "",
            tokens=int(item["tokens"]),
            truncated=bool(item["truncated"]),
            source_date=None,
        )
        for item in pack["blobs"]
    )
    messages = render_messages(case, blobs, Mode(args.mode))
    json.dump(messages, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    key = os.environ.get("SUBQ_API_KEY", "")
    if not key:
        raise ValueError("SUBQ_API_KEY is not set")
    messages = json.loads(args.messages.read_text())
    text = complete(messages, key, reasoning_effort=args.effort)
    payload = parse_prediction_json(text)
    json.dump(payload, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
