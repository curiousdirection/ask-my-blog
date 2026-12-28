import json
import runpy
from pathlib import Path

import pulumi

PROGRAM = Path(__file__).parent.parent / "infra" / "__main__.py"


class FakeAws(pulumi.runtime.Mocks):
    def __init__(self):
        self.resources = []

    def new_resource(self, args):
        self.resources.append(args)
        return f"{args.name}-id", {"arn": f"arn:{args.name}", "result": "secret", **args.inputs}

    def call(self, args):
        return {"region": "eu-north-1", "accountId": "123456789012"}


def test_the_program_makes_the_resources():
    fake = FakeAws()
    pulumi.runtime.set_mocks(fake)

    @pulumi.runtime.test
    def run():
        runpy.run_path(str(PROGRAM))

    run()
    by_name = {r.name: r for r in fake.resources}
    statements = json.loads(by_name["bedrock"].inputs["policy"])["Statement"]
    assert statements[0]["Resource"] == (
        "arn:aws:bedrock:eu-north-1:123456789012:inference-profile/global.amazon.ergo-1.0"
    )
    assert "arn:aws:bedrock:::foundation-model/amazon.ergo-1.0" in statements[1]["Resource"]
    assert by_name["public-url"].inputs["functionUrlAuthType"] == "NONE"
    assert by_name["public-invoke"].inputs["invokedViaFunctionUrl"] is True
    actions = [s["Action"] for s in json.loads(by_name["limits"].inputs["policy"])["Statement"]]
    assert actions == ["dynamodb:UpdateItem", "sns:Publish"]
    assert by_name["counters"].inputs["ttl"] == {"attributeName": "expires", "enabled": True}
    deploy_actions = [s["Action"] for s in json.loads(by_name["deploy-policy"].inputs["policy"])["Statement"]]
    assert deploy_actions == [
        ["lambda:UpdateFunctionCode", "lambda:GetFunctionConfiguration"],
        ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
        ["codeconnections:GetConnection", "codeconnections:GetConnectionToken", "codeconnections:UseConnection"],
    ]
    trust = json.loads(by_name["deploy-role"].inputs["assumeRolePolicy"])["Statement"][0]
    assert trust["Condition"]["StringEquals"]["aws:SourceArn"] == (
        "arn:aws:codebuild:eu-north-1:123456789012:project/ask-my-blog-deploy"
    )
