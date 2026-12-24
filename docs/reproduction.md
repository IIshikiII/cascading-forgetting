**English** · [Русский](reproduction.ru.md)　[↑ Cascading Forgetting](../README.md)

# Reproduce the results

Run commands from the repository root. The analysis uses Python 3.11+ with SQLite FTS5 and SciPy. No inference service or GPU is required.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[analysis]'
```

## Start with the included files

```sh
python experiments/example.py
python experiments/r1/analyze.py
```

The [example](../experiments/example.py) rebuilds a selected history from its seed, applies five plans to separate SQLite copies and reopens them in a fresh interpreter. It checks every recorded measurement. In this example Z leaves invalid evidence in the prompt after grouped loss. M removes it while preserving the permitted answer.

The second command recomputes all eight statistical panels per cohort from [joint counts](../experiments/r1/README.md). Expect 17.79 and 17.71 percentage points for the two differences in contrasts. Add `--output report.json` for the full report.

## Rebuild the counts and score model responses

The [data guide](../data/README.md) lists packages and local options. Replace the archive path with your local ZIP directory. These commands use the core measurements and cleaned trial records, about 75 MB compressed.

```sh
python data/download.py core cloud --from-dir /path/to/archives
python experiments/r1/analyze.py data/downloads/runs
python experiments/cloud/analyze.py data/downloads/cloud --check
```

The first analysis checks the rebuilt joint frequencies against the bundled tables. The [second](../experiments/cloud/README.md) scores the saved responses and compares counts, transitions and uncertainty bounds with the reference results.

## Verify every plan

Allow 26 GB of free storage for all archives and unpacked data. The full audit reconstructs search and traversal from the stored inputs and E5 similarities. It checks each plan against the action log, compares snapshot digests before and after restart and recalculates the measurements from recorded windows. It does not regenerate embeddings or model replies.

```sh
python data/download.py all --from-dir /path/to/archives
for cohort in main repeat transfer; do
  python experiments/verify.py data/downloads/runs --cohort "$cohort" --jobs 4
done
```

Expected counts are 20,160, 9,600 and 480 histories. The transfer cohort uses different task variants and reversed channel ordering. It is separate from the 480 conditional histories in C2.

## Tests

```sh
python -m unittest discover -s tests
python -m unittest discover -s experiments
```

The [demo](../demo/README.md) keeps its own environment and tests.
