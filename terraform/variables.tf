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

variable "enable_s3_vectors" {
  description = "Enable S3 Vectors as vector store (always true, kept for future toggles)"
  type        = bool
  default     = true
}


variable "enable_advanced_parsing" {
  description = "Enable advanced PDF parsing for tables (increases cost)"
  type        = bool
  default     = false
}

variable "chunk_target_tokens" {
  description = "Target tokens per chunk"
  type        = number
  default     = 450
}

variable "chunk_overlap_tokens" {
  description = "Overlap tokens between chunks"
  type        = number
  default     = 75
}

variable "s3_vectors_collection_name" {
  description = "S3 Vectors collection name"
  type        = string
  default     = "pdf-rag-vectors"
}

variable "s3_vectors_index_name" {
  description = "S3 Vectors index name"
  type        = string
  default     = "pdf-rag-index"
}

variable "s3_vectors_dimensions" {
  description = "S3 Vectors embedding dimensions (must match embedding model output)"
  type        = number
  default     = 1024  # Default for amazon.titan-embed-text-v2:0
}

variable "embedding_model_id" {
  description = "Bedrock embeddings model ID"
  type        = string
  default     = "amazon.titan-embed-text-v2:0"
}

variable "ecs_cpu" {
  description = "CPU units for ECS Fargate task (1024 = 1 vCPU)"
  type        = number
  default     = 2048
}

variable "ecs_memory" {
  description = "Memory for ECS Fargate task (MB)"
  type        = number
  default     = 4096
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
