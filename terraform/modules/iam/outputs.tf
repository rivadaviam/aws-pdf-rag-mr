output "lambda_processor_role_arn" {
  description = "ARN of the Lambda processor role"
  value       = aws_iam_role.lambda_processor.arn
}

output "bedrock_kb_role_arn" {
  description = "ARN of the Bedrock KB role"
  value       = aws_iam_role.bedrock_kb.arn
}
