"""Limits the questions and ratings per visitor, and the questions per day, with counters in DynamoDB."""

import hashlib
import hmac
import ipaddress
import logging
import os
from datetime import UTC, datetime, timedelta

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

QUESTIONS_PER_VISITOR_AND_HOUR = 10
RATINGS_PER_VISITOR_AND_HOUR = 20
QUESTIONS_PER_DAY = 100
BLOCKED_PER_DAY_BEFORE_EMAIL = 50

CONFIG = Config(retries={"total_max_attempts": 2}, connect_timeout=1, read_timeout=1)

logger = logging.getLogger(__name__)


class LimitReached(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Limits:
    def __init__(self, table: str, topic: str, visitor_key: str):
        self.table = table
        self.topic = topic
        self.visitor_key = visitor_key
        self.dynamodb = boto3.client("dynamodb", config=CONFIG)
        self.sns = boto3.client("sns", config=CONFIG)

    @classmethod
    def from_environment(cls) -> "Limits":
        return cls(os.environ["COUNTERS_TABLE"], os.environ["ALERTS_TOPIC"], os.environ["VISITOR_KEY"])

    def count_question(self, ip: str, now: datetime | None = None) -> None:
        """Count a question, or raise LimitReached if the visitor or the site has no questions left."""
        now = now or datetime.now(UTC)
        hour = now.replace(minute=0, second=0, microsecond=0)
        day = hour.replace(hour=0)
        day_end = day + timedelta(days=1)
        if self._add_one(self._visitor(ip, hour), hour + timedelta(hours=1)) > QUESTIONS_PER_VISITOR_AND_HOUR:
            blocked = self._add_one(f"blocked {day:%Y-%m-%d}", day_end)
            if blocked == BLOCKED_PER_DAY_BEFORE_EMAIL:
                self._email(
                    "Ask my blog: many blocked questions",
                    f"The visitor limit blocked {blocked} questions today. This can be a bot. "
                    "You get this email at most once per day.",
                )
            raise LimitReached("visitor_limit")
        questions = self._add_one(f"questions {day:%Y-%m-%d}", day_end)
        if questions > QUESTIONS_PER_DAY:
            raise LimitReached("daily_limit")
        if questions == QUESTIONS_PER_DAY:
            self._email(
                "Ask my blog: daily limit reached",
                f"The question box got {questions} questions today. It is closed until midnight UTC.",
            )

    def count_rating(self, ip: str, now: datetime | None = None) -> None:
        """Count a rating, or raise LimitReached if the visitor has no ratings left."""
        now = now or datetime.now(UTC)
        hour = now.replace(minute=0, second=0, microsecond=0)
        ratings = self._add_one(f"ratings {self._visitor(ip, hour)}", hour + timedelta(hours=1))
        if ratings > RATINGS_PER_VISITOR_AND_HOUR:
            raise LimitReached("visitor_limit")

    def _visitor(self, ip: str, hour: datetime) -> str:
        address = ipaddress.ip_address(ip)
        if address.version == 6:
            # One home can have a whole /56 network, so a visitor could use a new address for each question.
            address = ipaddress.ip_network((address, 56), strict=False)
        # The hour makes the hash different each hour, so the table does not show that a visitor came back.
        return hmac.new(self.visitor_key.encode(), f"{hour.isoformat()} {address}".encode(), hashlib.sha256).hexdigest()

    def _add_one(self, counter: str, expires: datetime) -> int:
        # DynamoDB can delete expired items days late, so each counter name is for one hour or one day only.
        # One request adds 1 and returns the new number, so two questions at the same time cannot get the same number.
        result = self.dynamodb.update_item(
            TableName=self.table,
            Key={"counter": {"S": counter}},
            UpdateExpression="SET expires = :expires ADD questions :one",
            ExpressionAttributeValues={":expires": {"N": str(int(expires.timestamp()))}, ":one": {"N": "1"}},
            ReturnValues="UPDATED_NEW",
        )
        return int(result["Attributes"]["questions"]["N"])

    def _email(self, subject: str, message: str) -> None:
        try:
            self.sns.publish(TopicArn=self.topic, Subject=subject, Message=message)
        except (BotoCoreError, ClientError):
            logger.exception("The email was not sent")
