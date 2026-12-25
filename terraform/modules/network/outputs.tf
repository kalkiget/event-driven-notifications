output "private_subnet_ids" {
  value = aws_subnet.private[*].id

  depends_on = [
    aws_route_table_association.private,
    aws_route_table_association.public,
  ]
}
