variable "name_prefix" {
  description = "Name prefix for resources"
  type        = string
}

variable "embedding_model_id" {
  description = "Bedrock embeddings model ID"
  type        = string
}

variable "s3_vectors_dimensions" {
  description = "S3 Vectors embedding dimensions"
  type        = number
}

variable "s3_bucket_name" {
  description = "S3 bucket name"
  type        = string
}

variable "s3_data_source_prefix" {
  description = "S3 prefix for data source"
  type        = string
}

variable "kms_key_arn" {
  description = "KMS key ARN"
  type        = string
}

variable "role_arn" {
  description = "IAM role ARN for Bedrock KB"
  type        = string
}

variable "account_id" {
  description = "AWS account ID"
  type        = string
}

variable "region" {
  description = "AWS region"
  type        = string
}

variable "tags" {
  description = "Tags to apply to resources"
  type        = map(string)
  default     = {}
}
