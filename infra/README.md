# Deploy the backend

You need [Pulumi](https://www.pulumi.com/docs/iac/download-install/), [uv](https://docs.astral.sh/uv/) and a [learnitmyway](https://github.com/curiousdirection/learnitmyway) checkout.

## Set up once

[Log in to AWS](../README.md#aws). Pulumi also asks for a passphrase, which can be empty, because only your AWS account can read the state:

```bash
export PULUMI_CONFIG_PASSPHRASE=""
```

Make a bucket for the Pulumi state, and a stack:

```bash
export AWS_PROFILE=playground
aws s3 mb s3://ask-my-blog-pulumi-state
aws s3api put-bucket-versioning --bucket ask-my-blog-pulumi-state --versioning-configuration Status=Enabled
pulumi login 's3://ask-my-blog-pulumi-state'
cd infra
pulumi stack init prod
```

Commit `infra/Pulumi.prod.yaml`, which the last command makes.

Tell Amazon Bedrock to keep no questions and answers. The privacy policy of the blog depends on this:

```bash
aws bedrock put-account-data-retention --mode none
aws bedrock get-account-data-retention
```

The second command must show `"mode": "none"`. This is for your whole account in this region, and models that need to keep data then refuse to answer. Only the region that sends the question [needs the setting](https://aws.amazon.com/blogs/security/enforce-zero-data-retention-on-amazon-bedrock-with-bedrock-projects-and-service-control-policies/), also when AWS processes it in another region.

## Deploy

GitHub deploys the code and the articles after each merge to `main`, and once a day. The job runs on an AWS CodeBuild runner in your account, and can only replace the code of the Lambda function.

Deploy by hand the first time. GitHub can't change AWS permissions or settings. So also deploy by hand when you change `infra/`, the default model, the allowed origins or the model timeout. If you merge first, the deploy job stops and the old code stays live until you do.

Log in again as above, then run this from the root of the repository:

```bash
infra/build.sh ../learnitmyway-website/content/post
pulumi up --cwd infra
```

### Connect GitHub, the first time only

Do this after `infra/build.sh` and before `pulumi up`, because the runner needs an approved connection:

1. Make the connection: `pulumi up --cwd infra --target '**::github'`
2. Open [AWS connections](https://eu-north-1.console.aws.amazon.com/codesuite/settings/connections?region=eu-north-1), choose `ask-my-blog-github`, then "Update pending connection".
3. Give the AWS app on GitHub access to this repository, and choose "Connect". The status must be "Available".

### Send a test question

```bash
curl "$(pulumi stack output url --cwd infra)" \
  -H "origin: https://learnitmyway.com" -H "content-type: application/json" \
  -d '{"article": "https://learnitmyway.com/n8n-first-impressions/", "question": "is it worth trying?"}'
```

### Get alert emails

The backend sends an email when the site reaches its daily question limit, and when it blocks many questions. To get these emails, run this one time after a deployment, and open the link in the email that AWS sends you:

```bash
aws sns subscribe --topic-arn "$(pulumi stack output alertsTopic --cwd infra)" \
  --protocol email --notification-endpoint <your email address>
```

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

If it looks like a bot, turn the backend off:

```bash
aws lambda put-function-concurrency --function-name ask-my-blog --reserved-concurrent-executions 0
```

The box stays on the blog, but each question gets an error. To turn the backend on again:

```bash
aws lambda delete-function-concurrency --function-name ask-my-blog
```

## Stop it

`pulumi destroy --cwd infra` removes everything except the state bucket.
