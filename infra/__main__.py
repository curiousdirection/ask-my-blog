"""The AWS resources of the question box backend."""

import json

import pulumi
import pulumi_aws as aws
import pulumi_random as random

from ask_my_blog.answer import DEFAULT_MODEL
from ask_my_blog.backend import ALLOWED_ORIGINS, MODEL_TIMEOUT_SECONDS

NAME = "ask-my-blog"

config = pulumi.Config()
email = config.require("email")
reserved_concurrency = config.get_int("reservedConcurrency")
if reserved_concurrency is None:
    pulumi.log.warn("reservedConcurrency is not set: only the account limit stops many calls at the same time.")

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
aws.iam.RolePolicy(
    "bedrock",
    role=role.name,
    policy=json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {"Effect": "Allow", "Action": "bedrock:InvokeModel", "Resource": profile_arn},
                {
                    "Effect": "Allow",
                    "Action": "bedrock:InvokeModel",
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
aws.sns.TopicSubscription("email", topic=alerts.arn, protocol="email", endpoint=email)
aws.iam.RolePolicy(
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
    runtime="python3.13",
    handler="ask_my_blog.backend.handler",
    code=pulumi.FileArchive("build"),
    role=role.arn,
    memory_size=1769,  # one full CPU, for a faster first request
    timeout=MODEL_TIMEOUT_SECONDS + 10,
    reserved_concurrent_executions=reserved_concurrency,
    environment={
        "variables": {
            "COUNTERS_TABLE": counters.name,
            "ALERTS_TOPIC": alerts.arn,
            "VISITOR_KEY": visitor_key.result,
        }
    },
    opts=pulumi.ResourceOptions(depends_on=[log_group]),
)
url = aws.lambda_.FunctionUrl(
    "url",
    function_name=function.name,
    authorization_type="NONE",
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

aws.budgets.Budget(
    "budget",
    budget_type="COST",
    limit_amount=str(config.get_float("budgetUsd") or 5),
    limit_unit="USD",
    time_unit="MONTHLY",
    # By default a budget counts the cost after credits, so on the free plan it stays at $0 and sends no alert.
    metrics="UnblendedCost",
    filter_expression={"not_": {"dimensions": {"key": "RECORD_TYPE", "values": ["Credit", "Refund"]}}},
    notifications=[
        {
            "comparison_operator": "GREATER_THAN",
            "notification_type": "ACTUAL",
            "threshold": threshold,
            "threshold_type": "PERCENTAGE",
            "subscriber_email_addresses": [email],
        }
        for threshold in (50, 100)
    ],
)

pulumi.export("url", url.function_url)
