import threading
import time

import pytest
from botocore.exceptions import ClientError

from notification_worker.consumer import backoff_seconds
from notification_worker.errors import PermanentError, TransientError
from notification_worker.idempotency import Claim


def test_success_delivers_once_and_empties_the_queue(harness):
    harness.publish()
    harness.poll()
    assert len(harness.sender.sent) == 1
    assert harness.depth() == (0, 0)


def test_same_idempotency_key_is_delivered_once(harness):
    harness.publish(idempotency_key="order-1234")
    harness.publish(idempotency_key="order-1234")
    while harness.poll():
        pass
    assert len(harness.sender.sent) == 1
    assert harness.depth() == (0, 0)


def test_transient_failure_hides_the_message_then_recovers(harness):
    harness.sender.error = TransientError("provider down")
    harness.publish()
    harness.poll()
    assert harness.depth() == (0, 1)
    assert harness.poll() == 0

    harness.sender.error = None
    time.sleep(1.1)
    harness.poll()
    assert len(harness.sender.sent) == 1
    assert harness.depth() == (0, 0)


def test_repeated_failure_ends_in_the_dlq_without_blocking_others(harness):
    harness.sender.error = TransientError("provider down")
    harness.publish()
    for _ in range(3):
        assert harness.poll() == 1
        time.sleep(1.1)

    harness.sender.error = None
    harness.publish(recipient="healthy@example.com")
    harness.poll()
    assert [n.recipient for n in harness.sender.sent] == ["healthy@example.com"]
    assert harness.depth() == (0, 0)
    assert harness.depth(harness.dlq_url) == (1, 0)


@pytest.mark.parametrize("body", ["not json", "[]", '{"channel": "fax"}'])
def test_invalid_payload_goes_straight_to_the_dlq(harness, body):
    harness.publish_raw(body)
    harness.poll()
    assert harness.depth() == (0, 0)
    dead = harness.sqs.receive_message(QueueUrl=harness.dlq_url, MessageAttributeNames=["All"])[
        "Messages"
    ][0]
    assert dead["Body"] == body
    assert {"failure_reason", "request_id"} <= dead["MessageAttributes"].keys()


def test_permanent_provider_rejection_releases_the_claim(harness):
    harness.sender.error = PermanentError("address rejected")
    harness.publish(idempotency_key="order-1234")
    harness.poll()
    assert harness.depth(harness.dlq_url) == (1, 0)
    assert harness.store.claim("order-1234")[0] is Claim.ACQUIRED


def test_message_claimed_by_another_worker_is_left_alone(harness):
    harness.store.claim("order-1234")
    harness.publish(idempotency_key="order-1234")
    harness.poll()
    assert harness.sender.sent == []
    assert harness.depth() == (0, 1)


def test_delivered_message_is_deleted_when_completion_write_fails(harness, monkeypatch):
    def fail(*_):
        raise ClientError({"Error": {"Code": "InternalServerError"}}, "UpdateItem")

    monkeypatch.setattr(harness.store, "complete", fail)
    fail.__name__ = "complete"
    harness.publish()
    harness.poll()
    assert harness.depth() == (0, 0)


def test_run_drains_in_flight_work_before_stopping(harness):
    for _ in range(5):
        harness.publish()
    started = threading.Event()
    original = harness.sender.send

    def slow_send(notification):
        started.set()
        time.sleep(0.3)
        original(notification)

    harness.sender.send = slow_send
    thread = threading.Thread(target=harness.consumer.run)
    thread.start()
    assert started.wait(5)
    harness.consumer.stop()
    thread.join(5)
    assert not thread.is_alive()
    assert harness.sender.sent
    assert harness.depth()[1] == 0


def test_backoff_grows_and_is_capped():
    assert 5 <= backoff_seconds(1, 10, 300) <= 10
    assert 40 <= backoff_seconds(4, 10, 300) <= 80
    assert 150 <= backoff_seconds(12, 10, 300) <= 300
