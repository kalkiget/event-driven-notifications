# Event-driven notifications on AWS

A notification service that accepts requests over HTTP, queues them in Amazon SQS and processes them with Python workers on Amazon EKS. KEDA watches the queue and changes the number of workers with it: zero pods when the queue is empty, up to 20 when a backlog builds.

A message that keeps failing is retried with growing delays, then moved to a dead letter queue so the rest of the queue keeps moving.

## Architecture

```mermaid
flowchart LR
  client[Client] -->|POST /v1/notifications| api[API Gateway]
  api -->|SendMessage| queue[(SQS queue)]
  subgraph eks[Amazon EKS]
    keda[KEDA]
    workers[Worker pods, 0 to 20]
  end
  queue -->|queue depth| keda
  keda -->|scales| workers
  queue -->|messages| workers
  workers -->|claim and complete| table[(DynamoDB)]
  workers -->|email or SMS| provider[Amazon SES and SNS]
  queue -->|after 5 failed attempts| dlq[(Dead letter queue)]
  workers -->|invalid messages| dlq
  dlq --> alarm[CloudWatch alarm]
```

API Gateway writes to SQS directly, so there is no web server or Lambda function between the client and the queue. It checks the API key, applies rate limits and validates the body against [`api/notification.schema.json`](api/notification.schema.json). The client gets a `202` as soon as SQS has the message. Delivery happens later.

## Repository layout

```text
.
├── api/                    JSON schema shared by API Gateway and the tests
├── worker/                 Python consumer, Dockerfile and tests
├── k8s/
│   ├── base/               Deployment, ScaledObject and related manifests
│   └── overlays/aws/       Values filled in from Terraform outputs
├── terraform/
│   └── modules/
│       ├── network/        VPC, subnets, NAT gateway, gateway endpoints
│       ├── queue/          SQS queue, DLQ and redrive policy
│       ├── api/            REST API, validation, API key, throttling
│       ├── eks/            EKS Auto Mode cluster
│       ├── workload_identity/  IAM roles for the worker and KEDA
│       └── observability/  Alarms and dashboard
├── local/                  Docker Compose stack with an AWS emulator
├── scripts/                Deploy, test, watch, redrive, destroy
└── .github/workflows/      CI
```

## Try it locally

This needs only Docker. It runs the worker against [Moto](https://github.com/getmoto/moto), which emulates SQS and DynamoDB. API Gateway and KEDA are not part of the local stack, so you scale workers by hand here.

```bash
docker compose -f local/compose.yaml up --build -d --scale worker=3
docker compose -f local/compose.yaml run --rm publish --count 50
docker compose -f local/compose.yaml run --rm publish --recipient fail@example.com
docker compose -f local/compose.yaml run --rm status
docker compose -f local/compose.yaml logs -f worker
docker compose -f local/compose.yaml down
```

In `log` delivery mode, any address starting with `fail@` triggers a simulated provider outage. After up to a minute of retries, `status` shows that message in the DLQ and the other 50 gone from the queue.

## Deploy to AWS

You need Terraform 1.9 or later, AWS CLI v2, Docker, kubectl, Helm, Git and jq, plus AWS credentials that can create the resources above.

> The EKS control plane and the NAT gateway are billed by the hour, even with zero workers running. Run `./scripts/destroy.sh` when you finish.

```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
```

Edit `terraform.tfvars` and set `cluster_public_access_cidrs` to your own IP address. If the AWS account already has an API Gateway logging role in this region, set `manage_api_gateway_account` to `false`.

```bash
./scripts/deploy.sh
```

The script applies Terraform (and asks before changing anything), pushes the worker image to ECR, installs KEDA and deploys the manifests. Terraform state is stored locally. Add a remote backend before sharing the project with a team.

### Send a notification

```bash
./scripts/send.sh user@example.com "Your order has shipped"
```

```json
{"status":"accepted","request_id":"5f0c1b0e-6d2f-4a53-9d0e-0f7f8f1f2a11"}
```

The worker logs the same `request_id`, so you can follow one request from the API access log to delivery.

| Field | Required | Notes |
|---|---|---|
| `channel` | yes | `email` or `sms` |
| `recipient` | yes | Email address, or a phone number such as `+251911000000` |
| `message` | yes | Up to 10,000 characters |
| `subject` | no | Used for email |
| `idempotency_key` | no | Requests with the same key are delivered once within 24 hours |

By default the worker only logs deliveries. To send real messages, set `delivery_mode = "aws"` and `ses_sender` to an address you have verified in SES, then deploy again. New SES and SNS accounts start in a sandbox that limits who can receive messages.

## Watch it scale

Run these in two terminals:

```bash
./scripts/watch.sh
./scripts/load-test.sh 1000
```

`watch.sh` prints queue depth, DLQ depth and worker count every five seconds. Each message takes two seconds in the default setup, which gives the backlog time to build. The first pods can take a few minutes if EKS has to add a node.

KEDA checks the queue every 10 seconds and aims for one pod per 10 messages. In-flight messages count towards that total. Without them, KEDA would see an empty queue and remove pods that are still working. The last pod goes away 60 seconds after the queue is empty.

The settings are in [`k8s/base/scaled-object.yaml`](k8s/base/scaled-object.yaml). If KEDA cannot read the queue three times in a row, it falls back to two workers.

## What happens when something fails

| Failure | Response |
|---|---|
| Provider timeout or throttling | The worker hides the message for 5 to 10 seconds, then doubles the range on each attempt |
| Five failed attempts | SQS moves the message to the DLQ |
| Malformed message or rejected recipient | The worker sends it to the DLQ at once with a `failure_reason`, because a retry would not help |
| Worker crash | The message reappears when its 60 second visibility timeout ends, and another worker takes it |
| Pod removed during scale-down | The worker stops polling and finishes its current batch, with up to 75 seconds to do so |
| SQS delivers a message twice | The DynamoDB record shows it was already handled, and the worker deletes the copy |
| SQS rejects the API call | The client gets a `502` and can retry |

To see the DLQ in action, send a message that always fails:

```bash
./scripts/send.sh fail@example.com "This will not arrive"
```

It takes one to three minutes to use up its attempts. The CloudWatch alarm fires once the message lands in the DLQ. After you fix the cause, send everything in the DLQ back to the main queue:

```bash
./scripts/redrive-dlq.sh
```

### Limits of the duplicate protection

Delivery is at least once. If a worker crashes after SES accepts an email but before DynamoDB records it, the next worker sends the email again. SES and SNS have no idempotency token that would close this gap.

## Design choices

- **SQS standard queue.** Notifications do not need strict ordering. FIFO would add throughput limits and let one failing message hold up its group.
- **EKS Auto Mode.** KEDA adds pods, but pods need nodes. Auto Mode adds and removes EC2 capacity without a separate autoscaler to install.
- **EKS Pod Identity.** The worker and KEDA have separate IAM roles and no stored credentials. KEDA can read queue attributes and nothing else.
- **One NAT gateway.** This keeps the cost down. If its Availability Zone fails, workers lose outbound access, so production should have one per zone.
- **API key.** It identifies the client for rate limiting. For a public product, use Amazon Cognito or a JWT authorizer.

## Tests

```bash
cd worker
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pytest
```

The tests run the consumer against emulated SQS and DynamoDB. They cover retries, the DLQ, duplicates, worker crashes and shutdown. CI also validates the Terraform, renders the manifests, builds the image and runs ShellCheck.

## Clean up

```bash
./scripts/destroy.sh
```
