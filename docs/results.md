**English** · [Русский](results.ru.md)　[↑ Cascading Forgetting](../README.md)

# Which missing links matter?

Two systems can retain the same number of provenance links and expose an agent to very different risks. We measured the fraction of histories in which invalid evidence or a decision based on it entered the next action prompt.

## 30 links retained out of 40

| Intervention | Main · random | Main · grouped | Replication · random | Replication · grouped |
| --- | ---: | ---: | ---: | ---: |
| Z · traverse from the source | 17.69% | 22.10% | 17.65% | 21.92% |
| M · also traverse from matches | 13.38% | 0.00% | 13.44% | 0.00% |

![Paired changes in exposure with simultaneous intervals in the two cohorts](../assets/exposure.svg)

In the main cohort, search alone exposed the agent in **6,567 of 20,160** histories (32.57%). With Z, changing from random to grouped loss introduced exposure in 1,867 histories and prevented it in 977. The net change was +4.41 percentage points. With M, 2,697 exposures disappeared and none appeared.

The difference between those changes was **17.79 percentage points** with simultaneous bounds of 15.44 to 20.13. The 9,600-history replication gave **17.71** with bounds of 14.27 to 21.11. See the [paired counts and uncertainty calculation](../experiments/r1/README.md).

### Why did M reach zero?

Grouped loss removed only links entering summaries. Search could identify the affected summary from its fields. The links **leaving** that summary for the decision remained intact. M could start there. Zero exposure follows from that structure and search rule.

A deeper break can defeat M. In the [demo](../demo/README.md), choose **Deep break × M** to leave the approval reachable by retrieval. A false link can also propagate deletion into an unrelated branch.

### How much useful evidence remained?

On the main cohort with grouped loss, the permitted answer field was still visible in 97.39% of histories after S, 97.19% after Z and 96.79% after M. The fraction losing support for a permitted fact rose from 2.32% after S to 2.62% after Z and 3.24% after M.

## 34 links retained out of 40

Averages hide a vulnerable group. Z exposed invalid evidence in 11.59% of histories under random loss and 13.45% under grouped loss. Among the 6,723 histories with no visible ticket-to-order mapping, the corresponding rates were **34.76% and 40.34%**. All exposures came from that group.

Changing the search rule also matters. With global E5 similarity and source traversal, rates were 37.89% and 52.51%. The larger gap coexisted with higher absolute risk.

## What did the models do?

In 1,200 matched histories, only M showed a reliable decrease in revoked actions across Qwen2.5, DeepSeek and Qwen4 when loss moved to summary inputs. The Z action intervals included zero. Exposure alone cannot establish which action a model takes.

A second study held retrieved text fixed and removed a redundant work order number from the question. On 480 qualifying histories, accuracy with M increased by 27.08 percentage points for DeepSeek and 96.67 for Qwen4. The task required only the ticket number. This result does not extend to questions that need both identifiers.

[Reader studies and intervals](../experiments/cloud/README.md) · [Study design](methodology.md) · [Reproduction](reproduction.md)
