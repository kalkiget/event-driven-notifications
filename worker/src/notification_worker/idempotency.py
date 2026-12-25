import time
import uuid
from enum import Enum

from botocore.exceptions import ClientError


class Claim(Enum):
    ACQUIRED = "acquired"
    COMPLETED = "completed"
    BUSY = "busy"


class IdempotencyStore:
    def __init__(self, client, table_name: str, lease_seconds: int, ttl_seconds: int):
        self._client = client
        self._table = table_name
        self._lease = lease_seconds
        self._ttl = ttl_seconds

    def claim(self, key: str) -> tuple[Claim, str]:
        owner = uuid.uuid4().hex
        now = int(time.time())
        try:
            self._client.put_item(
                TableName=self._table,
                Item={
                    "id": {"S": key},
                    "state": {"S": "IN_PROGRESS"},
                    "owner": {"S": owner},
                    "lease_until": {"N": str(now + self._lease)},
                    "expires_at": {"N": str(now + self._ttl)},
                },
                ConditionExpression=(
                    "attribute_not_exists(id) OR expires_at <= :now "
                    "OR (#state = :in_progress AND lease_until <= :now)"
                ),
                ExpressionAttributeNames={"#state": "state"},
                ExpressionAttributeValues={
                    ":now": {"N": str(now)},
                    ":in_progress": {"S": "IN_PROGRESS"},
                },
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as exc:
            if not _condition_failed(exc):
                raise
            state = exc.response.get("Item", {}).get("state", {}).get("S")
            return (Claim.COMPLETED if state == "COMPLETED" else Claim.BUSY), ""
        return Claim.ACQUIRED, owner

    def complete(self, key: str, owner: str) -> None:
        self._client.update_item(
            TableName=self._table,
            Key={"id": {"S": key}},
            UpdateExpression="SET #state = :completed, expires_at = :expires REMOVE lease_until",
            ConditionExpression="#owner = :owner",
            ExpressionAttributeNames={"#state": "state", "#owner": "owner"},
            ExpressionAttributeValues={
                ":completed": {"S": "COMPLETED"},
                ":owner": {"S": owner},
                ":expires": {"N": str(int(time.time()) + self._ttl)},
            },
        )

    def release(self, key: str, owner: str) -> None:
        try:
            self._client.delete_item(
                TableName=self._table,
                Key={"id": {"S": key}},
                ConditionExpression="#owner = :owner",
                ExpressionAttributeNames={"#owner": "owner"},
                ExpressionAttributeValues={":owner": {"S": owner}},
            )
        except ClientError as exc:
            if not _condition_failed(exc):
                raise


def _condition_failed(exc: ClientError) -> bool:
    return exc.response["Error"]["Code"] == "ConditionalCheckFailedException"
