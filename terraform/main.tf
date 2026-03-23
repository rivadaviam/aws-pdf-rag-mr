terraform {
  required_version = ">= 1.14.3"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.28.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
    external = {
      source  = "hashicorp/external"
      version = "~> 2.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  common_tags = merge(
    var.tags,
    {
      Environment = var.environment
    }
  )
}

# Data sources
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# KMS Key
module "kms" {
  source = "./modules/kms"

  name_prefix = local.name_prefix
  tags        = local.common_tags
}

# S3 Bucket
module "s3" {
  source = "./modules/s3"

  name_prefix = local.name_prefix
  kms_key_id  = module.kms.key_id
  tags        = local.common_tags
}

# IAM Roles
module "iam" {
  source = "./modules/iam"

  name_prefix   = local.name_prefix
  s3_bucket_arn = module.s3.bucket_arn
  kms_key_arn   = module.kms.key_arn
  account_id    = data.aws_caller_identity.current.account_id
  region        = data.aws_region.current.id
  tags          = local.common_tags
}

# Lambda Processor (unified function for PDF processing and KB sync)
module "lambda_processor" {
  source = "./modules/lambda"

  function_name = "${local.name_prefix}-processor"
  handler       = "index.handler"
  runtime       = "python3.11"
  source_dir    = "${path.module}/../src/lambdas/processor_lambda"
  role_arn      = module.iam.lambda_processor_role_arn
  timeout       = 900  # 15 minutes for large PDFs
  memory_size   = 3008 # Maximum for better performance
  environment_variables = {
    KB_ID          = module.bedrock_kb.knowledge_base_id
    DATA_SOURCE_ID = module.bedrock_kb.data_source_id
    S3_BUCKET      = module.s3.bucket_name
    TARGET_TOKENS  = var.chunk_target_tokens
    OVERLAP_TOKENS = var.chunk_overlap_tokens
  }
  tags = local.common_tags
}

# Bedrock Knowledge Base
module "bedrock_kb" {
  source = "./modules/bedrock_kb"

  name_prefix           = local.name_prefix
  embedding_model_id    = var.embedding_model_id
  s3_vectors_dimensions = var.s3_vectors_dimensions
  s3_bucket_name        = module.s3.bucket_name
  s3_data_source_prefix = "processed/"
  kms_key_arn           = module.kms.key_arn
  role_arn              = module.iam.bedrock_kb_role_arn
  account_id            = data.aws_caller_identity.current.account_id
  region                = data.aws_region.current.id
  tags                  = local.common_tags
}

# Lambda permission for S3 (must be created BEFORE bucket notification)
resource "aws_lambda_permission" "s3_invoke_processor" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = module.lambda_processor.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = module.s3.bucket_arn
  
  depends_on = [module.lambda_processor]
}

# S3 Event Notification for Lambda Processor
# Must be created AFTER Lambda permission exists for S3 to validate the configuration
resource "aws_s3_bucket_notification" "raw_pdf_upload" {
  bucket = module.s3.bucket_id

  lambda_function {
    lambda_function_arn = module.lambda_processor.function_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "raw/"
    filter_suffix       = ".pdf"
  }

  depends_on = [
    module.lambda_processor,
    aws_lambda_permission.s3_invoke_processor
  ]
}

# KMS Key Policy to allow Bedrock KB role to use the key
# This is required because KMS key policies are separate from IAM policies
resource "aws_kms_key_policy" "bedrock_kb_access" {
  key_id = module.kms.key_id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "Enable IAM User Permissions"
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"
        }
        Action   = "kms:*"
        Resource = "*"
      },
      {
        Sid    = "Allow Bedrock KB Role"
        Effect = "Allow"
        Principal = {
          AWS = module.iam.bedrock_kb_role_arn
        }
        Action = [
          "kms:Decrypt",
          "kms:Encrypt",
          "kms:GenerateDataKey",
          "kms:DescribeKey"
        ]
        Resource = "*"
      },
      {
        Sid    = "Allow Lambda Processor Role"
        Effect = "Allow"
        Principal = {
          AWS = module.iam.lambda_processor_role_arn
        }
        Action = [
          "kms:Decrypt",
          "kms:Encrypt",
          "kms:GenerateDataKey",
          "kms:DescribeKey"
        ]
        Resource = "*"
      }
    ]
  })

  depends_on = [
    module.kms,
    module.iam
  ]
}
