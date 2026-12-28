"""The AWS resources of the question box backend."""

import json

import pulumi
import pulumi_aws as aws
import pulumi_random as random
from settings_mark import settings_mark

from ask_my_blog.answer import DEFAULT_MODEL
from ask_my_blog.backend import ALLOWED_ORIGINS, MODEL_TIMEOUT_SECONDS

NAME = "ask-my-blog"
DEPLOYER = f"{NAME}-deploy"
BEDROCK_ACTIONS = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
# Python on Lambda can't stream by itself. This layer from AWS passes requests to a web server and streams its response:
# https://aws.github.io/aws-lambda-web-adapter/getting-started/zip-packages.html
WEB_ADAPTER_ACCOUNT = "753240598075"
WEB_ADAPTER_LAYER = "LambdaAdapterLayerX86:30"

region = aws.get_region().region
account = aws.get_caller_identity().account_id
profile_id = DEFAULT_MODEL.removeprefix("bedrock:")
model_id = profile_id.removeprefix("global.")
profile_arn = f"arn:aws:bedrock:{region}:{account}:inference-profile/{profile_id}"

role = aws.iam.Role(
    "role",
    assume_role_policy=json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": "lambda.amazonaws.com"},
                    "Action": "sts:AssumeRole",
                }
            ],
        }
    ),
)
aws.iam.RolePolicyAttachment(
    "logs", role=role.name, policy_arn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
)
# A global inference profile needs the profile, the model in this region, and the model without a region:
# https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html
bedrock_policy = aws.iam.RolePolicy(
    "bedrock",
    role=role.name,
    policy=json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {"Effect": "Allow", "Action": BEDROCK_ACTIONS, "Resource": profile_arn},
                {
                    "Effect": "Allow",
                    "Action": BEDROCK_ACTIONS,
                    "Resource": [
                        f"arn:aws:bedrock:{region}::foundation-model/{model_id}",
                        f"arn:aws:bedrock:::foundation-model/{model_id}",
                    ],
                    "Condition": {"StringEquals": {"bedrock:InferenceProfileArn": profile_arn}},
                },
            ],
        }
    ),
)

counters = aws.dynamodb.Table(
    "counters",
    billing_mode="PAY_PER_REQUEST",
    hash_key="counter",
    attributes=[{"name": "counter", "type": "S"}],
    ttl={"attribute_name": "expires", "enabled": True},
)
alerts = aws.sns.Topic("alerts")
limits_policy = aws.iam.RolePolicy(
    "limits",
    role=role.name,
    policy=pulumi.Output.json_dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {"Effect": "Allow", "Action": "dynamodb:UpdateItem", "Resource": counters.arn},
                {"Effect": "Allow", "Action": "sns:Publish", "Resource": alerts.arn},
            ],
        }
    ),
)
# Without a secret key, anyone can find the IP address of a hash: there are only 4 billion IPv4 addresses.
visitor_key = random.RandomPassword("visitor-key", length=32)

log_group = aws.cloudwatch.LogGroup("logs", name=f"/aws/lambda/{NAME}", retention_in_days=30)
function = aws.lambda_.Function(
    "backend",
    name=NAME,
    description=settings_mark(),
    runtime="python3.13",
    handler="run.sh",
    code=pulumi.FileArchive("backend.zip"),
    layers=[f"arn:aws:lambda:{region}:{WEB_ADAPTER_ACCOUNT}:layer:{WEB_ADAPTER_LAYER}"],
    role=role.arn,
    memory_size=1769,  # one full CPU, for a faster first request
    timeout=MODEL_TIMEOUT_SECONDS + 10,
    environment={
        "variables": {
            "AWS_LAMBDA_EXEC_WRAPPER": "/opt/bootstrap",
            "AWS_LWA_INVOKE_MODE": "response_stream",
            "COUNTERS_TABLE": counters.name,
            "ALERTS_TOPIC": alerts.arn,
            "VISITOR_KEY": visitor_key.result,
        }
    },
    # Update the function after its permissions. If they fail, the settings mark stays old and GitHub does not deploy.
    opts=pulumi.ResourceOptions(depends_on=[log_group, bedrock_policy, limits_policy]),
)
url = aws.lambda_.FunctionUrl(
    "url",
    function_name=function.name,
    authorization_type="NONE",
    invoke_mode="RESPONSE_STREAM",
    cors={
        "allow_origins": ALLOWED_ORIGINS,
        "allow_methods": ["POST"],
        "allow_headers": ["content-type"],
        "max_age": 86400,
    },
)
# A public function URL needs both permissions: https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html
aws.lambda_.Permission(
    "public-url",
    function=function.name,
    action="lambda:InvokeFunctionUrl",
    principal="*",
    function_url_auth_type="NONE",
)
aws.lambda_.Permission(
    "public-invoke",
    function=function.name,
    action="lambda:InvokeFunction",
    principal="*",
    invoked_via_function_url=True,
)

github = aws.codeconnections.Connection("github", name=f"{NAME}-github", provider_type="GitHub")
deploy_logs = aws.cloudwatch.LogGroup("deploy-logs", name=f"/aws/codebuild/{DEPLOYER}", retention_in_days=14)
deploy_role = aws.iam.Role(
    "deploy-role",
    name=DEPLOYER,
    assume_role_policy=json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": "codebuild.amazonaws.com"},
                    "Action": "sts:AssumeRole",
                    "Condition": {
                        "StringEquals": {
                            "aws:SourceAccount": account,
                            "aws:SourceArn": f"arn:aws:codebuild:{region}:{account}:project/{DEPLOYER}",
                        }
                    },
                }
            ],
        }
    ),
)
deploy_policy = aws.iam.RolePolicy(
    "deploy-policy",
    role=deploy_role.name,
    policy=pulumi.Output.json_dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": ["lambda:UpdateFunctionCode", "lambda:GetFunctionConfiguration"],
                    "Resource": function.arn,
                },
                {
                    "Effect": "Allow",
                    "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
                    "Resource": [deploy_logs.arn, pulumi.Output.concat(deploy_logs.arn, ":*")],
                },
                {
                    "Effect": "Allow",
                    "Action": [
                        "codeconnections:GetConnection",
                        "codeconnections:GetConnectionToken",
                        "codeconnections:UseConnection",
                    ],
                    "Resource": github.arn,
                },
            ],
        }
    ),
)
runner = aws.codebuild.Project(
    "runner",
    name=DEPLOYER,
    description="Runs the deploy job of .github/workflows/ci.yml",
    service_role=deploy_role.arn,
    build_timeout=10,
    artifacts={"type": "NO_ARTIFACTS"},
    environment={
        "type": "LINUX_CONTAINER",
        "compute_type": "BUILD_GENERAL1_SMALL",
        "image": "aws/codebuild/amazonlinux-x86_64-standard:5.0",
    },
    source={
        "type": "GITHUB",
        "location": "https://github.com/curiousdirection/ask-my-blog",
        "auth": {"type": "CODECONNECTIONS", "resource": github.arn},
    },
    logs_config={"cloudwatch_logs": {"group_name": deploy_logs.name}},
    opts=pulumi.ResourceOptions(depends_on=[deploy_policy]),
)
aws.codebuild.Webhook(
    "runner",
    project_name=runner.name,
    build_type="BUILD",
    filter_groups=[
        {
            "filters": [
                {"type": "EVENT", "pattern": "WORKFLOW_JOB_QUEUED"},
                {"type": "WORKFLOW_NAME", "pattern": "^CI$"},
            ]
        }
    ],
)

pulumi.export("url", url.function_url)
pulumi.export("alertsTopic", alerts.arn)
