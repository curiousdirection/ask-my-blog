# Deploy the backend

You need [Pulumi](https://www.pulumi.com/docs/iac/download-install/), [uv](https://docs.astral.sh/uv/) and a [learnitmyway](https://github.com/curiousdirection/learnitmyway) checkout.

## Set up once

[Log in to AWS](../README.md#aws). Pulumi also asks for a passphrase, which can be empty, because the settings contain no secrets:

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

## Stop it

`pulumi destroy --cwd infra` removes everything except the state bucket.
