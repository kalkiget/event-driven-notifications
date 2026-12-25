data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

data "aws_region" "current" {}

locals {
  sends_through_aws = var.delivery_mode == "aws"
  ses_arn_prefix    = "arn:${data.aws_partition.current.partition}:ses:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}"
}

data "aws_iam_policy_document" "assume_pod_identity" {
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]

    principals {
      type        = "Service"
      identifiers = ["pods.eks.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "worker" {
  statement {
    sid = "ConsumeQueue"
    actions = [
      "sqs:ChangeMessageVisibility",
      "sqs:DeleteMessage",
      "sqs:ReceiveMessage",
    ]
    resources = [var.queue_arn]
  }

  statement {
    sid       = "RejectToDlq"
    actions   = ["sqs:SendMessage"]
    resources = [var.dlq_arn]
  }

  statement {
    sid = "TrackIdempotency"
    actions = [
      "dynamodb:DeleteItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
    ]
    resources = [var.table_arn]
  }

  dynamic "statement" {
    for_each = local.sends_through_aws ? [1] : []

    content {
      sid     = "SendEmail"
      actions = ["ses:SendEmail"]
      resources = [
        "${local.ses_arn_prefix}:identity/*",
        "${local.ses_arn_prefix}:configuration-set/*",
      ]

      condition {
        test     = "StringEquals"
        variable = "ses:FromAddress"
        values   = [var.ses_sender]
      }
    }
  }

  dynamic "statement" {
    for_each = local.sends_through_aws ? [1] : []

    content {
      sid           = "SendSms"
      actions       = ["sns:Publish"]
      not_resources = ["arn:${data.aws_partition.current.partition}:sns:*:*:*"]
    }
  }
}

data "aws_iam_policy_document" "keda" {
  statement {
    actions   = ["sqs:GetQueueAttributes"]
    resources = [var.queue_arn]
  }
}

resource "aws_iam_role" "worker" {
  name               = "${var.name}-worker"
  assume_role_policy = data.aws_iam_policy_document.assume_pod_identity.json
}

resource "aws_iam_role_policy" "worker" {
  name   = "worker"
  role   = aws_iam_role.worker.id
  policy = data.aws_iam_policy_document.worker.json
}

resource "aws_eks_pod_identity_association" "worker" {
  cluster_name    = var.cluster_name
  namespace       = "notifications"
  service_account = "notification-worker"
  role_arn        = aws_iam_role.worker.arn
}

resource "aws_iam_role" "keda" {
  name               = "${var.name}-keda"
  assume_role_policy = data.aws_iam_policy_document.assume_pod_identity.json
}

resource "aws_iam_role_policy" "keda" {
  name   = "read-queue-depth"
  role   = aws_iam_role.keda.id
  policy = data.aws_iam_policy_document.keda.json
}

resource "aws_eks_pod_identity_association" "keda" {
  cluster_name    = var.cluster_name
  namespace       = "keda"
  service_account = "keda-operator"
  role_arn        = aws_iam_role.keda.arn
}
