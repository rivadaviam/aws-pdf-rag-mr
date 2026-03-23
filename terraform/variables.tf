variable "aws_region" {
  description = "AWS region for resources"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name prefix for resources"
  type        = string
  default     = "pdf-rag"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "embedding_model_id" {
  description = "Bedrock embeddings model ID"
  type        = string
  default     = "amazon.titan-embed-text-v2:0"
}

variable "s3_vectors_dimensions" {
  description = "S3 Vectors embedding dimensions (must match embedding model output)"
  type        = number
  default     = 1024 # Default for amazon.titan-embed-text-v2:0
}

variable "chunk_target_tokens" {
  description = "Target tokens per chunk"
  type        = number
  default     = 500
}

variable "chunk_overlap_tokens" {
  description = "Overlap tokens between chunks"
  type        = number
  default     = 100
}

variable "tags" {
  description = "Common tags for all resources"
  type        = map(string)
  default = {
    Project     = "PDF-RAG"
    ManagedBy   = "Terraform"
    Environment = "dev"
  }
}
