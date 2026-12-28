# ADR 0005: Use Ergo as the judge

## Status

Accepted, 2026-12-28.

## Context

We compared the options with 17 answers that the author graded or checked (9 bad, 8 good). The cost is for one run of 30 answers.

Measured on 2026-12-28. Do not update these numbers.

## Decision

Amazon Ergo 1.0 grades the answers. It lists the problems first, and then says pass or fail.

## Options considered

| Option | Good | Bad |
|---|---|---|
| Ergo, lists problems first (chosen) | **Best value.** Finds 6 of 9 bad answers for $0.14. | **Not fully reliable.** Fails 1 of 8 good answers. |
| Ergo, grade only | **No false alarms.** Passes all 8 good answers. | **Too lenient.** Finds 5 of 9 bad answers. |
| Ergo, checks each sentence | **Finds the most.** 7 of 9 bad answers. | **Three times the price.** $0.43 for one more bad answer. |
| gpt-oss-120b | **Very cheap.** About $0.02. | **Misses too much.** Finds 4 of 9 bad answers. |
| Jev | **Made for pass or fail decisions.** | **Not on Bedrock.** Needs a separate account; we did not test it. |

## Consequences

The judge only warns us: it misses some bad answers, so a person still checks.
