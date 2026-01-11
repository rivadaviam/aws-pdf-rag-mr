output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = aws_bedrock_knowledge_base.main.knowledge_base_id
}

output "knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN"
  value       = aws_bedrock_knowledge_base.main.arn
}

output "data_source_id" {
  description = "Bedrock Data Source ID"
  value       = aws_bedrock_data_source.main.data_source_id
}
