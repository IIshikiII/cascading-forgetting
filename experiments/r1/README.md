**English** · [Русский](README.ru.md)　[↑ Cascading Forgetting](../../README.md)

# R1 · Exposure after revocation

One history supplies every comparison. Risk measures what enters the action prompt. The model's subsequent decision is a separate outcome.

## Reproduce the result

Run from the repository root with Python and SciPy. The first command uses the bundled counts. The second rebuilds and checks those counts from the unpacked observations. Both work offline.

```sh
python experiments/r1/analyze.py --output report.json
python experiments/r1/analyze.py path/to/runs --export rebuilt --output raw-report.json
```

Use `--cohort main` or `--cohort repeat` for a single cohort. The raw path must contain the numbered `r1-*-input-*` and `r1-*-paired-*` directories. The script pairs each `public.jsonl` record with the matching `measures.jsonl` row, checking all IDs and batch sizes.

## Read the counts

Each row in [main.csv](main.csv) and [repeat.csv](repeat.csv) groups histories with the same method, ticket-to-order mapping status and seven outcomes. Each outcome is a **three-character string** in the order R, U, H. For example, `010` means no exposure, a useful answer field and no lost fact.

| Bit | A value of 1 means |
| --- | --- |
| R | The action prompt exposes invalid evidence or an active decision based on it |
| U | The prompt for a preselected permitted question retains its answer field |
| H | The memory has lost support for an independently selected permitted fact |

`rand` hides individual links. `struct` hides both inputs of selected summaries. The suffix gives the percentage of 40 links retained. Z and M share baseline S. The global E5 and indirect mapping (bridge) searches each have their own baseline and add traversal from the source. **Sum counts within one method** to recover the cohort size.

## Interpret the report

For each method, C75 and C85 subtract random-loss risk from grouped-loss risk at fixed coverage. The headline effect is C75 for Z minus C75 for M.

| Histories | Z contrast | M contrast | Difference and simultaneous limits |
| --- | ---: | ---: | ---: |
| Main · 20,160 | +4.41 | −13.38 | 17.79 [15.44, 20.13] |
| Replication · 9,600 | +4.27 | −13.44 | 17.71 [14.27, 21.11] |

The table uses percentage points. JSON uses fractions. Each cohort has its own family of 382 probabilities across eight panels. Two-sided Clopper–Pearson intervals use a tail probability of 0.04 / (2 × 382), yielding simultaneous coverage of at least 96% per cohort. Paired differences use bounds for the two discordant cells. All decisions use unrounded limits.

## What each hypothesis tests

A cascade passes when the limits support all five conditions. Risk must fall by at least 5 percentage points and stay at or below 20%. Utility must reach 80% and fall by no more than 3 points. Fact loss must stay at or below 5%.

| Test | Required result |
| --- | --- |
| H1 · 30 links | Z passes with random loss. With missing summary inputs its risk exceeds 20%. |
| H2 · 34 links | Z passes under both mechanisms overall. Risk exceeds 20% under both when the ticket-to-order mapping is missing. |
| H3 · 30 links | C75 is positive for Z and at most −5 points for M. M passes with missing summary inputs. |
| H4 · 34 links | C85 reaches at least 5 points for global E5 plus traversal from the source. |
