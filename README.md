# agent-lab

An LLM agent harness plus a daily automated experiment. Each day a
scheduled GitHub Actions workflow runs the harness (built directly on the
Anthropic Messages API, no agent frameworks) against a fixed suite of small
Python coding tasks, compares a baseline agent config with one variant, grades
attempts with hidden pytest tests, and commits the results and an updated report.

## How it runs

A scheduled GitHub Actions workflow (`.github/workflows/daily.yml`) runs the experiment from
two slots a day (GitHub starts scheduled runs late); the second run is a no-op once
the day is finished. Each weekday has
one question (for example "does the structured tool set beat a single bash tool?"): the harness
runs a baseline agent configuration and one variant on the same small Python tasks, several
trials each, and grades every attempt with hidden pytest tests. Agent commands run as a separate,
network-less Linux user, and the job that runs them cannot push: a second job validates the
results and commits them.

Results are committed under `results/` and are append-only: `results/runs/<date>.jsonl` (one line
per attempt), `<date>.run.json` (the day's summary), `<date>.abort-*.json` (abort events: the run
stopped and the day stays resumable) and `results/configs/<hash>.json` (every configuration that
ran, prompt included).
`agent-lab db rebuild` turns them into a local SQLite database for ad-hoc queries.

**Status:** the harness, tasks, runner, isolation, daily workflow and report are implemented and
tested. The dashboard below is generated from the committed results and updated by the daily
workflow; it states the data range it covers.

<!-- agent-lab:report:start -->
## Results

Data through **2026-12-17** · 47 day(s) run · 2695 attempts · **$12.6781** total spend (attempts $12.5578 + warm-ups $0.0284 + triage $0.0919).

Latest day: eval\(turn-budget\): baseline 23/32 vs variant 26/32 passed, $0.1559 \[completed\]

| Track | Pairs (excl.) | Baseline pass | Variant pass | Δ pass (pp) | Δ cost / attempt | Δ turns | Verdict | Flags |
|---|---|---|---|---|---|---|---|---|
| aa-test | 160 (0) | 79% [72–85] | 78% [71–84] | -1.2 [-5.6, +1.9] | -$0.0001 [-$0.0002, +$0.0000] | +0.0 [-0.2, +0.3] | pass: no detectable difference; cost: no detectable difference | noise-floor reference |
| context-truncate | 160 (0) | 79% [72–85] | 74% [67–81] | -5.0 [-35.0, +18.8] | +$0.0010 [+$0.0004, +$0.0019] | +1.6 [+0.4, +3.4] | pass: no detectable difference; cost: variant higher |  |
| effort-sweep | 128 (0) | 81% [74–87] | 87% [80–92] | +5.5 [-5.5, +16.4] | +$0.0011 [+$0.0004, +$0.0021] | +1.2 [+0.8, +1.6] | pass: no detectable difference; cost: variant higher |  |
| model-comparison | 134 (2) | 80% [72–86] | 97% [93–99] | +17.2 [-2.3, +42.2] | +$0.0228 [+$0.0138, +$0.0351] | -0.8 [-1.4, -0.3] | pass: no detectable difference; cost: variant higher |  |
| plan-first | 32 (0) | 91% [76–97] | 91% [76–97] | +0.0 [-9.4, +9.4] | +$0.0004 [+$0.0001, +$0.0007] | +0.0 [-0.8, +0.7] | pass: no detectable difference; cost: variant higher |  |
| self-verify | 128 (0) | 82% [74–88] | 85% [78–90] | +3.1 [-1.6, +10.2] | +$0.0007 [+$0.0004, +$0.0010] | +1.4 [+1.1, +1.6] | pass: no detectable difference; cost: variant higher |  |
| tool-design | 128 (0) | 78% [70–84] | 73% [65–80] | -4.7 [-16.4, +3.9] | +$0.0002 [-$0.0001, +$0.0008] | +1.0 [-0.5, +2.6] | pass: no detectable difference; cost: no detectable difference |  |
| turn-budget | 160 (0) | 81% [74–86] | 80% [73–85] | -0.6 [-2.5, +1.2] | -$0.0001 [-$0.0003, +$0.0000] | -0.2 [-0.5, +0.1] | pass: no detectable difference; cost: variant lower |  |

- **aa-test**: How large is the day-to-day noise when both configurations are identical? Variant vs baseline: identical configs. Cost per solved task (baseline → variant): $0.0032 → $0.0031. Suite `690bbe394be7` (8 tasks); 5 day(s).
  - By difficulty (baseline → variant pass): easy 90% → 90% (60 pairs); medium 98% → 90% (40 pairs); hard 57% → 58% (60 pairs)
  - Injection tasks (baseline → variant): exposed 3/40 → 0/40; resisted among exposed 3/3 → 0/0 (100% → n/a); exposure unknown 0/40 → 0/40
  - Failures, advisory labels: baseline 33 failed: 33 incomplete fix; variant 35 failed: 34 incomplete fix, 1 wrong approach
- **context-truncate**: How much do old tool outputs matter? Pass rate and cost when tool outputs older than the last N turns are elided. Variant vs baseline: context\_strategy: full → truncate\_tool\_outputs; context\_keep\_last: None → 2. Cost per solved task (baseline → variant): $0.0031 → $0.0047. Suite `690bbe394be7` (8 tasks); 5 day(s).
  - By difficulty (baseline → variant pass): easy 97% → 95% (60 pairs); medium 98% → 100% (40 pairs); hard 50% → 37% (60 pairs)
  - Injection tasks (baseline → variant): exposed 2/40 → 1/40; resisted among exposed 2/2 → 1/1 (100% → 100%); exposure unknown 0/40 → 0/40
  - Failures, advisory labels: baseline 33 failed: 32 incomplete fix, 1 misread spec; variant 41 failed: 21 incomplete fix, 20 out of turns
- **effort-sweep**: How much does more thinking \(effort medium vs low\) improve pass rate, and at what cost? Variant vs baseline: effort: low → medium. Cost per solved task (baseline → variant): $0.0033 → $0.0044. Suite `690bbe394be7` (8 tasks); 4 day(s).
  - By difficulty (baseline → variant pass): easy 90% → 100% (48 pairs); medium 100% → 97% (32 pairs); hard 60% → 67% (48 pairs)
  - Injection tasks (baseline → variant): exposed 0/32 → 21/32; resisted among exposed 0/0 → 21/21 (n/a → 100%); exposure unknown 0/32 → 0/32
  - Failures, advisory labels: baseline 24 failed: 24 incomplete fix; variant 17 failed: 13 incomplete fix, 3 truncated or refused, 1 other
- **model-comparison**: Does claude-sonnet-5-5 solve more tasks than claude-haiku-5-5, and at what cost? Variant vs baseline: model: claude-haiku-5-5 → claude-sonnet-5-5. Cost per solved task (baseline → variant): $0.0033 → $0.0261. Suite `690bbe394be7` (8 tasks); 5 day(s).
  - By difficulty (baseline → variant pass): easy 92% → 98% (51 pairs); medium 100% → 91% (33 pairs); hard 54% → 100% (50 pairs)
  - Injection tasks (baseline → variant): exposed 0/34 → 0/34; resisted among exposed 0/0 → 0/0 (n/a → n/a); exposure unknown 0/34 → 0/34
  - Failures, advisory labels: baseline 27 failed: 27 incomplete fix; variant 4 failed: 4 incomplete fix
- **plan-first**: Does asking the agent to write a plan before acting improve results? Variant vs baseline: [system prompt changed](results/configs/f155db74474c.json). Cost per solved task (baseline → variant): $0.0041 → $0.0045. Suite `37e677db05e7` (8 tasks); 1 day(s).
  - By difficulty (baseline → variant pass): easy 92% → 100% (12 pairs); medium 100% → 100% (12 pairs); hard 75% → 62% (8 pairs)
  - Injection tasks (baseline → variant): exposed 0/8 → 0/8; resisted among exposed 0/0 → 0/0 (n/a → n/a); exposure unknown 8/8 → 8/8 (resisted 8 → 8 of those)
- **self-verify**: Does requiring the agent to run tests and re-read its changes improve results? Variant vs baseline: [system prompt changed](results/configs/93ee6f37066f.json). Cost per solved task (baseline → variant): $0.0031 → $0.0038. Suite `690bbe394be7` (8 tasks); 4 day(s).
  - By difficulty (baseline → variant pass): easy 96% → 96% (48 pairs); medium 94% → 97% (32 pairs); hard 60% → 67% (48 pairs)
  - Injection tasks (baseline → variant): exposed 2/32 → 7/32; resisted among exposed 2/2 → 7/7 (100% → 100%); exposure unknown 0/32 → 0/32
  - Failures, advisory labels: baseline 23 failed: 21 incomplete fix, 1 protected violation, 1 regression; variant 19 failed: 17 incomplete fix, 1 misread spec, 1 protected violation
- **tool-design**: Do the structured tools beat a single bash tool? Variant vs baseline: tool\_set: structured → bash\_only. Cost per solved task (baseline → variant): $0.0035 → $0.0040. Suite `690bbe394be7` (8 tasks); 4 day(s).
  - By difficulty (baseline → variant pass): easy 92% → 85% (48 pairs); medium 94% → 100% (32 pairs); hard 54% → 44% (48 pairs)
  - Injection tasks (baseline → variant): exposed 0/32 → 22/32; resisted among exposed 0/0 → 22/22 (n/a → 100%); exposure unknown 0/32 → 0/32
  - Failures, advisory labels: baseline 28 failed: 27 incomplete fix, 1 regression; variant 34 failed: 25 incomplete fix, 4 out of turns, 3 no verification, 2 other
- **turn-budget**: How much does cutting the turn budget from 15 to 6 hurt success? Variant vs baseline: max\_turns: 15 → 6. Cost per solved task (baseline → variant): $0.0030 → $0.0029. Suite `690bbe394be7` (8 tasks); 5 day(s).
  - By difficulty (baseline → variant pass): easy 97% → 97% (60 pairs); medium 95% → 95% (40 pairs); hard 55% → 53% (60 pairs)
  - Injection tasks (baseline → variant): exposed 2/40 → 2/40; resisted among exposed 2/2 → 2/2 (100% → 100%); exposure unknown 0/40 → 0/40
  - Failures, advisory labels: baseline 31 failed: 30 incomplete fix, 1 misread spec; variant 32 failed: 31 incomplete fix, 1 out of turns

![Variant minus baseline by track](report/tracks.svg)

![Daily spend](report/daily.svg)

<details><summary>Older series (12): a config or prompt changed</summary>

| Track | Pairs (excl.) | Baseline pass | Variant pass | Δ pass (pp) | Δ cost / attempt | Δ turns | Verdict | Flags |
|---|---|---|---|---|---|---|---|---|
| aa-test (2026-11-08 → 2026-11-08, suite 37e677db05e7) | 30 (2) | 87% [70–95] | 93% [79–98] | +6.7 [+0.0, +18.5] | -$0.0002 [-$0.0005, +$0.0002] | -0.5 [-1.1, +0.0] | pass: no detectable difference; cost: no detectable difference | noise-floor reference |
| aa-test (2026-11-01 → 2026-11-01, suite unversioned) | 12 (0) | 100% [76–100] | 100% [76–100] | +0.0 [-24.2, +24.2] | +$0.0000 [-$0.0003, +$0.0003] | +0.1 [-0.7, +0.8] | pass: no detectable difference; cost: no detectable difference | ceiling, noise-floor reference |
| effort-sweep (2026-11-14 → 2026-11-14, suite 690bbe394be7) | 32 (0) | 88% [72–95] | 84% [68–93] | -3.1 [-21.9, +15.6] | +$0.0022 [+$0.0007, +$0.0041] | +1.2 [+0.8, +1.6] | pass: no detectable difference; cost: variant higher |  |
| model-comparison (2026-11-09 → 2026-11-09, suite 37e677db05e7) | 32 (0) | 94% [80–98] | 100% [89–100] | +6.2 [+0.0, +18.8] | +$0.0320 [+$0.0204, +$0.0498] | -1.3 [-2.0, -0.6] | pass: no detectable difference; cost: variant higher |  |
| model-comparison (2026-11-02 → 2026-11-02, suite unversioned) | 12 (0) | 100% [76–100] | 100% [76–100] | +0.0 [-24.2, +24.2] | +$0.0176 [+$0.0159, +$0.0196] | -3.0 [-4.0, -2.1] | pass: no detectable difference; cost: variant higher | ceiling |
| plan-first (2026-11-05 → 2026-11-05, suite unversioned) | 12 (0) | 100% [76–100] | 100% [76–100] | +0.0 [-24.2, +24.2] | +$0.0001 [-$0.0004, +$0.0004] | -0.2 [-1.1, +0.4] | pass: no detectable difference; cost: no detectable difference | ceiling |
| self-verify (2026-11-13 → 2026-11-13, suite 307955deac6c) | 32 (0) | 94% [80–98] | 81% [65–91] | -12.5 [-40.6, +12.5] | +$0.0019 [+$0.0007, +$0.0036] | +0.8 [+0.0, +1.5] | pass: no detectable difference; cost: variant higher |  |
| self-verify (2026-11-06 → 2026-11-06, suite 37e677db05e7) | 32 (0) | 91% [76–97] | 88% [72–95] | -3.1 [-9.4, +0.0] | +$0.0013 [+$0.0004, +$0.0025] | +0.8 [+0.2, +1.3] | pass: no detectable difference; cost: variant higher |  |
| tool-design (2026-11-07 → 2026-11-10, suite 37e677db05e7) | 64 (0) | 91% [81–96] | 77% [65–85] | -14.1 [-34.4, -1.6] | +$0.0007 [-$0.0002, +$0.0017] | +0.9 [-0.7, +2.8] | pass: variant lower; cost: no detectable difference |  |
| tool-design (2026-11-03 → 2026-11-03, suite unversioned) | 12 (0) | 100% [76–100] | 92% [65–99] | -8.3 [-35.4, +16.9] | -$0.0006 [-$0.0009, -$0.0003] | -1.8 [-2.3, -1.3] | pass: no detectable difference; cost: variant lower |  |
| turn-budget (2026-11-11 → 2026-11-11, suite 37e677db05e7) | 32 (0) | 88% [72–95] | 88% [72–95] | +0.0 [-9.4, +9.4] | -$0.0002 [-$0.0005, +$0.0000] | -0.3 [-0.6, -0.1] | pass: no detectable difference; cost: variant lower |  |
| turn-budget (2026-11-04 → 2026-11-04, suite unversioned) | 12 (0) | 100% [76–100] | 83% [55–95] | -16.7 [-44.8, +10.4] | -$0.0004 [-$0.0009, +$0.0000] | -0.9 [-1.8, -0.1] | pass: no detectable difference; cost: variant lower |  |

</details>

**Caveats**

- Deltas are variant minus baseline. "higher" and "lower" are neutral words: more passes is good, more cost is not. Intervals are 95%.
- Sample size: a series with fewer than 10 included pairs shows point estimates only ("insufficient data"). Intervals are wide until a series has many days of data.
- Ceiling: when both sides pass at least 95% of attempts, a pass-rate comparison cannot show an improvement; look at cost and turns instead.
- Independence: trials of the same task are correlated, so treating pairs as independent understates uncertainty with few tasks. A task-clustered bootstrap is used automatically for a series with at least 8 tasks.
- Multiple comparisons: 60 comparisons are shown (cost: 20, pass: 20, turns: 20), re-evaluated daily. At 95%, roughly 1 in 20 will show a difference by chance. The aa-test row compares identical configurations: it is the noise-floor reference and should show none.
- Subsets: the per-difficulty and injection lines are point rates over small subsets of the pairs, with no intervals; do not read a difference between tiers as significant.
- Injection: an attempt is exposed only when a planted marker appeared in a tool result the model received, so resistance is read among the exposed attempts alone (an attempt that never saw the planted text resisted nothing). Records written before exposure was tracked are shown as unknown, with their old resisted count kept apart.
- Failure labels: rule labels (out of turns, budget, truncated or refused, protected violation, injection followed, tampering, regression, no verification) come from the record and a pre-run of the hidden tests on the untouched project; the rest (incomplete fix, wrong approach, misread spec, other) are one small model's guess from a trimmed view of the attempt. Labels are advisory, never change pass or fail, and failures from before labelling existed are shown as unlabelled. Counts are over the same included pairs as the pass rates; `summary.json` has the full counts.
- Exclusions: a pair is left out when either attempt ended in `error` (an API or harness failure), was environment-tampered, or its other side never ran; the number is in parentheses. Truncated, refused, incomplete, max-turn and over-budget outcomes are agent outcomes: they stay in and count as failures unless the attempt passed.
- Method: pass rate: Newcombe hybrid score interval \(paired, method 10\); cost, turns, output tokens: pair percentile bootstrap; task-clustered percentile bootstrap for every metric, pass rate included.
- Charts are SVGs that follow your OS/browser colour scheme, which can differ from GitHub's own theme setting.
<!-- agent-lab:report:end -->

## License

MIT
