output "url" {
  value = "${aws_api_gateway_stage.this.invoke_url}/${aws_api_gateway_resource.notifications.path_part}"
}

output "api_key" {
  value     = aws_api_gateway_api_key.client.value
  sensitive = true
}

output "api_name" {
  value = aws_api_gateway_rest_api.this.name
}

output "stage_name" {
  value = aws_api_gateway_stage.this.stage_name
}
