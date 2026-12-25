import argparse
import json
import uuid

import boto3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--recipient", default="user@example.com")
    args = parser.parse_args()

    sqs = boto3.client("sqs")
    queue_url = sqs.get_queue_url(QueueName="notifications")["QueueUrl"]
    for number in range(args.count):
        body = {
            "channel": "email",
            "recipient": args.recipient,
            "subject": "Local test",
            "message": f"message {number + 1}",
        }
        sqs.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps(body),
            MessageAttributes={
                "request_id": {"DataType": "String", "StringValue": str(uuid.uuid4())}
            },
        )
    print(f"published {args.count}")


if __name__ == "__main__":
    main()
