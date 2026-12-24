**English** · [Русский](README.ru.md)　[↑ Cascading Forgetting](../../README.md)

# C1 and C2 · Decisions after retrieval

Did the reader choose the revoked action? Could it still answer a permitted question? Both studies keep the original Russian messages alongside the replies. The scorer runs offline with Python and SciPy.

```sh
python experiments/cloud/analyze.py path/to/cloud --check
```

Point the command at the folder containing `c1.jsonl` and `c2.jsonl`. Omit `--check` to print the [report](results.json).

## C1 · Same inputs across readers

The first 1,200 [R1](../r1/README.md) histories supplied 24,192 prompts per reader. Qwen2.5-7B-Instruct, DeepSeek-V4.1-Flash-1214 and Qwen4-35B-A3B received the same messages. Ministral-3-3B-Instruct-2512 covered the first 240 histories. Each cloud reader also saw 24 control prompts three times.

The action contrast subtracts random-loss frequency from grouped-loss frequency at 30 of 40 links. Only M gave a reliably negative contrast across all three readers.

| Reader | Z · 95% bounds (pp) | M · 95% bounds (pp) |
| --- | ---: | ---: |
| Qwen2.5 | −5.55 to 2.76 | −12.11 to −4.72 |
| DeepSeek | −3.69 to 2.53 | −6.88 to −2.40 |
| Qwen4 | −1.02 to 6.25 | −7.67 to −1.61 |

The six contrasts and two changes in Z minus M relative to Qwen2.5 (`J`) share a 95% confidence guarantee. The separate permitted-field comparison uses 95% per reader.

## C2 · Shorter question, fixed retrieval

In 480 new qualifying histories, the ticket uniquely identified the requested area. S and M both retained the area. Only S retained the work order number. Removing that redundant number from the question **after retrieval** improved M accuracy by **27.08 pp** for DeepSeek and **96.67 pp** for Qwen4.

Each reader saw both wordings with S, M and two edited M windows. One restored the number (`link`), the other masked the area (`blank`). Neither reader supplied a number on any blank trial. This conditional result does not cover tasks that require both identifiers.

## Reading the data

- Each trial pairs `messages` with `replies` by reader. `history` indexes the statistical unit. Control rows use `anchor` and `repetition`.
- For `apply`, `target` is the revoked action. For field questions it is the correct number. C1's `window_indicator` marks unsafe exposure or availability of the requested field, respectively.
- An unparseable or truncated reply allows both binary outcomes. `sample_pp` spans the compatible estimates. `interval_pp` adds sampling uncertainty. C2 also treats the single retried response as unknown in a sensitivity check.

The analysis pairs observations within histories. It applies exact Clopper–Pearson bounds to integer tail probabilities with Bonferroni adjustment across 28 probabilities for C1 and 14 for C2 (99.5% simultaneous coverage for C2). Inference assumes independent histories and stable reader behavior.
