**English** · [Русский](README.ru.md)　[↑ Cascading Forgetting](../README.md)

# Research data

The repository includes the [paired counts](../experiments/r1/README.md) needed to recalculate exposure. The archives let you check individual outcomes and rescore model responses. The demonstration has a separate [corpus](../demo/data/).

The dataset has a reserved DOI, `10.5281/zenodo.25593018`. The record is a draft. Its archives require a separately shared Zenodo preview link. The dataset is licensed under [CC BY 4.0](LICENSE).

## Read a result without running code

In [history `r1-main-00018`](sample/history.json), ticket 78954 leads to a decision on work order 422. Search finds the summary that carries the invalid information. Does the decision still appear in the agent's next prompt?

| Starting points for traversal | 10 random links missing | Both inputs missing at each of 5 summaries |
| --- | --- | --- |
| Source only (Z) | No | Yes |
| Source and search matches (M) | No | No |

Both graphs retain 30 links. In the second graph, Z cannot reach the decision through the summary. M starts again at the summary and reaches the decision. This table shows one selected example. The [full comparison](../docs/results.md) covers both cohorts.

## Packages

The [manifest](manifest.json) pins the byte length and SHA-256 of each ZIP. Choose the smallest set for the question you want to check.

| Package | Download | What it contains |
| --- | ---: | --- |
| `core` | 73.7 MB | R1 main and replication snapshots and measurements |
| `cloud` | 1.0 MB | C1 and C2 prompts, replies and scoring fields |
| `r1-transfer` | 1.4 MB | Additional task variants with reversed channel order |
| `r1-<cohort>-traces` | 5–192 MB each | Generator seeds, true and visible dependencies, search scores and withdrawal plans |
| `r1-<cohort>-windows` | 18–481 MB each | Retrieved records, ranks, index checks and restart checks |
| `all` | 1.09 GB | All 16 archives, 22.17 GB unpacked |

The main windows package consists of seven independent ZIPs. Use `r1-main-windows` for the full set or, for example, `r1-main-windows-001-012` for the first twelve batches. You can rerun a download to reuse verified files.

Cohort names are `main`, `repeat` and `transfer`. Each part unpacks into a shared folder. The IDs in these synthetic histories are local to the study. Source records and model prompts remain in Russian.

## Download and verify

If you have a Zenodo preview link, run this command from the repository root.

```sh
python data/download.py core cloud --preview
```

Paste the full link at the hidden prompt and press Enter. The loader keeps it in memory only. This downloads `r1-main.zip`, `r1-repeat.zip` and `cloud.zip`. Replace `core cloud` with `all` for the complete dataset.

If you already have the ZIPs, replace `--preview` with `--from-dir /path/to/archives`. In both cases the loader verifies SHA-256 checksums before extracting to `data/downloads/`. Use `--dest` to change that location.

## Follow one history

The two directories with the same cohort and batch number belong together. Each JSONL line represents one history. Join on `id`.

| File | Fields to inspect |
| --- | --- |
| `input/public.jsonl` | Root record and visible documents before revocation |
| `input/features.jsonl` | E5 similarities keyed by document |
| `input/truth/trace.jsonl` | Scenario, seed, questions, actual writes, used inputs, neutral control and field dependencies |
| `input/truth/masks.jsonl` | Edges visible under each loss pattern |
| `paired/actions.jsonl` | Search results, reachable versions and additional removals by strategy |
| `paired/readings.jsonl` | Accessible IDs and prompt excerpts after restart |
| `paired/measures.jsonl` | Exposure R, useful field U and lost support H |

Here `input` and `paired` abbreviate directories such as `runs/r1-main-input-001` and `runs/r1-main-paired-001`. A duration ending in `_ns` measures elapsed nanoseconds.

[Reproduction commands](../docs/reproduction.md) · [C1 and C2 data fields](../experiments/cloud/README.md)
