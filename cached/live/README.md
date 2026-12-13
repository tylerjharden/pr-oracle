# Live Savant run

These files are the published `subq-savant-1.4` run for `aio-libs/aiohttp`. `cached/published.json` points here.

- `dataset.json` holds the twelve pull requests, diffs, and ground-truth reasons.
- `benchmark_results.json` holds the 36 completions.
- `summary.json` holds the scoreboard, per-case rates, and the notes on how the flag was scored.
- `context_packs_manifest.json` holds pack sizes and the leakage check.
- `failure_mode_judgments.json` holds the judge scores for the reverted pull requests.

`cached/fixture/` is the offline rubric check on authored predictions. It is not this run.
