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

Log in again as above, then run this from the root of the repository. Do it again after you change the code or an article:

```bash
infra/build.sh ../learnitmyway-website/content/post
pulumi up --cwd infra
```

Try it:

```bash
curl "$(pulumi stack output url --cwd infra)" \
  -H "origin: https://learnitmyway.com" -H "content-type: application/json" \
  -d '{"article": "https://learnitmyway.com/n8n-first-impressions/", "question": "is it worth trying?"}'
```

The backend sends an email when the site reaches its daily question limit, and when it blocks many questions. To get these emails, run this one time after a deployment, and open the link in the email that AWS sends you:

```bash
aws sns subscribe --topic-arn "$(pulumi stack output alertsTopic --cwd infra)" \
  --protocol email --notification-endpoint <your email address>
```

## Stop it

`pulumi destroy --cwd infra` removes everything except the state bucket.
