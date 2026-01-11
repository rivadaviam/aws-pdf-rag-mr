output "s3_bucket_name" {
  description = "S3 bucket name for PDF storage"
  value       = module.s3.bucket_name
}

output "s3_bucket_arn" {
  description = "S3 bucket ARN"
  value       = module.s3.bucket_arn
}

output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = module.bedrock_kb.knowledge_base_id
}

output "knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN"
  value       = module.bedrock_kb.knowledge_base_arn
}

output "data_source_id" {
  description = "Bedrock Knowledge Base Data Source ID"
  value       = module.bedrock_kb.data_source_id
}

output "step_functions_arn" {
  description = "Step Functions state machine ARN"
  value       = module.stepfunctions.state_machine_arn
}

output "processor_role_arn" {
  description = "IAM role ARN for PDF processor"
  value       = module.iam.processor_role_arn
}

output "s3_bucket_name" {
  description = "S3 bucket name for vectors and documents"
  value       = module.s3.bucket_name
}

output "s3_vectors_bucket_arn" {
  description = "S3 bucket ARN for vectors"
  value       = module.s3.bucket_arn
}

output "ecs_cluster_name" {
  description = "ECS cluster name"
  value       = module.ecs.cluster_name
}

output "ecs_task_definition_arn" {
  description = "ECS task definition ARN"
  value       = module.ecs.task_definition_arn
}

output "ecr_repository_url" {
  description = "ECR repository URL for processor image"
  value       = module.ecs.ecr_repository_url
}
