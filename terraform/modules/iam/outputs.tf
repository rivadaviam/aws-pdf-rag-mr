output "processor_role_arn" {
  description = "Processor role ARN"
  value       = aws_iam_role.processor.arn
}

output "ecs_execution_role_arn" {
  description = "ECS execution role ARN"
  value       = aws_iam_role.ecs_execution.arn
}

output "stepfunctions_role_arn" {
  description = "Step Functions role ARN"
  value       = aws_iam_role.stepfunctions.arn
}

output "lambda_trigger_role_arn" {
  description = "Lambda trigger role ARN"
  value       = aws_iam_role.lambda_trigger.arn
}

output "lambda_kb_sync_role_arn" {
  description = "Lambda KB sync role ARN"
  value       = aws_iam_role.lambda_kb_sync.arn
}

output "bedrock_kb_role_arn" {
  description = "Bedrock KB role ARN"
  value       = aws_iam_role.bedrock_kb.arn
}
