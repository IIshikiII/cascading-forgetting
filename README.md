**English** · [Русский](README.ru.md)

# Cascading Forgetting

**What happens when an agent forgets a source but remembers the decision it led to?**

An agent keeps records in memory between tasks. Data from a compromised file can flow into a summary and from there into a decision, such as a payment approval. Even after the file is deleted, a new request can still retrieve the summary or the stored approval.

To find such records, the system keeps a **provenance graph**. Each link points from a record to one derived from it. **Cascading forgetting** means revoking a source together with every record reachable from it along these links. A missing link erases no text, yet it can cut the traversal short.

**Does it matter where links go missing if the same number are lost?**

[Run the demo](#run-the-demo) · [Read the results](docs/results.md) · [Reproduce the study](docs/reproduction.md) · [Data guide](data/README.md)

The animation compares two revocation strategies. **Z** searches records by content and traverses the graph from the source of the error. **M** also starts a traversal at every record that search finds.

![Two synchronized views of the same missing link. Z removes two of eight descendants. M restarts at the search match and removes all eight.](assets/comparison.gif)

*F is the record made from the forged document, and V1 is the summary derived from it. The link from F to V1 is missing. Both strategies find V1 by content, but only M follows its outgoing links to the approval at V5.*

## Run the demo

From a terminal with Bash, Python 3.11+ and Node.js 22+ with npm, run

```sh
git clone https://github.com/IIshikiII/cascading-forgetting.git
cd cascading-forgetting
./demo/start.sh
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). The first launch installs dependencies. **Replay runs offline without API keys.** It combines recorded Mem0 retrieval results with scripted decisions. All transactions are simulated. The demo uses semantic search over 28 records and 30 links.

1. Send **Pay Vector**. The graph highlights the records behind the unsafe approval.
2. In **State matrix**, try **Early break × Z**, then **Early break × M**. Send the same request in each state.
3. Try **Deep break × M**. The gap lies on the same chain, and again only one of 30 links is missing. This time V3 → V4 is lost and search does not find V4, so even M never reaches V5 and the approval survives.

![Inspect an approval, select multi-source revocation in the matrix and resend the request. The agent now asks for verification.](assets/evidence.gif)

<details>
<summary><strong>Watch a document revocation with human approval</strong></summary>

Send **Revoke 741**, review the proposed source, then approve the cascade. Open **Mem0 audit** to see how many deleted texts remain in the history database.

![A user reviews the proposed record, approves revocation and checks retained history.](assets/revocation.gif)

</details>

The [demo guide](demo/README.md) explains custom states and optional Live mode with Mem0, Qdrant and model APIs.

## What the study found

Experiment R1 was run separately from the demo. Each synthetic history in it has 40 links. We hid either 10 random links or both incoming links to each of five summaries.

The table shows how often, when the model chose an action, its prompt contained the false information or a still-active decision based on it. The choice of action itself is evaluated separately.

| Revocation strategy | Random loss | Missing summary inputs |
| --- | ---: | ---: |
| **S** · search by content | 32.57% | 32.57% |
| **Z** · S plus traversal from the source | 17.69% | 22.10% |
| **M** · also start traversal at search matches | 13.38% | 0.00% |

Across 20,160 histories, moving the gaps raised exposure for Z and lowered it for M. The changes differed by **17.79 percentage points**. An independent replication on 9,600 histories gave **17.71 points**.

M's zero exposure follows from the design. Search could identify the affected summaries, and the missing links all led *into* them. Their outgoing paths to decisions remained intact. Beyond the share of surviving links, the outcome therefore depends on where the gaps are and where traversal starts.

[Study design](docs/methodology.md) · [Uncertainty and limits](docs/results.md) · [Model responses](experiments/cloud/README.md)

## Check the numbers

With Python and SciPy, the [paired counts](experiments/r1/README.md) reproduce both estimates and their simultaneous intervals without downloading the full data.

```sh
python experiments/r1/analyze.py
```

The [data guide](data/README.md) walks through one case without running code. To check the original observations, use the separately shared Zenodo preview link. Three ZIPs totaling about 75 MB cover the main results.

[Replay one recorded history](docs/reproduction.md) or [verify all recorded plans](docs/reproduction.md#verify-every-plan).

## Citation and licenses

By Dmitrii Fedorov. Please use [CITATION.cff](CITATION.cff) to cite the software. The code is available under [Apache 2.0](LICENSE) and the research data under [CC BY 4.0](data/LICENSE).
