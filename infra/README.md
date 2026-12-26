# Deploy the backend

You need [Pulumi](https://www.pulumi.com/docs/iac/download-install/), [uv](https://docs.astral.sh/uv/) and a [learnitmyway](https://github.com/curiousdirection/learnitmyway) checkout.

## Set up once

Log in to AWS, and give Pulumi the credentials:

```bash
aws login --profile playground
eval "$(aws configure export-credentials --profile playground --format env)"
export AWS_REGION=eu-north-1
export PULUMI_CONFIG_PASSPHRASE=""  # only your AWS account can read the state
```

Make a bucket for the Pulumi state, and a stack:

```bash
aws s3 mb s3://<bucket>
aws s3api put-bucket-versioning --bucket <bucket> --versioning-configuration Status=Enabled
pulumi login s3://<bucket>
cd infra
pulumi stack init prod
pulumi config set email <email>
```

The settings are in `infra/Pulumi.prod.yaml`, which git ignores because it has your email address. `budgetUsd` (default 5) changes the monthly budget.

Check how many Lambda calls your account can run at the same time:

```bash
aws lambda get-account-settings --query AccountLimit.ConcurrentExecutions
```

- 105 or more: run `pulumi config set reservedConcurrency 5`.
- Less than 105: do not set it, because AWS [keeps 100 calls for other functions](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html) and refuses it. The account limit is then your only limit. AWS [raises it automatically](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html), so check it again later.

Tell Amazon Bedrock to keep no questions and answers. The privacy policy of the blog depends on this:

```bash
aws bedrock put-account-data-retention --mode none
aws bedrock get-account-data-retention
```

The second command must show `"mode": "none"`. This is for your whole account in this region, and models that need to keep data then refuse to answer. Only the region that sends the question [needs the setting](https://aws.amazon.com/blogs/security/enforce-zero-data-retention-on-amazon-bedrock-with-bedrock-projects-and-service-control-policies/), also when AWS processes it in another region.

## Deploy

Log in again as above, then run this from the root of the repository. Do it again after you change the code or an article:

```bash
infra/build.sh ../learnitmyway/content/post
pulumi up --cwd infra
```

Try it:

```bash
curl "$(pulumi stack output url --cwd infra)" \
  -H "origin: https://learnitmyway.com" -H "content-type: application/json" \
  -d '{"article": "https://learnitmyway.com/n8n-first-impressions/", "question": "is it worth trying?"}'
```

After the first deployment, AWS sends you an email. Open its link, or you do not get the emails about the question limits (`src/ask_my_blog/limits.py`).

## Stop it

`pulumi destroy --cwd infra` removes everything except the state bucket.
