# Runbook for the question box

## See the dashboard

Log in to the AWS console and open the [dashboard](https://eu-north-1.console.aws.amazon.com/cloudwatch/home?region=eu-north-1#dashboards/dashboard/ask-my-blog).

## Read the saved questions

1. Open [Logs Insights](https://eu-north-1.console.aws.amazon.com/cloudwatch/home?region=eu-north-1#logsV2:logs-insights).
2. Select the log group `/aws/lambda/ask-my-blog`.
3. Set the time range. AWS keeps the questions for 30 days.
4. Run this query:

```
fields @timestamp, article, question, answer, error
| filter ispresent(question)
| sort @timestamp desc
```

To see only the questions that got no answer, add `| filter ispresent(error)`.

## When you get a limit alert email

- **"daily limit reached"**: the site used all its questions for today. The box opens again at midnight UTC. [Read the saved questions](#read-the-saved-questions) of today. Many similar questions can mean a bot. Different, normal questions mean that the box is popular.
- **"many blocked questions"**: visitors sent many questions after they reached their hourly limit. This can be a bot. The log does not have the blocked questions or IP addresses, so you can only read the questions from before the block.
- **"ask-my-blog-many-requests"**: the backend got more than 100 requests in 5 minutes. The count includes ratings and refused requests, which the log may not show.

If it looks like a bot, turn the backend off:

```bash
aws lambda put-function-concurrency --function-name ask-my-blog --reserved-concurrent-executions 0
```

The box stays on the blog, but each question gets an error. To turn the backend on again:

```bash
aws lambda delete-function-concurrency --function-name ask-my-blog
```
