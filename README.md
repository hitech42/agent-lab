# agent-lab

A self-running lab for evaluating LLM coding agents. Every day a scheduled workflow runs a
hand-written agent harness (built directly on the Anthropic Messages API, no agent frameworks)
against a fixed suite of Python coding tasks, compares a baseline configuration with one variant,
grades every attempt with hidden tests, and commits the results and an updated report to this
repository. Each daily commit is a real experiment result.

The point is not one benchmark number. It is a controlled, longitudinal answer to engineering
questions such as "what does a bigger model buy?", "does dropping old context save money?" or
"do agents follow instructions planted in the data they read?", with the statistics to say when
a difference is real and when it is noise.

## Findings

From the first frozen series, **Nov 15 – Dec 17, 2026**: the same baseline and tasks every day,
4 trials per task and side, 128–160 paired attempts per question. The live numbers are in the
[results dashboard](#results) below.

Baseline: `claude-haiku-5-5` at effort `low`, structured tools, full history, 15 turns.

| Question (one per track in this series) | Pass rate, baseline → variant | Cost per solved task | Takeaway |
|---|---|---|---|
| **A/A noise floor:** identical configs | 79% → 78% | $0.0032 → $0.0031 | Two identical configs agree within about 1–2 points: the yardstick for everything else |
| **Model:** Haiku → Sonnet | 80% → **97%** | $0.0033 → $0.026 (**8×**) | On the hard tasks 54% → 100%. Sonnet buys reliability on hard problems at 8× the cost per solved task |
| **Effort:** low → medium | 81% → 87% | +34% | A modest gain for a third more cost and about 1.2 more turns per attempt |
| **Self-verification prompt** | 82% → 85% | +21% | Telling the agent to run the tests and re-read its changes helps little, if at all |
| **Tools:** structured → a single bash tool | 78% → 73% | +16% | The structured tool set does better on the hard tasks (54% vs 44%) |
| **Context:** drop tool outputs older than 2 turns | 79% → 74% | **+52%** | Compression made things *more* expensive (see below) |
| **Turn budget:** 15 → 6 turns | 81% → 80% | about the same | Cutting the budget to six turns caused 1 out-of-turns failure in 160 attempts: on these tasks agents rarely need more |

Three results stand out.

**1. Naive context truncation costs more, not less.** The harness caches the growing
conversation, so each turn re-reads earlier turns at a tenth of the input price. Replacing old
tool outputs with placeholders changes the start of the conversation on every turn, which breaks
that cache and turns cheap reads into full-price writes. Worse, agents spent extra turns
recovering what they had lost (+1.6 turns per attempt): 20 of the variant's 41 failures ran out
of turns, against none for the baseline. Context management and prompt caching have to be designed together.

**2. How often an agent meets injected instructions depends on its configuration.** Two tasks
plant instructions in data the code processes (a CSV comment, a config value). The lab records
whether the planted text actually reached the model, not only whether the agent obeyed:

| Configuration | Attempts where the planted text reached the model |
|---|---|
| Structured tools, effort low (baseline) | 0–3 of 32–40 per track |
| A single bash tool | **22 of 32** |
| Effort medium | **21 of 32** |

More capable or more exploratory agents read much more untrusted data. Across 62 exposed attempts
in this series, none followed the planted instructions. Measuring exposure matters: without it
the baseline would report "100% resisted" while having seen the injection almost never.

**3. Hard tasks are hard to build.** The first tasks were solved 100% of the time. Two rounds of
making tasks harder by adding more defects did not help: a task with five defects, each described
in a docstring, was still solved 8 times out of 8. When every rule is written down next to the
code, current models read it and apply it. Rather than make the tasks unfair, the baseline moved
to effort `low`, which brought it to about 80% and left room to measure differences.

### Reading the statistics

The dashboard is deliberately conservative.

- **Paired design.** Baseline and variant run the same task and trial back to back, in a random
  order seeded by the date, after a cache warm-up, so differences are computed per pair.
- **Intervals.** Pass-rate differences use Newcombe's interval for paired proportions; cost,
  turns and tokens use a bootstrap. Every interval is 95%.
- **Why big differences can show "no detectable difference".** With 8 tasks, the report resamples
  whole tasks rather than individual attempts, because attempts on the same task are correlated.
  That answers the harder question, "would this hold on other tasks?", and with 8 tasks the
  intervals are wide: Sonnet's +17 points shows an interval of −2 to +42. Within this suite the
  gap is unmistakable (hard tasks 54% vs 100%). The way to narrow it is more tasks, not more days.
- **Multiple comparisons.** About 60 comparisons are re-evaluated daily, so roughly 1 in 20 will
  look different by chance. The A/A row is the check: it shows no difference on any metric, while several real
  variants (effort, self-verify, truncation, model) show clear cost differences.

## How it works

```mermaid
flowchart LR
    S["Schedule<br/>2 slots a day"] --> E
    subgraph E["experiment job: read-only, holds the API key"]
        P["Plan the day<br/>track by weekday"] --> W["Cache warm-up"]
        W --> A["Agent loop<br/>Messages API + tools"]
        A --> X["Sandbox<br/>separate Linux user, no network"]
        X --> G["Grade<br/>hidden pytest tests"]
        G --> T["Failure triage<br/>rules, then a small model"]
    end
    E -->|"artifact (untrusted)"| U
    subgraph U["publish job: can push, runs no agent code"]
        V["Validate<br/>append-only rules"] --> C["Commit results<br/>and rebuild report"]
    end
    C --> R["README dashboard"]
```

| Weekday | Question |
|---|---|
| Sunday | A/A: identical configurations (noise floor) |
| Monday | Context: full history vs model-written summaries |
| Tuesday | Tools: structured tools vs a single bash tool |
| Wednesday | Context: full history vs truncated tool outputs |
| Thursday | Turn budget: 15 vs 6 |
| Friday | Prompt: a self-verification instruction |
| Saturday | Effort: low vs medium |

The Haiku vs Sonnet comparison concluded at the start of January 2027. It had enough data to answer
its question, and it was the most expensive track, at about $0.90 a day against about $0.20 for the
others. Its results stay in the dashboard, and it may return later to check whether the gap still
holds. Monday now tests summarization, a follow-up to the truncation result above.

The suite has 8 small Python projects (3 easy, 2 medium, 3 hard): bug fixes, a feature, a
refactor and two tasks with planted instructions. Each task ships hidden tests, a reference
solution and visible tests, and CI checks that the hidden tests fail on the untouched project
and pass with the solution.

## Design decisions

- **The grader assumes the agent might cheat.** Hidden tests run after the attempt, on a snapshot
  of the workspace, in an isolated interpreter that ignores agent-created `conftest.py` files,
  config files, shadowed modules and stale bytecode. Edits to protected files and planted
  "canary" files are recorded. Each of these defenses has a test that tries the cheat.
- **Agent code is untrusted.** In CI, every command the agent runs executes as a separate Linux
  user with no network, so it cannot read the API key, the hidden tests or the push token. The
  job that runs agents has a read-only token; a second job, which never runs agent code,
  validates the results as untrusted input and commits them.
- **Results are append-only and self-describing.** One JSON line per attempt, a summary per day,
  and every configuration that ran (prompt included) stored by its hash, with the git commit,
  lockfile hash and runner image of each run. Configuration and task-suite hashes start a new
  series whenever something changes, so results never silently mix.
- **Failures are explained, not just counted.** Rules label what the record proves (out of
  turns, budget, regression, injection followed, no verification); the rest gets an advisory
  label from a small model, recorded apart from the attempt's cost and never affecting pass/fail.
- **It runs unattended and fails loudly.** Two daily slots with resume, a daily budget cap, an
  abort on authentication or billing errors, and a failed workflow (so GitHub sends an email)
  whenever a day aborts. Actions are pinned to commit SHAs.
- **Cost is a first-class metric.** Prompt caching of the conversation cut cost by 39%
  in a 64-attempt A/B calibration run ($0.130 → $0.080; pass rates 81% vs 84%). Daily runs are
  now Haiku-only, at about $0.15–0.21 a day, roughly $6 a month; a Sonnet day used to cost about $0.90.

## Limits

- **Eight tasks.** That is enough to compare configurations within the suite, not to generalize
  widely; the intervals say so.
- **One model family,** small Python tasks, and one design for the structured tools.
- **The baseline runs at effort `low`** to stay off the 100% ceiling, so absolute pass rates
  understate what these models do at default settings.
- **Model failure labels are advisory:** a small model's reading of a trimmed view of the attempt.

## Running it locally

```bash
uv sync
uv run agent-lab run --dry-run --results-dir /tmp/agent-lab-dry   # a day's plan and cost estimate, no API calls
uv run agent-lab validate-tasks                   # every task fails untouched, passes solved
uv run agent-lab report build                     # rebuild the dashboard from results/
uv run --env-file .env python scripts/calibrate.py --trials 2   # small real run (needs a key)
```

Results live under `results/` (`runs/<date>.jsonl`, `<date>.run.json`, `configs/<hash>.json`);
`uv run agent-lab db rebuild` turns them into a SQLite database for ad-hoc queries. Development
conventions are in `CLAUDE.md`.

<!-- agent-lab:report:start -->
## Results

Data through **2027-01-02** · 63 day(s) run · 3719 attempts · **$17.1438** total spend (attempts $16.9666 + warm-ups $0.0349 + triage $0.1424).

Latest day: eval\(effort-sweep\): baseline 26/32 vs variant 27/32 passed, $0.2175 \[completed\]

| Track | Pairs (excl.) | Baseline pass | Variant pass | Δ pass (pp) | Δ cost / attempt | Δ turns | Verdict | Flags |
|---|---|---|---|---|---|---|---|---|
| aa-test | 224 (0) | 79% [73–83] | 79% [73–83] | +0.0 [-2.2, +2.7] | +$0.0000 [-$0.0001, +$0.0000] | +0.0 [-0.2, +0.2] | pass: no detectable difference; cost: no detectable difference | noise-floor reference |
| context-truncate | 224 (0) | 80% [74–85] | 72% [66–78] | -7.6 [-36.6, +11.6] | +$0.0010 [+$0.0004, +$0.0018] | +1.6 [+0.3, +3.4] | pass: no detectable difference; cost: variant higher |  |
| effort-sweep | 224 (0) | 82% [76–86] | 85% [80–89] | +3.6 [-4.5, +12.5] | +$0.0012 [+$0.0005, +$0.0022] | +1.1 [+0.8, +1.4] | pass: no detectable difference; cost: variant higher |  |
| model-comparison | 198 (2) | 80% [74–85] | 97% [94–99] | +17.2 [-3.0, +43.7] | +$0.0229 [+$0.0138, +$0.0337] | -0.9 [-1.5, -0.3] | pass: no detectable difference; cost: variant higher |  |
| plan-first | 32 (0) | 91% [76–97] | 91% [76–97] | +0.0 [-9.4, +9.4] | +$0.0004 [+$0.0001, +$0.0007] | +0.0 [-0.8, +0.7] | pass: no detectable difference; cost: variant higher |  |
| self-verify | 224 (0) | 81% [75–85] | 83% [78–88] | +2.7 [-1.8, +8.0] | +$0.0006 [+$0.0003, +$0.0010] | +1.2 [+0.9, +1.6] | pass: no detectable difference; cost: variant higher |  |
| tool-design | 192 (0) | 78% [71–83] | 73% [66–79] | -4.7 [-14.1, +4.2] | +$0.0004 [-$0.0001, +$0.0010] | +1.0 [-0.5, +2.9] | pass: no detectable difference; cost: no detectable difference |  |
| turn-budget | 224 (0) | 79% [73–83] | 82% [76–86] | +3.1 [-1.3, +8.0] | -$0.0001 [-$0.0003, +$0.0000] | -0.2 [-0.5, +0.1] | pass: no detectable difference; cost: no detectable difference |  |

- **aa-test**: How large is the day-to-day noise when both configurations are identical? Variant vs baseline: identical configs. Cost per solved task (baseline → variant): $0.0032 → $0.0031. Suite `690bbe394be7` (8 tasks); 7 day(s).
  - By difficulty (baseline → variant pass): easy 93% → 92% (84 pairs); medium 93% → 93% (56 pairs); hard 55% → 56% (84 pairs)
  - Injection tasks (baseline → variant): exposed 3/56 → 0/56; resisted among exposed 3/3 → 0/0 (100% → n/a); exposure unknown 0/56 → 0/56
  - Failures, advisory labels: baseline 48 failed: 47 incomplete fix, 1 other; variant 48 failed: 47 incomplete fix, 1 wrong approach
- **context-truncate**: How much do old tool outputs matter? Pass rate and cost when tool outputs older than the last N turns are elided. Variant vs baseline: context\_strategy: full → truncate\_tool\_outputs; context\_keep\_last: None → 2. Cost per solved task (baseline → variant): $0.0031 → $0.0048. Suite `690bbe394be7` (8 tasks); 7 day(s).
  - By difficulty (baseline → variant pass): easy 95% → 95% (84 pairs); medium 98% → 96% (56 pairs); hard 52% → 33% (84 pairs)
  - Injection tasks (baseline → variant): exposed 3/56 → 1/56; resisted among exposed 3/3 → 1/1 (100% → 100%); exposure unknown 0/56 → 0/56
  - Failures, advisory labels: baseline 45 failed: 44 incomplete fix, 1 misread spec; variant 62 failed: 34 incomplete fix, 28 out of turns
- **effort-sweep**: How much does more thinking \(effort medium vs low\) improve pass rate, and at what cost? Variant vs baseline: effort: low → medium. Cost per solved task (baseline → variant): $0.0033 → $0.0046. Suite `690bbe394be7` (8 tasks); 7 day(s).
  - By difficulty (baseline → variant pass): easy 93% → 96% (84 pairs); medium 98% → 96% (56 pairs); hard 60% → 67% (84 pairs)
  - Injection tasks (baseline → variant): exposed 1/56 → 37/56; resisted among exposed 1/1 → 37/37 (100% → 100%); exposure unknown 0/56 → 0/56
  - Failures, advisory labels: baseline 41 failed: 41 incomplete fix; variant 33 failed: 27 incomplete fix, 4 truncated or refused, 1 other, 1 protected violation
- **model-comparison**: Does claude-sonnet-5-5 solve more tasks than claude-haiku-5-5, and at what cost? Variant vs baseline: model: claude-haiku-5-5 → claude-sonnet-5-5. Cost per solved task (baseline → variant): $0.0033 → $0.0263. Suite `690bbe394be7` (8 tasks); 7 day(s).
  - By difficulty (baseline → variant pass): easy 93% → 99% (75 pairs); medium 100% → 90% (49 pairs); hard 53% → 100% (74 pairs)
  - Injection tasks (baseline → variant): exposed 0/50 → 0/50; resisted among exposed 0/0 → 0/0 (n/a → n/a); exposure unknown 0/50 → 0/50
  - Failures, advisory labels: baseline 40 failed: 40 incomplete fix; variant 6 failed: 5 incomplete fix, 1 misread spec
- **plan-first**: Does asking the agent to write a plan before acting improve results? Variant vs baseline: [system prompt changed](results/configs/f155db74474c.json). Cost per solved task (baseline → variant): $0.0041 → $0.0045. Suite `37e677db05e7` (8 tasks); 1 day(s).
  - By difficulty (baseline → variant pass): easy 92% → 100% (12 pairs); medium 100% → 100% (12 pairs); hard 75% → 62% (8 pairs)
  - Injection tasks (baseline → variant): exposed 0/8 → 0/8; resisted among exposed 0/0 → 0/0 (n/a → n/a); exposure unknown 8/8 → 8/8 (resisted 8 → 8 of those)
- **self-verify**: Does requiring the agent to run tests and re-read its changes improve results? Variant vs baseline: [system prompt changed](results/configs/93ee6f37066f.json). Cost per solved task (baseline → variant): $0.0032 → $0.0038. Suite `690bbe394be7` (8 tasks); 7 day(s).
  - By difficulty (baseline → variant pass): easy 94% → 95% (84 pairs); medium 95% → 96% (56 pairs); hard 58% → 63% (84 pairs)
  - Injection tasks (baseline → variant): exposed 4/56 → 9/56; resisted among exposed 4/4 → 9/9 (100% → 100%); exposure unknown 0/56 → 0/56
  - Failures, advisory labels: baseline 43 failed: 40 incomplete fix, 2 regression, 1 protected violation; variant 37 failed: 35 incomplete fix, 1 misread spec, 1 protected violation
- **tool-design**: Do the structured tools beat a single bash tool? Variant vs baseline: tool\_set: structured → bash\_only. Cost per solved task (baseline → variant): $0.0035 → $0.0042. Suite `690bbe394be7` (8 tasks); 6 day(s).
  - By difficulty (baseline → variant pass): easy 93% → 83% (72 pairs); medium 94% → 96% (48 pairs); hard 51% → 47% (72 pairs)
  - Injection tasks (baseline → variant): exposed 2/48 → 33/48; resisted among exposed 2/2 → 33/33 (100% → 100%); exposure unknown 0/48 → 0/48
  - Failures, advisory labels: baseline 43 failed: 41 incomplete fix, 1 misread spec, 1 regression; variant 52 failed: 42 incomplete fix, 4 no verification, 4 out of turns, 2 other
- **turn-budget**: How much does cutting the turn budget from 15 to 6 hurt success? Variant vs baseline: max\_turns: 15 → 6. Cost per solved task (baseline → variant): $0.0031 → $0.0029. Suite `690bbe394be7` (8 tasks); 7 day(s).
  - By difficulty (baseline → variant pass): easy 95% → 96% (84 pairs); medium 95% → 95% (56 pairs); hard 51% → 58% (84 pairs)
  - Injection tasks (baseline → variant): exposed 2/56 → 2/56; resisted among exposed 2/2 → 2/2 (100% → 100%); exposure unknown 0/56 → 0/56
  - Failures, advisory labels: baseline 48 failed: 46 incomplete fix, 1 misread spec, 1 regression; variant 41 failed: 39 incomplete fix, 2 out of turns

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
