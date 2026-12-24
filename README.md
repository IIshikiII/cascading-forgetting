**English** · [Русский](README.ru.md)

# Cascading Forgetting

**What happens when an agent forgets a source but remembers the decision it led to?**

A forged exception enters memory. A summary repeats it. A later record authorizes a payment. By the time the forgery is discovered, the approval can survive even if the original record is removed.

[Run the demo](#run-the-demo) · [Read the results](docs/results.md) · [Reproduce the study](docs/reproduction.md) · [Data guide](data/README.md)

![Two synchronized views of the same missing link. Z removes two of eight descendants. M restarts at the search match and removes all eight.](assets/comparison.gif)

*The link from F to V1 is missing. Both strategies find V1 by content. Only M follows its outgoing links to the approval at V5.*

## Run the demo

From a terminal with Bash, Python 3.11+ and Node.js 22+ with npm, run

```sh
git clone https://github.com/IIshikiII/cascading-forgetting.git
cd cascading-forgetting
./demo/start.sh
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). The first launch installs dependencies. **Replay runs offline without API keys.** It combines recorded Mem0 retrieval results with scripted decisions. All transactions are simulated.

1. Send **Pay Vector**. The graph highlights the records behind the unsafe approval.
2. In **State matrix**, try **Early break × Z**, then **Early break × M**. Send the same request in each state.
3. Try **Deep break × M**. One missing link still leaves the approval in memory. Its location matters.

![Inspect an approval, select multi-source revocation in the matrix and resend the request. The agent now asks for verification.](assets/evidence.gif)

<details>
<summary><strong>Watch a document revocation with human approval</strong></summary>

Send **Revoke 741**, review the proposed source, then approve the cascade. Open **Mem0 audit** to see how many deleted texts remain in the history database.

![A user reviews the proposed record, approves revocation and checks retained history.](assets/revocation.gif)

</details>

The [demo guide](demo/README.md) explains the 28-record scenario, custom states and optional Live mode with Mem0, Qdrant and model APIs.

## What the study found

The benchmark asks whether invalid evidence reaches the next action prompt. Each synthetic history has 40 provenance links. We hid ten links at random or removed both inputs of all five summaries.

| Revocation strategy | Random loss | Missing summary inputs |
| --- | ---: | ---: |
| **S** · search by content | 32.57% | 32.57% |
| **Z** · S plus traversal from the source | 17.69% | 22.10% |
| **M** · also start traversal at search matches | 13.38% | 0.00% |

Across 20,160 histories, moving the gaps raised exposure for Z and lowered it for M. The changes differed by **17.79 percentage points**. An independent replication on 9,600 histories gave **17.71 points**.

Zero exposure has a specific explanation. Search could identify affected summaries and the missing links all led *into* them. Their outgoing paths to decisions remained intact.

[Study design](docs/methodology.md) · [Uncertainty and limits](docs/results.md) · [Model responses](experiments/cloud/README.md)

## Check the numbers

With Python and SciPy, the [paired counts](experiments/r1/README.md) reproduce both estimates and their simultaneous intervals without downloading the full data.

```sh
python experiments/r1/analyze.py
```

[Replay one recorded history](docs/reproduction.md) or [verify all recorded plans](docs/reproduction.md#verify-every-plan).

## Citation and licenses

By Dmitrii Fedorov. Please use [CITATION.cff](CITATION.cff) to cite the software. The code is available under [Apache 2.0](LICENSE) and the research data under [CC BY 4.0](data/LICENSE).
