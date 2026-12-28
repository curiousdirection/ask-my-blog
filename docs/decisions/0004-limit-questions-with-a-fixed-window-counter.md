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

The first four are [common algorithms for rate limits](https://redis.io/tutorials/howtos/ratelimiting/).

| Option | Good | Bad |
|---|---|---|
| Fixed window counter: count the questions in each clock hour | One number for each visitor and hour. One write adds 1 and returns the count | The count starts again at 0 when the hour changes. A visitor who asks 10 questions at 14:59 can ask 10 more at 15:00, so 20 questions in about a minute |
| Sliding window log: save the time of each question, and count the times in the last 60 minutes | Exact: never more than 10 questions in any 60 minutes | We would store the time of each question, not only a count, so we would keep more data about each visitor. Each check must delete old times, count the others and add a new one. Two questions at the same time can both see 9 and both pass, unless we add code that prevents this |
| Sliding window counter: add the count of this hour and a part of the count of the last hour | Almost no burst when the hour changes, and only two numbers for each visitor | The result is an estimate, because it assumes that the questions of the last hour were evenly spread. It can block a visitor too early or too late. Each check must read two counters before it adds 1, so it has the same problem with two questions at the same time |
| Token bucket: a visitor has 10 tokens, a question uses one, and a new token comes every 6 minutes | A visitor who used all tokens waits 6 minutes for the next question, not until the next hour | It does not keep the limit of 10 per hour: a visitor can use 10 tokens at once and then about 10 new ones in the next hour. Each check must read the tokens and the time of the last change, calculate the new number and write it. If another question changed the number in between, the write fails and [the check must start again](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/BestPractices_OptimisticLocking.html) |
| AWS WAF (Web Application Firewall) rate rule: AWS counts the requests for each IP address | No code and no table for the count | It counts over [10 minutes at most](https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based-high-level-settings.html), so it cannot limit questions per hour or per day. It [does not list Lambda function URLs](https://aws.amazon.com/waf/faqs/) as something it can protect, so we would also need a service such as Amazon CloudFront in front of the function |

## Consequences

- We accept the burst when the hour changes, because the daily limit still controls the cost.
- The same can happen with the daily limit around midnight UTC.
- People who share an IP address share one visitor limit.
- A bot with many IP addresses can use all questions of the day. Then the question box is closed for everyone until midnight UTC.

## Revisit when

- Bursts around the change of the hour cause "too many requests" errors from the model. Then consider a token bucket.
- Bots often use up the 100 questions of the day, so readers cannot ask any. Then block the bots, for example with a CAPTCHA. Another algorithm does not help, because the bots would use up the same 100 questions.
