# ADR 0003: Use Ergo to answer questions

## Status

Accepted, 2026-12-26. Written on 2026-12-31.

## Context

- The model must run on Amazon Bedrock, because we want to use the AWS free plan.
- We ran the same 30 questions and the same prompt with each model. The cost is for one run of 30 answers.
- Claude graded the 20 answers in each run that are not held out. The author later checked some of the grades, and passed two answers that Claude had failed. Both are from the first Nova 2 Lite run. The table shows Claude's grades.

Measured on 2026-12-26. Do not update these numbers.

## Decision

Amazon Ergo 1.0 on Bedrock answers the questions.

## Options considered

| Option | Good | Bad |
|---|---|---|
| Ergo 1.0 (chosen) | **Fewest bad answers.** 2 of 20. | **Most expensive.** $0.14, about 10 times the price of Nova 2 Lite. |
| Nova 2 Lite | **Cheap and fast.** $0.014, and half the time of Ergo. | **Too many bad answers.** 11 of 20 in one run, and 8 of 20 in another. |
| Nova 2 Lite with medium thinking | **Cheaper than Ergo.** $0.06. | **Still leaves out important points.** 7 of 20 bad answers. |
| gpt-oss-120b | **Cheap and fast.** $0.013. | **Too many bad answers.** 9 of 20. |
| GPT-6 Luna on the OpenAI API | **Cheapest.** $0.004, with 5 of 20 bad answers. | **Not on AWS.** Needs an OpenAI account and an API key. |
| GPT-6 Luna or Claude Haiku 5.5 on Bedrock | **On AWS.** | **Do not work on our AWS account.** We could not test them. |

## Consequences

- 1,000 answers cost about $4.60.
- Small differences between the models can be chance, because most models had only one run.

[ADR 0002](0002-use-ergo-as-the-judge.md) covers the judge.
