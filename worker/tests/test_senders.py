from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from notification_worker.errors import PermanentError, TransientError
from notification_worker.models import Notification
from notification_worker.senders import AwsSender, LogSender

EMAIL = Notification("email", "user@example.com", "hello", "Subject", "key-0001")
SMS = Notification("sms", "+251911000000", "hello", "Subject", "key-0002")


def test_routes_each_channel_to_its_service():
    ses, sns = Mock(), Mock()
    sender = AwsSender(ses, sns, "from@example.com")
    sender.send(EMAIL)
    sender.send(SMS)
    assert ses.send_email.call_args.kwargs["Destination"] == {"ToAddresses": ["user@example.com"]}
    sns.publish.assert_called_once_with(PhoneNumber="+251911000000", Message="hello")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ClientError({"Error": {"Code": "MessageRejected"}}, "SendEmail"), PermanentError),
        (ClientError({"Error": {"Code": "TooManyRequestsException"}}, "SendEmail"), TransientError),
        (ReadTimeoutError(endpoint_url="https://ses"), TransientError),
    ],
)
def test_classifies_provider_errors(error, expected):
    ses = Mock()
    ses.send_email.side_effect = error
    with pytest.raises(expected):
        AwsSender(ses, Mock(), "from@example.com").send(EMAIL)


def test_log_sender_can_simulate_an_outage():
    with pytest.raises(TransientError):
        LogSender().send(Notification("email", "fail@example.com", "x", "x", "key-0003"))
