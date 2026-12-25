import logging
import time
from typing import Protocol

from botocore.exceptions import BotoCoreError, ClientError

from .errors import PermanentError, TransientError
from .models import Notification

log = logging.getLogger(__name__)

PERMANENT_CODES = {
    "BadRequestException",
    "InvalidParameter",
    "InvalidParameterValue",
    "MessageRejected",
    "NotFoundException",
}


class Sender(Protocol):
    def send(self, notification: Notification) -> None: ...


class LogSender:
    def __init__(self, latency_seconds: float = 0.0):
        self._latency = latency_seconds

    def send(self, notification: Notification) -> None:
        time.sleep(self._latency)
        if notification.recipient.startswith("fail@"):
            raise TransientError("simulated provider outage")
        log.info("notification delivered", extra={"channel": notification.channel})


class AwsSender:
    def __init__(self, ses, sns, sender_address: str):
        self._ses = ses
        self._sns = sns
        self._from = sender_address

    def send(self, notification: Notification) -> None:
        try:
            if notification.channel == "email":
                self._send_email(notification)
            else:
                self._sns.publish(PhoneNumber=notification.recipient, Message=notification.message)
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in PERMANENT_CODES:
                raise PermanentError(f"provider rejected the message: {code}") from exc
            raise TransientError(f"provider call failed: {code}") from exc
        except BotoCoreError as exc:
            raise TransientError(f"provider unreachable: {type(exc).__name__}") from exc
        log.info("notification delivered", extra={"channel": notification.channel})

    def _send_email(self, notification: Notification) -> None:
        self._ses.send_email(
            FromEmailAddress=self._from,
            Destination={"ToAddresses": [notification.recipient]},
            Content={
                "Simple": {
                    "Subject": {"Data": notification.subject, "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": notification.message, "Charset": "UTF-8"}},
                }
            },
        )
