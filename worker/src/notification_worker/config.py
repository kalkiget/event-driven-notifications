import os
from collections.abc import Mapping
from dataclasses import dataclass

DELIVERY_MODES = ("log", "aws")


@dataclass(frozen=True)
class Config:
    queue_url: str
    dlq_url: str
    table_name: str
    region: str
    delivery_mode: str = "log"
    ses_sender: str = ""
    concurrency: int = 5
    wait_time_seconds: int = 20
    visibility_timeout_seconds: int = 60
    max_receive_count: int = 5
    backoff_base_seconds: int = 10
    backoff_max_seconds: int = 300
    idempotency_ttl_seconds: int = 86400
    simulated_latency_seconds: float = 0.0

    def __post_init__(self) -> None:
        if self.delivery_mode not in DELIVERY_MODES:
            raise ValueError(f"DELIVERY_MODE must be one of {DELIVERY_MODES}")
        if self.delivery_mode == "aws" and not self.ses_sender:
            raise ValueError("SES_SENDER is required when DELIVERY_MODE is aws")
        if not 1 <= self.concurrency <= 10:
            raise ValueError("CONCURRENCY must be between 1 and 10")
        if not 0 <= self.wait_time_seconds <= 20:
            raise ValueError("WAIT_TIME_SECONDS must be between 0 and 20")
        if self.simulated_latency_seconds >= self.lease_seconds:
            raise ValueError("SIMULATED_LATENCY_SECONDS must be shorter than the lease")

    @property
    def lease_seconds(self) -> int:
        return max(1, self.visibility_timeout_seconds - 5)

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Config":
        return cls(
            queue_url=env["QUEUE_URL"],
            dlq_url=env["DLQ_URL"],
            table_name=env["TABLE_NAME"],
            region=env["AWS_REGION"],
            delivery_mode=env.get("DELIVERY_MODE", "log"),
            ses_sender=env.get("SES_SENDER", ""),
            concurrency=int(env.get("CONCURRENCY", "5")),
            wait_time_seconds=int(env.get("WAIT_TIME_SECONDS", "20")),
            visibility_timeout_seconds=int(env.get("VISIBILITY_TIMEOUT_SECONDS", "60")),
            max_receive_count=int(env.get("MAX_RECEIVE_COUNT", "5")),
            backoff_base_seconds=int(env.get("BACKOFF_BASE_SECONDS", "10")),
            backoff_max_seconds=int(env.get("BACKOFF_MAX_SECONDS", "300")),
            idempotency_ttl_seconds=int(env.get("IDEMPOTENCY_TTL_SECONDS", "86400")),
            simulated_latency_seconds=float(env.get("SIMULATED_LATENCY_SECONDS", "0")),
        )
