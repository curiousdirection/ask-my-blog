# ADR 0004: Limit questions with a fixed window counter

## Status

Accepted, 2026-12-27.

## Context

- The question box calls a public AWS Lambda function URL. Anyone can call it, and each answer costs money.
- We want two limits: 10 questions per hour for each visitor, and 100 questions per day for the site.
- Lambda instances share no memory, so the counts need a shared store.

## Decision

- Use a fixed window counter: count the questions in each clock hour or day, and start again at 0 in the next one.
- Keep one counter for each visitor and clock hour, and one for the site and day. Days use Coordinated Universal Time (UTC).
- Keep the counters in Amazon DynamoDB. One request adds 1 and returns the new number, so two questions at the same time cannot get the same number.

## Options considered

| Option | Good | Bad |
|---|---|---|
| Fixed window counter | One number for each window, one write for each check | A visitor can use two limits in a short time, around the change of the hour |
| Sliding window log: save the time of each question | Exact: never more than 10 questions in any 60 minutes | Stores more about each visitor. Must read, remove and count the times |
| Sliding window counter: combine the counts of this hour and the last hour | Almost no burst at the change of the hour | An estimate. Needs two counters for each check |
| Token bucket: each question takes a token, and tokens come back over time | Controls bursts, no fixed reset time | [In DynamoDB](https://builder.aws.com/content/3Lj9Y1Q4hOgJEtGKG60RyEpNpM6/dynamo-db-rate-limiting-a-token-bucket-for-lambda), a read, then a write that must try again if another question came first |
| AWS WAF (Web Application Firewall) rate rule | No code for the count | [Windows of 10 minutes or less](https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based-high-level-settings.html), so no limit per hour or day. [Does not list function URLs](https://aws.amazon.com/waf/faqs/), so it needs another service in front |

## Consequences

- A visitor can ask 10 questions at 14:59 and 10 more at 15:00. We accept this, because the daily limit still controls the cost.
- The same can happen with the daily limit around midnight UTC.
- People who share an IP address share one visitor limit.
- A bot with many IP addresses can use all questions of the day. Then the question box is closed for everyone until midnight UTC.

## Revisit when

- Bursts around the change of the hour cause "too many requests" errors from the model. Then consider a token bucket.
- Bots often use all questions of the day. A different algorithm does not solve this, so consider a check that blocks bots.
