# ADR 0003: Use Ergo as the judge

## Status

Accepted, 2026-12-28. MiniMax M2.5 and Kimi K3.1 added on 2026-12-31.

## Context

We compared the options with 17 answers that the author graded or checked (11 bad, 6 good). The cost is for one run of 30 answers.

On 2026-12-31, we looked for an alternative to Ergo, and tested MiniMax M2.5 and Kimi K3.1 with the same prompt. Kimi K3.1 graded only the 17 answers, because it is expensive.

On 2026-12-31, the author also changed two grades from good to bad, after reading what a judge said about these answers. The table uses the new grades for all options. This can make the judges look better than they are.

Measured on 2026-12-28, and MiniMax M2.5 and Kimi K3.1 on 2026-12-31. Do not update these numbers.

## Decision

Amazon Ergo 1.0 grades the answers. It lists the problems first, and then says pass or fail.

## Options considered

| Option | Good | Bad |
|---|---|---|
| Ergo, lists problems first (chosen) | **Best value.** Finds 7 of 11 bad answers for $0.14, and passes all 6 good answers. | **Not fully reliable.** Misses 4 of 11 bad answers. |
| Ergo, grade only | **No false alarms.** Passes all 6 good answers. | **Too lenient.** Finds 5 of 11 bad answers. |
| Ergo, checks each sentence | **Finds the most.** 8 of 11 bad answers. | **Three times the price.** $0.43 for one more bad answer. |
| gpt-oss-120b | **Very cheap.** About $0.02. | **Misses too much.** Finds 5 of 11 bad answers. |
| MiniMax M2.5 | **Lower price per token than Ergo.** Finds two bad answers that Ergo misses. We did not measure the cost of the run. | **Not better than Ergo.** Finds 6 of 11 bad answers, and fails 1 of 6 good answers. |
| Kimi K3.1 | **A little better in our test.** Finds 9 of 11 bad answers, and passes all 6 good answers. | **Four times the price of Ergo.** $0.44 for the 17 answers. Ergo cost $0.11 for the same answers. |
| GLM 5.4 | **New, and not made by Amazon.** | **Does not work on our AWS account.** We could not test it. |
| Jev | **Made for pass or fail decisions.** | **Not on Bedrock.** Needs a separate account; we did not test it. |

## Consequences

The judge only warns us: it misses some bad answers, so a person still checks.

We keep Ergo, because it is good enough as a warning tool and costs much less than Kimi K3.1. Kimi K3.1 gave only two more correct grades than Ergo.

We stop testing other judges for now. The differences are small, and we ran each judge once, so they can be chance.
