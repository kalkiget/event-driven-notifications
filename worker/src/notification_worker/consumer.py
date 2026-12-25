import logging
import random
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from botocore.exceptions import BotoCoreError, ClientError

from .config import Config
from .errors import PermanentError
from .idempotency import Claim, IdempotencyStore
from .models import Notification
from .senders import Sender

log = logging.getLogger(__name__)

RECEIVE_ERROR_PAUSE_SECONDS = 5


def backoff_seconds(receive_count: int, base: int, maximum: int) -> int:
    ceiling = min(maximum, base * 2 ** (receive_count - 1))
    return max(1, round(random.uniform(ceiling / 2, ceiling)))


class Consumer:
    def __init__(
        self,
        config: Config,
        sqs,
        store: IdempotencyStore,
        sender: Sender,
        heartbeat: Callable[[], None] = lambda: None,
    ):
        self._config = config
        self._sqs = sqs
        self._store = store
        self._sender = sender
        self._heartbeat = heartbeat
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        with ThreadPoolExecutor(max_workers=self._config.concurrency) as pool:
            while not self._stop.is_set():
                self._heartbeat()
                try:
                    messages = self.receive()
                except (BotoCoreError, ClientError):
                    log.exception("receive failed")
                    self._stop.wait(RECEIVE_ERROR_PAUSE_SECONDS)
                    continue
                list(pool.map(self.handle, messages))

    def receive(self) -> list[dict]:
        response = self._sqs.receive_message(
            QueueUrl=self._config.queue_url,
            MaxNumberOfMessages=self._config.concurrency,
            WaitTimeSeconds=self._config.wait_time_seconds,
            VisibilityTimeout=self._config.visibility_timeout_seconds,
            MessageSystemAttributeNames=["ApproximateReceiveCount"],
            MessageAttributeNames=["All"],
        )
        return response.get("Messages", [])

    def handle(self, message: dict) -> None:
        receive_count = int(message["Attributes"]["ApproximateReceiveCount"])
        context = {
            "message_id": message["MessageId"],
            "request_id": _request_id(message),
            "receive_count": receive_count,
        }
        try:
            self._process(message, context)
        except PermanentError as exc:
            log.error("message rejected", extra={**context, "reason": str(exc)})
            self._guard(self._reject, message, str(exc), context=context)
        except Exception as exc:
            log.warning("message failed", extra={**context, "reason": str(exc)}, exc_info=True)
            self._guard(self._retry_later, message, receive_count, context=context)

    def _process(self, message: dict, context: dict) -> None:
        notification = Notification.parse(message["Body"], message["MessageId"])
        key = notification.idempotency_key
        claim, owner = self._store.claim(key)

        if claim is Claim.COMPLETED:
            log.info("duplicate skipped", extra=context)
            self._delete(message)
            return
        if claim is Claim.BUSY:
            log.info("already in progress elsewhere", extra=context)
            self._hide(message, self._config.lease_seconds)
            return

        try:
            self._sender.send(notification)
        except Exception:
            self._guard(self._store.release, key, owner, context=context)
            raise
        self._guard(self._store.complete, key, owner, context=context)
        self._delete(message)
        log.info("message processed", extra=context)

    def _retry_later(self, message: dict, receive_count: int) -> None:
        if receive_count >= self._config.max_receive_count:
            self._hide(message, 0)
            return
        delay = backoff_seconds(
            receive_count, self._config.backoff_base_seconds, self._config.backoff_max_seconds
        )
        self._hide(message, delay)

    def _reject(self, message: dict, reason: str) -> None:
        attributes = {
            name: {"DataType": value["DataType"], "StringValue": value["StringValue"]}
            for name, value in message.get("MessageAttributes", {}).items()
            if "StringValue" in value
        }
        attributes["failure_reason"] = {"DataType": "String", "StringValue": reason}
        self._sqs.send_message(
            QueueUrl=self._config.dlq_url,
            MessageBody=message["Body"],
            MessageAttributes=attributes,
        )
        self._delete(message)

    def _hide(self, message: dict, seconds: int) -> None:
        self._sqs.change_message_visibility(
            QueueUrl=self._config.queue_url,
            ReceiptHandle=message["ReceiptHandle"],
            VisibilityTimeout=seconds,
        )

    def _delete(self, message: dict) -> None:
        self._sqs.delete_message(
            QueueUrl=self._config.queue_url, ReceiptHandle=message["ReceiptHandle"]
        )

    def _guard(self, action: Callable, *args, context: dict) -> None:
        try:
            action(*args)
        except (BotoCoreError, ClientError):
            log.exception("follow-up call failed", extra={**context, "action": action.__name__})


def _request_id(message: dict) -> str:
    return message.get("MessageAttributes", {}).get("request_id", {}).get("StringValue", "")
