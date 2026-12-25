import json
import re
from dataclasses import dataclass

from .errors import PermanentError

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE = re.compile(r"^\+[1-9]\d{7,14}$")
KEY = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
FIELDS = {"channel", "recipient", "subject", "message", "idempotency_key"}


@dataclass(frozen=True)
class Notification:
    channel: str
    recipient: str
    message: str
    subject: str
    idempotency_key: str

    @classmethod
    def parse(cls, body: str, message_id: str) -> "Notification":
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise PermanentError("body is not valid JSON") from exc
        if not isinstance(data, dict):
            raise PermanentError("body must be a JSON object")
        if data.keys() - FIELDS:
            raise PermanentError("body contains unknown fields")
        if any(not isinstance(value, str) or not value for value in data.values()):
            raise PermanentError("all fields must be non-empty strings")

        channel = data.get("channel")
        recipient = data.get("recipient", "")
        if channel == "email":
            valid = EMAIL.fullmatch(recipient)
        elif channel == "sms":
            valid = PHONE.fullmatch(recipient)
        else:
            raise PermanentError("channel must be email or sms")
        if not valid:
            raise PermanentError(f"recipient is not valid for channel {channel}")
        if "message" not in data:
            raise PermanentError("message is required")
        if "idempotency_key" in data and not KEY.fullmatch(data["idempotency_key"]):
            raise PermanentError("idempotency_key is not valid")

        return cls(
            channel=channel,
            recipient=recipient,
            message=data["message"],
            subject=data.get("subject", "Notification"),
            idempotency_key=data.get("idempotency_key", message_id),
        )
