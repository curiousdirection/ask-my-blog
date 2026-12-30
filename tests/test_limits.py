from datetime import UTC, datetime, timedelta

import pytest
from botocore.exceptions import ConnectTimeoutError

from ask_my_blog.limits import LimitReached, Limits

NOW = datetime(2026, 12, 26, 16, 50, tzinfo=UTC)
IP = "203.0.113.7"


class FakeDynamoDB:
    def __init__(self):
        self.items = {}

    def update_item(self, Key, ExpressionAttributeValues, **request):
        item = self.items.setdefault(Key["counter"]["S"], {"questions": 0})
        item["questions"] += int(ExpressionAttributeValues[":one"]["N"])
        item["expires"] = int(ExpressionAttributeValues[":expires"]["N"])
        return {"Attributes": {"questions": {"N": str(item["questions"])}}}


class FakeSns:
    def __init__(self):
        self.subjects = []

    def publish(self, Subject, **request):
        self.subjects.append(Subject)


@pytest.fixture
def limits(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-north-1")
    limits = Limits("table", "topic", "secret")
    limits.dynamodb = FakeDynamoDB()
    limits.sns = FakeSns()
    return limits


def ask(limits, times, ip=IP, now=NOW):
    """Ask this many questions. Returns the code of each limit that blocked one."""
    codes = []
    for _ in range(times):
        try:
            limits.count_question(ip, now)
        except LimitReached as limit:
            codes.append(limit.code)
    return codes


def test_a_visitor_has_10_questions_per_hour(limits):
    assert ask(limits, 11) == ["visitor_limit"]
    assert ask(limits, 1, ip="203.0.113.8") == []
    assert ask(limits, 1, now=NOW + timedelta(minutes=10)) == []


def test_blocked_questions_do_not_use_up_the_day(limits):
    ask(limits, 40)
    assert limits.dynamodb.items["questions 2026-12-26"]["questions"] == 10


def test_the_site_has_100_questions_per_day_and_sends_one_email(limits):
    for visitor in range(10):
        assert ask(limits, 10, ip=f"203.0.113.{visitor}") == []
    assert ask(limits, 2, ip="203.0.113.99") == ["daily_limit"] * 2
    assert limits.sns.subjects == ["Ask my blog: daily limit reached"]
    assert ask(limits, 1, now=NOW + timedelta(days=1)) == []


def test_many_blocked_questions_send_one_email(limits):
    ask(limits, 59)
    assert limits.sns.subjects == []
    ask(limits, 20)
    assert limits.sns.subjects == ["Ask my blog: many blocked questions"]


def test_a_visitor_has_20_ratings_per_hour_and_they_do_not_use_up_questions(limits):
    for _ in range(20):
        limits.count_rating(IP, NOW)
    with pytest.raises(LimitReached, match="visitor_limit"):
        limits.count_rating(IP, NOW)
    limits.count_rating(IP, NOW + timedelta(minutes=10))
    assert ask(limits, 10) == []


def test_an_ipv6_visitor_cannot_use_the_other_addresses_of_their_network(limits):
    assert ask(limits, 10, ip="2001:db8::1") == []
    assert ask(limits, 1, ip="2001:db8:0:ff::1") == ["visitor_limit"]
    assert ask(limits, 1, ip="2001:db8:0:100::1") == []


def test_stores_no_ip_address_and_a_different_hash_each_hour(limits):
    ask(limits, 1)
    ask(limits, 1, now=NOW + timedelta(hours=1))
    items = limits.dynamodb.items
    assert len(items) == 3  # two hours and one day
    assert not any(IP in name for name in items)
    # The entry for the first hour expires when that hour ends.
    assert min(item["expires"] for item in items.values()) == datetime(2026, 12, 26, 17, tzinfo=UTC).timestamp()


def test_a_failed_email_does_not_block_the_question(limits):
    def fail(**request):
        raise ConnectTimeoutError(endpoint_url="sns")

    limits.sns.publish = fail
    for visitor in range(10):
        assert ask(limits, 10, ip=f"203.0.113.{visitor}") == []
