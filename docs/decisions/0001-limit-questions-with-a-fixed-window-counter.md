# ADR 0001: Limit questions with a fixed window counter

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

The first four are [common algorithms for rate limits](https://redis.io/tutorials/howtos/ratelimiting/).

| Option | Good | Bad |
|---|---|---|
| Fixed window counter: count the questions in each clock hour | **Simplest.** One number for each visitor and hour, and one step to add 1. | **Bursts at the seams.** A visitor can ask 10 questions at 14:59 and 10 more at 15:00. |
| Sliding window log: save the time of each question, and count the times in the last 60 minutes | Exact: never more than 10 questions in any 60 minutes | **Most data and more code.** It stores the time of every question, not only a count. |
| Sliding window counter: add the count of this hour and a part of the count of the last hour | **Smaller bursts at the seams.** It also counts a part of the hour before. | **Not exact and more code.** It estimates the count, so it can block a visitor too early or too late. |
| Token bucket: a visitor has 10 tokens, a question uses one, and a new token comes every 6 minutes | **No seams.** Tokens come back slowly, not all at the start of the hour. | **More code.** It must calculate the new tokens for each question. |
| AWS WAF (Web Application Firewall) rate rule: AWS counts the requests for each IP address | **No code for counting.** AWS counts and blocks. | **No limit per hour or per day.** It counts over [10 minutes at most](https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based-high-level-settings.html), and it [also needs CloudFront](https://aws.amazon.com/waf/faqs/). |

"More code" has the same reason in all three rows: two questions at the same time can both pass, unless [the code prevents it](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/BestPractices_OptimisticLocking.html).

## Consequences

- We accept the burst when the hour changes, because the daily limit still controls the cost.
- The same can happen with the daily limit around midnight UTC.
- People who share an IP address share one visitor limit.
- A bot with many IP addresses can use all questions of the day. Then the question box is closed for everyone until midnight UTC. Every algorithm with a daily limit has this problem. Only something that blocks bots, such as a CAPTCHA, prevents it.

## Revisit when

- Bursts around the change of the hour cause "too many requests" errors from the model. Then consider a token bucket.
