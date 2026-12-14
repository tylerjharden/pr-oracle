# PR Oracle

Live demo: https://pr-oracle.tylerjharden.dev

PR Oracle asks whether a pull request will be reverted. The question is answered from the repository at the parent commit, the commits before that commit, and issues opened before the merge. A diff-only review (the diff, title, and pull request body, nothing else) and a BM25 top-K retrieval see less of the same record.

The benchmark is [aio-libs/aiohttp](https://github.com/aio-libs/aiohttp). The model under test is SubQ Savant 1.4 (`subq-savant-1.4` at `https://api.subq.ai/v1`), which requires `temperature: 1` and keeps reasoning on. The context window is 4,000,000 tokens. The packer stops at 3,500,000 so a completion still fits.

```mermaid
flowchart LR
  repo["Git repo at base_sha"] --> pack["Packer"]
  issues["Issues before cutoff"] --> pack
  diff["Pull request diff"] --> pack
  pack --> full["Full context"]
  pack --> rag["BM25 top K"]
  diff --> only["Diff and PR body"]
  full --> score["Rubric"]
  rag --> score
  only --> score
  truth["Revert and post-merge issue"] --> score
```

## Published run

`cached/published.json` points at `cached/live/`. The run is `subq-savant-1.4` at temperature 1. Twelve aiohttp pull requests, eight later reverted and four controls, three modes (`diff_only`, `rag_top_k`, `full_context`), 36 completions, all parsed. Full-context prompts total 22,207,699 tokens. Mean full-context prompt size is 1,850,642 tokens. The largest pack is 2,879,807 tokens. The largest full-context prompt reported by the API is 3,004,209 tokens.

Recall is the share of reverted pull requests with `will_regress` true. A failure-mode match is a judge score of at least 0.5 against the recorded cause, whether or not the flag is true. Flagged and matched requires both. The false positive rate is the share of controls with `will_regress` true. The model often put confidence in its own verdict into `confidence`, including high confidence on a no, so the rates below do not use that field.

| Mode | Reverted flagged | Controls flagged | Failure-mode match | Flagged and matched |
| --- | ---: | ---: | ---: | ---: |
| Diff only | 4/8 (50%) | 0/4 | 1/8 | 1/8 |
| RAG top-20 | 3/8 (37.5%) | 0/4 | 1/8 | 1/8 |
| Full context | 2/8 (25%) | 0/4 | 2/8 | 1/8 |

File hit on the reverted pull requests was 8/8, 8/8, and 7/8. Full context missed the file on #517.

#5793 is the full-context-only flag. Full context set `will_regress` true at confidence 0.82. The failure text traces `ClientWSTimeout` through `ClientTimeout(total=...)` into `TimeoutHandle.start`, where the comparison with an int raises `TypeError`, and says the websocket calls that pass `ClientWSTimeout` fail before the handshake. Diff only (0.12) and RAG top-20 (0.08) both set `will_regress` false. The recorded cause is that the websocket tests broke within about 35 minutes of the merge.

#9911 is a partial catch. Full context described the stale `allowed_methods` set (judge match 0.978) and set `will_regress` false at confidence 0.20. Diff only and RAG top-20 both flagged it. That call used a 2,768,208 token prompt.

Four full-context calls (#10003, #10464, #10569, #5793) were retried one at a time with SSE streaming after HTTP 429 from a 5,000,000 concurrent input-token cap. The notes in `cached/live/summary.json` are the rest of the scoring record. Every pack manifest row has `leakage_check` PASS, and its newest commit and issue are before that pull request's merge time.

## Record notes

These correct or add to the description of the published run above.

- Diff only received the pull request title, body, and diff. It did not receive touched files. The `diff_only` mode in `src/pr_oracle/modes.py` (diff plus touched files) belongs to the offline fixture, not the live run.
- The live run used the harness in `benchmark/live_harness/` (`build_dataset.py`, `build_packs.py`, `run_bench.py`, `score.py`). Its system prompt is the one in `run_bench.py`, not `src/pr_oracle/prompt.py`. Requests set `temperature: 1` and sent no `reasoning_effort` or `max_tokens`, so the provider defaults applied.
- Every completion is in `cached/live/raw/` (36 files). The judge scores are in `cached/live/failure_mode_judgments.json`; the judge prompt itself was not kept.
- Prompt caching: #517 full context had 420,736 of 420,843 prompt tokens served from cache, and #5793 full context had 1,874,432 of 1,874,492. Their latencies are not cold-call latencies.

Exact 95% Clopper-Pearson intervals (8 reverted, 4 controls):

| Mode | Recall | 95% CI | False positives | 95% CI |
| --- | ---: | ---: | ---: | ---: |
| Diff only | 4/8 | 15.7%-84.3% | 0/4 | 0%-60.2% |
| RAG top-20 | 3/8 | 8.5%-75.5% | 0/4 | 0%-60.2% |
| Full context | 2/8 | 3.2%-65.1% | 0/4 | 0%-60.2% |

Exact McNemar tests on the eight reverted pull requests: diff only vs full context p = 0.625 (3 vs 1 discordant), diff only vs RAG p = 1.0, RAG vs full context p = 1.0. With twelve cases, none of the mode differences is significant.

## Held-out evaluation

A second benchmark in `benchmark/option_b/` addresses leakage and overfitting in the published run: cases are evaluated at the merge commit's first parent, the prompt and threshold were locked on a separate development set, and a 40-case test set (20 reverted, 20 matched controls, 13 repositories) was run once. At the locked threshold, recall was 12/20 (95% CI 36%-81%) with 5/20 false positives (9%-49%); AUC 0.70; the primary hypothesis matched the recorded revert reason in 12/20 cases and one of three hypotheses did in 18/20. The development set did not predict this well, and the write-up says how. See `benchmark/option_b/README.md`.

## Deploy

The live site runs as a Cloudflare Worker named `pr-oracle` on `pr-oracle.tylerjharden.dev`. `wrangler.jsonc` and `open-next.config.ts` describe it. `npm run cf:deploy` builds with OpenNext and deploys with Wrangler (it needs a Cloudflare API token in the environment).

## Fixtures and an earlier local pack

`cached/fixture/` is the offline rubric on authored predictions. The model field is null. `python -m pytest` checks that those rates still match the scorer. They are not the published table.

`cached/measurements/aiohttp-10464.json` is a separate local pack at parent `e29d98945304051d884e60be2b251aab3b9a33e8`, cutoff `2025-02-20T19:07:07Z`, counted with tiktoken `o200k_base`. It filled the 3,500,000 token content budget (759,547 source, 2,648,394 commits, 90,916 from a 126-issue sample, 1,143 diff). That parent SHA and that issue sample are not the published live pack. The live pack for #10464 is 2,840,035 tokens at base `0c4b1c74cd7bffb544dacb4a4d8793f80fd4ad32`.

## Layout

The Python package is `pr_oracle`. `pr-oracle pack` is the packer. `benchmark/cases/` holds the eight-case catalog used by the fixture scorer. `pr-oracle score` rewrites `cached/fixture/` and leaves `cached/published.json` on the live run.

The Next.js app reads `cached/live/`. It needs no API key for the scoreboard. Live check on `/analyze` sends a GitHub API slice, not the full tree, and reads `SUBQ_API_KEY` from the request header only.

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

`/` is the scoreboard for the live run and the held-out evaluation. `/replay` shows one candidate diff, the three completions, and the recorded cause after you reveal it. `/budget` draws each live pack inside the 4,000,000 token window. `/analyze` is the live slice.

Vercel can build the app from the repository root. The cached pages do not call Savant.
