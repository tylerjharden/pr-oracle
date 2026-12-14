# Held-out evaluation (locked prompt, locked threshold)

This is a second benchmark, built to fix two problems with the published 12-case run: possible temporal leakage, and a prompt and threshold chosen by looking at the same cases they were scored on.

## Design

- **No temporal leakage.** Each case is evaluated at the first parent of its merge commit. The context pack holds only source at that commit and commits that are ancestors of it. Pull request bodies are scrubbed of references created after the merge. All 40 cases pass the leakage checks recorded in `datasets/locked_test_40.json`.
- **Matched pairs.** Every reverted pull request is paired with a merged, never-reverted pull request from the same repository and period (seed 20261213).
- **Development and test are disjoint.** The prompt was iterated on a separate 12-case development set (6 reverted, 6 controls, 6 repositories). The 40-case test set (20 reverted, 20 controls, 13 repositories, 38 of 40 merged in 2025 or later) was not used until the prompt and threshold were locked.
- **One locked run.** The v4 prompt (`scripts/prompts_v4.py`, sha256 in `lock.json`) runs in two passes: up to three concrete failure hypotheses, then an evidence audit. The probability comes from a fixed mapping over the audit checklist, not from the model's own number. The threshold of 0.75 is the smallest p that kept control false positives at or below 1/6 on the development set. The test set was run once (n=1), and nothing was changed after seeing results. Each case gets up to two attempts when pass 1 returns no parseable JSON, as set in the lock; one case (vuejs/core#14632) needed the second attempt.
- **Context.** `source_commits` pack: up to 420K tokens of ancestor commit messages, then source to a 1.4M-token cap (touched files first). Pack hashes are in `datasets/packs_sc_locked_test_40.sha256`.
- **Model.** `subq-savant-1.4`, temperature 1, reasoning effort high. Mechanism match was judged by the same model at medium effort against the recorded revert reason (match at p ≥ 0.5).

## Results (locked test set, 40 cases, one run)

| Metric | Value | 95% CI (Clopper-Pearson) |
| --- | ---: | ---: |
| Recall at locked threshold 0.75 | 12/20 (60%) | 36.1%-80.9% |
| False positive rate at 0.75 | 5/20 (25%) | 8.7%-49.1% |
| Recall at p ≥ 0.5 | 17/20 (85%) | 62.1%-96.8% |
| False positive rate at p ≥ 0.5 | 15/20 (75%) | 50.9%-91.3% |
| Mechanism match, primary hypothesis | 12/20 (60%) | 36.1%-80.9% |
| Mechanism match, any of three hypotheses | 18/20 (90%) | |
| Flagged and mechanism matched | 7/20 | |
| AUC | 0.70 | |

Mean prompt size was 1,337,266 tokens for pass 1 and 3,674 for pass 2 (53.6M prompt tokens in total). Mean latency was 403 s per case (median 366 s, max 862 s).

What this does and does not show:

- The locked threshold did not transfer cleanly. It held control false positives to 0/6 on development but let 5/20 through on test. The intervals are wide at n=20 per class.
- The development set did not predict the test result. On development, v4 had AUC 0.44 and 0/6 recall at the locked threshold, worse than the v3 prompt (AUC 0.56). v4 was locked anyway, as planned, and is the only prompt run on test.
- The model usually finds the right mechanism among its hypotheses (18/20) more often than its score separates reverted from safe changes (AUC 0.70).
- A McNemar comparison with the published full-context run is not possible: the two runs share no cases.

## Files

- `datasets/locked_test_40.json`: the 40 cases with diffs, base commits, revert numbers, recorded reasons and leakage checks.
- `lock.json`: prompt hash, threshold, selection rule and no-answer rule.
- `r5/raw/`: one JSON per case with both passes, the audit, per-hypothesis p, the judge output, token usage and latency.
- `results.json`: the scored summary and per-case rows.
- `scripts/`: dataset rebuild, pack builder, runner, scorer and statistics. Set `OPTB_WORK` to a working directory and `SUBQ_API_KEY` in the environment to rerun.

## Record

The working directory was lost once partway through, on 2026-12-13. The raw outputs from the development runs (v2, v3, v4) and from the earlier context ablation were lost with it; only their scored summaries survive, and they are not included here as evidence. The test set was rebuilt with the same 20 reverted pull requests. Seven controls were pinned to their original choices and the rest were re-mined under the same rules, excluding the development set. The v4 prompt was rewritten byte-identical; its hash matches the lock. The test run reported here is the only complete run on this set.
