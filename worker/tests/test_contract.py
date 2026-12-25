import json
from pathlib import Path

import pytest
from jsonschema import Draft4Validator

from notification_worker.config import Config
from notification_worker.errors import PermanentError
from notification_worker.models import FIELDS, Notification

SCHEMA = json.loads((Path(__file__).parents[2] / "api" / "notification.schema.json").read_text())
REQUIRED = {"QUEUE_URL": "q", "DLQ_URL": "d", "TABLE_NAME": "t", "AWS_REGION": "us-east-1"}


def test_schema_is_valid_and_matches_worker_fields():
    Draft4Validator.check_schema(SCHEMA)
    assert set(SCHEMA["properties"]) == FIELDS


@pytest.mark.parametrize(
    "payload",
    [
        {"channel": "email", "recipient": "user@example.com", "message": "hi", "subject": "Hello"},
        {"channel": "sms", "recipient": "+251911000000", "message": "hi"},
    ],
)
def test_payload_accepted_by_api_is_accepted_by_worker(payload):
    assert Draft4Validator(SCHEMA).is_valid(payload)
    assert Notification.parse(json.dumps(payload), "message-1").idempotency_key == "message-1"


@pytest.mark.parametrize(
    "payload",
    [
        {"channel": "email", "recipient": "not-an-address", "message": "hi"},
        {"channel": "sms", "recipient": "0911000000", "message": "hi"},
    ],
)
def test_worker_checks_recipient_format_that_the_schema_does_not(payload):
    assert Draft4Validator(SCHEMA).is_valid(payload)
    with pytest.raises(PermanentError):
        Notification.parse(json.dumps(payload), "message-1")


def test_config_rejects_aws_delivery_without_a_sender():
    with pytest.raises(ValueError):
        Config.from_env({**REQUIRED, "DELIVERY_MODE": "aws"})
    assert Config.from_env(REQUIRED).delivery_mode == "log"
