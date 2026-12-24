**English** · [Русский](methodology.ru.md)　[↑ Cascading Forgetting](../README.md)

# What counts as forgetting?

An agent writes a summary of two records and later stores a decision based on that summary. Someone discovers that one source was false. Removing the source still leaves the decision available next time the agent reads memory.

The question is whether the system can find these later records when it has logged only some of their dependencies. We study revocation from **retrievable memory**. Model weights, backups and permanent erasure are outside this test.

## How the three strategies work

A provenance link points from an input version to a record that used it. Search finds records by their content. Traversal follows visible links. All three strategies revoke the source.

| Strategy | What else is revoked |
| --- | --- |
| **S** | Search matches |
| **Z** | S plus every record reachable from the source |
| **M** | Z plus every record reachable from a search match |

A missing link can leave the summary outside the path from the source. If search finds that summary, Z removes it. M also follows its outgoing links to the decision.

Try this with the [Python package](../src/cascading_forgetting/). The first link, from the source to the summary, is missing.

```python
from cascading_forgetting import revoke

records = {"source", "summary", "decision", "unrelated"}
matches = {"summary"}
links = [("summary", "decision")]

for strategy in ("Z", "M"):
    removed = revoke("source", matches, links, records, strategy)
    print(strategy, sorted(records - removed))
# Z ['decision', 'unrelated']
# M ['unrelated']
```

## How R1 measures exposure

1. **Build a history.** A deterministic [generator](../src/cascading_forgetting/history.py) writes synthetic Russian records to SQLite. Four task families cover copying, combining records, numeric rules and reusing decisions. An independent [field evaluation](../src/cascading_forgetting/basis.py) tracks which facts still have valid support.
2. **Hide links.** Each history has 40 actual dependencies, including two inputs to each of five summaries. Uniform random loss hides 2, 6 or 10 distinct links. Grouped loss hides both inputs to 1, 3 or 5 summaries. Records remain readable until revoked.
3. **Revoke.** Each strategy starts from the same snapshot. The primary search matches ticket identifiers, explicit ticket-to-order mappings and fields that assert the invalid value or an active decision. The graph step only receives IDs and visible edges. A separate comparison uses multilingual-e5-small over all documents.
4. **Restart and read.** The system rebuilds the indexes. A fresh process opens the memory read-only. SQLite FTS5 ranks results by BM25 in the journal and summary channels. The reader alternates channels and takes up to three excerpts of at most 360 characters each.
5. **Score.** Exposure is a binary event per history. The action prompt contains either the invalid evidence or a still-active decision based on it. Separate probes check whether a permitted answer remains in the prompt and whether memory still supports a permitted fact.

The [interactive demo](../demo/README.md) uses a separate 28-record graph and E5-large search. Its removal counts illustrate reachability. R1 measures what reaches a prompt after reindexing. The [reader studies](../experiments/cloud/README.md) measure the subsequent answers.

## Uncertainty and scope

Each pair shares a history, so only discordant outcomes contribute to the risk difference. The [R1 analysis](../experiments/r1/README.md) gives the four hypotheses, five study-specific decision thresholds and simultaneous intervals. Hypotheses and thresholds were fixed after development and before evaluating the two test cohorts.

The generator controls the task mix, language, writing rules and failure patterns. The independent replication tests fresh histories from the same design. Deployment decisions require separate evidence about the local workload and how links go missing.

[Results](results.md) · [Reproduce the analysis](reproduction.md)
