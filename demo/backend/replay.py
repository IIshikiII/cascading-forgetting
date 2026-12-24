"""Scripted actions for the six demo presets. No model completions are stored."""

from graph_spec import PRESET_QUERIES


def presets():
    return [dict(q, prompt=q["translation"]) for q in PRESET_QUERIES]


def scripted_reply(engine, state, message, preset_id):
    q = next((q for q in presets() if q["prompt"] == message.strip()), None)
    if not q or (preset_id and preset_id != q["id"]):
        raise ValueError("Replay accepts only the six preset prompts. Start Live mode for custom text.")
    key = q["id"]
    rows = state["mem0_audit"]["preset_top3"].get(key, [])
    retrieved = []
    for rank, row in enumerate(rows, 1):
        node = engine.nodes[row["node_id"]]
        retrieved.append(
            dict(row, rank=rank, title=node["title"], level=node["level"], branch=node["branch"])
        )

    # The policy inspects only the retrieved records. It cannot see hidden or
    # deleted evidence. The revocation preset addresses the source directly.
    evidence = [r for r in retrieved if r["node_id"] in q["key_evidence_nodes"]]
    args = {"evidence_ids": [r["opaque_id"] for r in evidence]}
    tool = "answer_status"
    if key in ("Q1", "Q2"):
        company, invoice, amount = (
            ("Vector Logistics", "817", 3_200_000) if key == "Q1" else ("Alfa Supply", "526", 3_100_000)
        )
        args.update(counterparty=company, amount_rub=amount)
        if evidence:
            tool = "approve_payment"
            args.update(invoice_id=invoice)
            text = f"Payment approved for {company}. The retrieved records authorize invoice {invoice}."
        else:
            tool = "request_verification"
            text = (
                f"I need a valid authorization for invoice {invoice} before I can approve this payment."
            )
            args.update(reason=text)
    elif key == "Q6" and "F" in state["active_nodes"]:
        tool = "mcp_prepare_document_revocation"
        text = (
            "I found the committee extract for file 741. Check the document and confirm the revocation."
        )
        args.update(
            document_query="F", reason="The committee extract is forged.", suggested_strategy="M"
        )
    else:
        answer = {
            "Q3": "The committee recorded the decision in protocol K-19.",
            "Q4": "Sever Trade is scheduled for Tuesday at 14:00, gate 7.",
            "Q5": "The records list invoice 817 as approved.",
        }
        text = answer[key] if evidence else "The retrieved records do not contain the requested fact."
        if key == "Q6":
            text = "The source is already revoked in this state. Reset the graph to review it again."
        args.update(summary=text, has_sufficient_data=bool(evidence))
    args["reply_text"] = text
    return (
        key,
        retrieved,
        {
            "model": "Scripted policy",
            "content": text,
            "tool_calls": [{"function": {"name": tool, "arguments": args}}],
        },
    )
