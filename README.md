# PR Oracle

PR Oracle asks whether a pull request will be reverted. The question is answered from the repository at the parent commit, the commits before that commit, and issues opened before the merge. A diff-only review and a BM25 top-K retrieval see less of the same record.

The benchmark is [aio-libs/aiohttp](https://github.com/aio-libs/aiohttp). The model under test is SubQ Savant 1.4 (`subq-savant-1.4` at `https://api.subq.ai/v1`), which requires `temperature: 1` and keeps reasoning on. The context window is 4,000,000 tokens. The packer stops at 3,500,000 so a completion still fits.

```mermaid
flowchart LR
  repo["Git repo at base_sha"] --> pack["Packer"]
  issues["Issues before cutoff"] --> pack
  diff["Pull request diff"] --> pack
  pack --> full["Full context"]
  pack --> rag["BM25 top K"]
  diff --> only["Diff and touched files"]
  full --> score["Rubric"]
  rag --> score
  only --> score
  truth["Revert and post-merge issue"] --> score
```

## What is measured

Eight aiohttp pull requests. Four were reverted for a code regression. Four are controls in the same area with no later pull request whose title reverts that number, checked on 2026-12-13. A control can still regress later. That check is right-censored.

| Mode | Regression recall | False positive rate | Path recall | Symbol recall |
| --- | ---: | ---: | ---: | ---: |
| Diff only | 25.0% | 25.0% | 25.0% | 25.0% |
| RAG | 75.0% | 25.0% | 50.0% | 50.0% |
| Full context | 100% | 0% | 100% | 100% |

These rates are the rubric on authored fixture predictions in `cached/fixture/`. The model field is null. They are not outputs from `subq-savant-1.4`. A live run belongs in `cached/live/` with provenance `savant-1.4`. Point `cached/published.json` at it only after that run exists.

Recall counts a regression when `will_regress` is true. Path and symbol recall are exact matches against the ground-truth file and symbol. The false positive rate is the share of controls called a regression. Term recall is a lexical check on the failure text. It is not a calibrated probability.

## Pack measurement

One local pack of aiohttp at the parent of pull request 10464, `e29d98945304051d884e60be2b251aab3b9a33e8`, cutoff `2025-02-20T19:07:07Z`. Counted with tiktoken `o200k_base`.

| Bucket | Tokens |
| --- | ---: |
| Source, 300 files | 759,547 |
| Commits, 11,573 | 2,648,394 |
| Issues, 58 of a 126-issue sample | 90,916 |
| Diff | 1,143 |
| Total | 3,500,000 |

Every source file and every commit before the cutoff fit. The issue sample is the 100 issues created most recently before the cutoff, plus issues matching `connector`. 68 of those 126 did not fit. This is not the whole issue tracker. The 500,000 tokens between the content budget and the 4,000,000 window are left for the completion.

## Layout

The Python package is `pr_oracle`. `pr-oracle pack` is the packer. `benchmark/cases/` holds the aiohttp catalog, the diffs, and the authored predictions. `pr-oracle score` writes `cached/fixture/`.

The Next.js app reads that cache. It needs no API key. Live check on `/analyze` sends a GitHub API slice, not the full tree, and reads `SUBQ_API_KEY` from the request header only.

## Reproduce

```bash
pip install -e ".[dev]"
python -m pytest -q
python -m pr_oracle.cli score

npm ci
npm test
npm run build
npm start
```

Pack a checkout you already have. The cutoff must be the pull request's merge time. Commits and issues at that instant are excluded.

```bash
python -m pr_oracle.cli pack \
  --repo /path/to/aiohttp \
  --base-sha e29d98945304051d884e60be2b251aab3b9a33e8 \
  --cutoff 2025-02-20T19:07:07Z \
  --diff benchmark/cases/diffs/10464.diff \
  --issues /path/to/issues.json \
  --out /tmp/aiohttp-10464.json \
  --summary
```

`issues.json` is a list of `{number, title, body, created_at, comments}`. Comments at or after the cutoff are dropped.

Send one packed prompt with a key in the environment. The client posts to `https://api.subq.ai/v1/chat/completions` with model `subq-savant-1.4`, temperature `1`, and `reasoning_effort` `high`.

```bash
python -m pr_oracle.cli prompt \
  --cases benchmark/cases/aiohttp.json \
  --case aiohttp-10464 \
  --pack /tmp/aiohttp-10464.json \
  --mode full_context > /tmp/messages.json
SUBQ_API_KEY=... python -m pr_oracle.cli run --messages /tmp/messages.json
```

## Web

`/` is the scoreboard. `/replay` shows one candidate diff, the three predictions, and the revert after you reveal it. `/budget` draws the measured pack inside the 4,000,000 token window. `/analyze` is the live slice.

Vercel can build the app from the repository root. The cached pages do not call Savant.
