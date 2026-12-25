import json
import time

import boto3
from botocore.exceptions import EndpointConnectionError

QUEUE = "notifications"
TABLE = "notifications-idempotency"


def wait_for_endpoint(sqs, attempts=30):
    for _ in range(attempts):
        try:
            sqs.list_queues()
            return
        except EndpointConnectionError:
            time.sleep(1)
    raise SystemExit("AWS emulator did not start")


def main():
    sqs = boto3.client("sqs")
    dynamodb = boto3.client("dynamodb")
    wait_for_endpoint(sqs)

    dlq_url = sqs.create_queue(QueueName=f"{QUEUE}-dlq")["QueueUrl"]
    dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])["Attributes"][
        "QueueArn"
    ]
    sqs.create_queue(
        QueueName=QUEUE,
        Attributes={
            "VisibilityTimeout": "60",
            "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": 5}),
        },
    )
    if TABLE not in dynamodb.list_tables()["TableNames"]:
        dynamodb.create_table(
            TableName=TABLE,
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
    print("queues and table are ready")


if __name__ == "__main__":
    main()
