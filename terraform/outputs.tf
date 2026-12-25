output "region" {
  value = var.region
}

output "api_url" {
  value = module.api.url
}

output "api_key" {
  value     = module.api.api_key
  sensitive = true
}

output "cluster_name" {
  value = module.eks.cluster_name
}

output "ecr_repository_url" {
  value = aws_ecr_repository.worker.repository_url
}

output "queue_url" {
  value = module.queue.queue_url
}

output "queue_arn" {
  value = module.queue.queue_arn
}

output "dlq_url" {
  value = module.queue.dlq_url
}

output "dlq_arn" {
  value = module.queue.dlq_arn
}

output "table_name" {
  value = aws_dynamodb_table.idempotency.name
}

output "visibility_timeout_seconds" {
  value = var.visibility_timeout_seconds
}

output "max_receive_count" {
  value = var.max_receive_count
}

output "delivery_mode" {
  value = var.delivery_mode
}

output "ses_sender" {
  value = var.ses_sender
}
