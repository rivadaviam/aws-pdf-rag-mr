output "s3_bucket_name" {
  description = "Name of the S3 bucket"
  value       = module.s3.bucket_name
}

output "s3_bucket_arn" {
  description = "ARN of the S3 bucket"
  value       = module.s3.bucket_arn
}

output "lambda_processor_function_name" {
  description = "Name of the Lambda processor function"
  value       = module.lambda_processor.function_name
}

output "lambda_processor_function_arn" {
  description = "ARN of the Lambda processor function"
  value       = module.lambda_processor.function_arn
}

output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = module.bedrock_kb.knowledge_base_id
}

output "knowledge_base_data_source_id" {
  description = "Bedrock Knowledge Base Data Source ID"
  value       = module.bedrock_kb.data_source_id
}

output "kms_key_id" {
  description = "KMS key ID for encryption"
  value       = module.kms.key_id
}

output "kms_key_arn" {
  description = "KMS key ARN for encryption"
  value       = module.kms.key_arn
}
