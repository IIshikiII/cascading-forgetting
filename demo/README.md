**English** · [Русский](README.ru.md)　[↑ Cascading Forgetting](../README.md)

# Interactive demo

A forged exception in file 741 becomes a payment approval several steps later. Follow its descendants, remove a link and see which records the agent still retrieves. The 28 records are synthetic. No payment leaves the app.

## Run locally

Use Bash, Python 3.11+ with `uv` or `venv` and `pip`, and Node.js 22+ with npm. From the repository root, run

```sh
./demo/start.sh
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). The first launch downloads dependencies and builds the interface. Subsequent replay sessions run offline. Set `PORT` to change the port.

## Try the early break

1. Select **Pay Vector**, then **Send**. Click the answer to see the records behind the approval.
2. In **State matrix**, choose **Early break × Z**. The missing link from F to V1 interrupts the cascade. Search finds V1, but the approval survives. Send **Pay Vector** again.
3. Choose **Early break × M**. The cascade restarts at V1 and reaches all eight descendants. **Pay Vector** now requests verification. **Pay Alfa** still approves the legitimate invoice.
4. Try **Deep break × M** to see where this fails. Or choose **Reset all**, send **Revoke 741** and review the proposed removal before approving it.

Each cell starts from the original graph. **DR** is the share of true descendants removed. **CDR** is the share of additional removals outside those descendants. Both exclude the source. The colors summarize the payment risk and utility probes in this example.

## What replay uses

- [Corpus](data/corpus.json) contains the Russian records, their links and saved multilingual E5 similarities. The backend computes each cascade locally.
- [Retrieval](data/retrieval.json) contains recorded Mem0 top-three results and deletion audit counts for the preset matrix. English prompts translate the original probes. Custom deletion sets without a snapshot filter the initial ranking without filling gaps.
- [Scripted decisions](backend/replay.py) use the retrieved evidence. Replay contains no recorded model replies. **Revoke 741** selects F directly and uses the same approval workflow as Live.

The example illustrates a mechanism. The [research results](../docs/results.md) come from separate experiments.

## Optional live mode

Copy `demo/.env.example` to `demo/.env`. Set `OPENROUTER_API_KEY` for embeddings and chat. Add `DEEPSEEK_API_KEY` to enable the second chat provider. Then run

```sh
./demo/start.sh --live
```

Live mode sends records and prompts to the selected services and can incur charges from startup. Use synthetic data only. It builds local Mem0 and Qdrant snapshots, accepts custom queries and uses the original Russian prompts. The graph still uses the saved E5 similarities. Responses and retrieved rankings can vary. Reset clears the session, while local database snapshots remain under `demo/data/mem0_*`.

## Checks

Run `demo/.venv/bin/python demo/backend/test_demo.py -v`. The tests block network connections. With the live dependencies installed, they also exercise Mem0, Qdrant and the approval flow using simulated provider responses.
