import json
import uuid

import boto3
import pytest
from moto import mock_aws

from notification_worker.config import Config
from notification_worker.consumer import Consumer
from notification_worker.idempotency import IdempotencyStore

REGION = "us-east-1"


class RecordingSender:
    def __init__(self):
        self.sent = []
        self.error = None

    def send(self, notification):
        if self.error:
            raise self.error
        self.sent.append(notification)


class Harness:
    def __init__(self):
        self.sqs = boto3.client("sqs", region_name=REGION)
        self.dynamodb = boto3.client("dynamodb", region_name=REGION)
        self.dlq_url = self.sqs.create_queue(QueueName="test-dlq")["QueueUrl"]
        dlq_arn = self.sqs.get_queue_attributes(QueueUrl=self.dlq_url, AttributeNames=["QueueArn"])[
            "Attributes"
        ]["QueueArn"]
        self.queue_url = self.sqs.create_queue(
            QueueName="test",
            Attributes={
                "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": 3})
            },
        )["QueueUrl"]
        self.dynamodb.create_table(
            TableName="test",
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        self.config = Config(
            queue_url=self.queue_url,
            dlq_url=self.dlq_url,
            table_name="test",
            region=REGION,
            wait_time_seconds=0,
            max_receive_count=3,
            backoff_base_seconds=1,
            backoff_max_seconds=1,
        )
        self.store = IdempotencyStore(self.dynamodb, "test", self.config.lease_seconds, 3600)
        self.sender = RecordingSender()
        self.consumer = Consumer(self.config, self.sqs, self.store, self.sender)

    def publish(self, **overrides):
        body = {"channel": "email", "recipient": "user@example.com", "message": "hello"}
        body.update(overrides)
        return self.publish_raw(json.dumps(body))

    def publish_raw(self, body):
        return self.sqs.send_message(
            QueueUrl=self.queue_url,
            MessageBody=body,
            MessageAttributes={
                "request_id": {"DataType": "String", "StringValue": uuid.uuid4().hex}
            },
        )["MessageId"]

    def poll(self):
        messages = self.consumer.receive()
        for message in messages:
            self.consumer.handle(message)
        return len(messages)

    def depth(self, url=None):
        names = ["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"]
        attributes = self.sqs.get_queue_attributes(
            QueueUrl=url or self.queue_url, AttributeNames=names
        )["Attributes"]
        return tuple(int(attributes[name]) for name in names)


@pytest.fixture
def harness(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        yield Harness()
