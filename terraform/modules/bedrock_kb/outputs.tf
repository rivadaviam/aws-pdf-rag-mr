output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = aws_bedrockagent_knowledge_base.main.id
}

output "knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN"
  value       = aws_bedrockagent_knowledge_base.main.arn
}

output "data_source_id" {
  description = "Bedrock Data Source ID"
  value       = aws_bedrockagent_data_source.main.data_source_id
}

output "s3_vectors_bucket_arn" {
  description = "S3 Vectors bucket ARN"
  value       = aws_s3vectors_vector_bucket.main.vector_bucket_arn
}

output "s3_vectors_index_arn" {
  description = "S3 Vectors index ARN"
  value       = aws_s3vectors_index.main.index_arn
}
