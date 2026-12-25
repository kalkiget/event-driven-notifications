module "network" {
  source = "./modules/network"

  name   = var.name
  region = var.region
}

module "queue" {
  source = "./modules/queue"

  name                       = var.name
  visibility_timeout_seconds = var.visibility_timeout_seconds
  max_receive_count          = var.max_receive_count
}

module "api" {
  source = "./modules/api"

  name                   = var.name
  region                 = var.region
  queue_name             = module.queue.queue_name
  queue_arn              = module.queue.queue_arn
  request_schema         = file("${path.root}/../api/notification.schema.json")
  rate_limit             = var.api_rate_limit
  burst_limit            = var.api_burst_limit
  manage_account_logging = var.manage_api_gateway_account
}

module "eks" {
  source = "./modules/eks"

  name                = var.name
  kubernetes_version  = var.kubernetes_version
  subnet_ids          = module.network.private_subnet_ids
  public_access_cidrs = var.cluster_public_access_cidrs
}

module "workload_identity" {
  source = "./modules/workload_identity"

  name          = var.name
  cluster_name  = module.eks.cluster_name
  queue_arn     = module.queue.queue_arn
  dlq_arn       = module.queue.dlq_arn
  table_arn     = aws_dynamodb_table.idempotency.arn
  delivery_mode = var.delivery_mode
  ses_sender    = var.ses_sender
}

module "observability" {
  source = "./modules/observability"

  name        = var.name
  region      = var.region
  queue_name  = module.queue.queue_name
  dlq_name    = module.queue.dlq_name
  api_name    = module.api.api_name
  api_stage   = module.api.stage_name
  alarm_email = var.alarm_email
}

resource "aws_dynamodb_table" "idempotency" {
  name         = "${var.name}-idempotency"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"

  attribute {
    name = "id"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

resource "aws_ecr_repository" "worker" {
  name                 = "${var.name}-worker"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "worker" {
  repository = aws_ecr_repository.worker.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the ten newest images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}
