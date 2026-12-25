import logging
import os
import signal

import boto3
from botocore.config import Config as BotoConfig

from . import health, logs
from .config import Config
from .consumer import Consumer
from .idempotency import IdempotencyStore
from .senders import AwsSender, LogSender, Sender

log = logging.getLogger(__name__)


def build_sender(config: Config, session, client_config: BotoConfig) -> Sender:
    if config.delivery_mode == "log":
        return LogSender(config.simulated_latency_seconds)
    return AwsSender(
        session.client("sesv2", config=client_config),
        session.client("sns", config=client_config),
        config.ses_sender,
    )


def main() -> None:
    logs.configure(os.environ.get("LOG_LEVEL", "INFO"))
    config = Config.from_env()
    session = boto3.session.Session(region_name=config.region)
    short = BotoConfig(
        connect_timeout=3,
        read_timeout=5,
        retries={"mode": "standard", "total_max_attempts": 2},
        max_pool_connections=config.concurrency,
    )
    polling = BotoConfig(
        connect_timeout=3,
        read_timeout=config.wait_time_seconds + 5,
        retries={"mode": "standard", "total_max_attempts": 2},
        max_pool_connections=config.concurrency,
    )
    store = IdempotencyStore(
        session.client("dynamodb", config=short),
        config.table_name,
        config.lease_seconds,
        config.idempotency_ttl_seconds,
    )
    consumer = Consumer(
        config,
        session.client("sqs", config=polling),
        store,
        build_sender(config, session, short),
        heartbeat=health.beat,
    )

    def shutdown(signum, _frame) -> None:
        log.info("shutdown requested", extra={"signal": signal.Signals(signum).name})
        consumer.stop()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    log.info("worker started", extra={"delivery_mode": config.delivery_mode})
    consumer.run()
    log.info("worker stopped")


if __name__ == "__main__":
    main()
