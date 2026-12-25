from notification_worker.idempotency import Claim, IdempotencyStore


def test_claim_lifecycle(harness):
    claim, owner = harness.store.claim("key-0001")
    assert claim is Claim.ACQUIRED
    assert harness.store.claim("key-0001")[0] is Claim.BUSY
    harness.store.complete("key-0001", owner)
    assert harness.store.claim("key-0001")[0] is Claim.COMPLETED


def test_expired_lease_can_be_taken_over(harness):
    crashed = IdempotencyStore(harness.dynamodb, "test", lease_seconds=0, ttl_seconds=3600)
    crashed.claim("key-0001")
    assert harness.store.claim("key-0001")[0] is Claim.ACQUIRED


def test_stale_owner_cannot_release_a_newer_claim(harness):
    crashed = IdempotencyStore(harness.dynamodb, "test", lease_seconds=0, ttl_seconds=3600)
    _, stale_owner = crashed.claim("key-0001")
    harness.store.claim("key-0001")
    crashed.release("key-0001", stale_owner)
    assert harness.store.claim("key-0001")[0] is Claim.BUSY


def test_expired_record_is_reusable_before_ttl_cleanup(harness):
    expired = IdempotencyStore(harness.dynamodb, "test", lease_seconds=60, ttl_seconds=0)
    _, owner = expired.claim("key-0001")
    expired.complete("key-0001", owner)
    assert harness.store.claim("key-0001")[0] is Claim.ACQUIRED
