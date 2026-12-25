import boto3

NAMES = {
    "waiting": "ApproximateNumberOfMessages",
    "in flight": "ApproximateNumberOfMessagesNotVisible",
}


def main():
    sqs = boto3.client("sqs")
    for queue in ("notifications", "notifications-dlq"):
        url = sqs.get_queue_url(QueueName=queue)["QueueUrl"]
        values = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=list(NAMES.values()))[
            "Attributes"
        ]
        print(queue, {label: int(values[name]) for label, name in NAMES.items()})


if __name__ == "__main__":
    main()
