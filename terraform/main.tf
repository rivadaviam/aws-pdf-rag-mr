terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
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
  
  name_prefix              = local.name_prefix
  s3_bucket_arn           = module.s3.bucket_arn
  s3_processed_prefix     = "processed/"
  kms_key_arn             = module.kms.key_arn
  account_id              = data.aws_caller_identity.current.account_id
  region                  = data.aws_region.current.name
  bedrock_kb_id           = module.bedrock_kb.knowledge_base_id
  tags                    = local.common_tags
}


# ECS Cluster and Task Definition
module "ecs" {
  source = "./modules/ecs"
  
  name_prefix        = local.name_prefix
  cpu                = var.ecs_cpu
  memory             = var.ecs_memory
  task_role_arn      = module.iam.processor_role_arn
  execution_role_arn = module.iam.ecs_execution_role_arn
  s3_bucket_name     = module.s3.bucket_name
  tags               = local.common_tags
}

# Lambda Functions
module "lambda_trigger" {
  source = "./modules/lambda"
  
  function_name = "${local.name_prefix}-trigger-pipeline"
  handler       = "index.handler"
  runtime       = "python3.11"
  source_dir    = "${path.module}/../src/lambdas/trigger_pipeline"
  role_arn      = module.iam.lambda_trigger_role_arn
  environment_variables = {
    STATE_MACHINE_ARN = module.stepfunctions.state_machine_arn
  }
  tags = local.common_tags
}

module "lambda_kb_sync" {
  source = "./modules/lambda"
  
  function_name = "${local.name_prefix}-start-kb-sync"
  handler       = "index.handler"
  runtime       = "python3.11"
  source_dir    = "${path.module}/../src/lambdas/start_kb_sync"
  role_arn      = module.iam.lambda_kb_sync_role_arn
  environment_variables = {
    KB_ID            = module.bedrock_kb.knowledge_base_id
    DATA_SOURCE_ID   = module.bedrock_kb.data_source_id
  }
  tags = local.common_tags
}

# Step Functions
module "stepfunctions" {
  source = "./modules/stepfunctions"
  
  name_prefix              = local.name_prefix
  ecs_cluster_arn          = module.ecs.cluster_arn
  ecs_task_definition_arn  = module.ecs.task_definition_arn
  ecs_subnet_ids           = module.ecs.subnet_ids
  ecs_security_group_id    = module.ecs.security_group_id
  kb_sync_lambda_arn       = module.lambda_kb_sync.function_arn
  s3_bucket_name           = module.s3.bucket_name
  execution_role_arn       = module.iam.stepfunctions_role_arn
  tags                     = local.common_tags
}

# Bedrock Knowledge Base
module "bedrock_kb" {
  source = "./modules/bedrock_kb"
  
  name_prefix            = local.name_prefix
  embedding_model_id     = var.embedding_model_id
  s3_vectors_dimensions  = var.s3_vectors_dimensions
  s3_bucket_name         = module.s3.bucket_name
  s3_data_source_prefix  = "processed/"
  kms_key_arn            = module.kms.key_arn
  role_arn               = module.iam.bedrock_kb_role_arn
  account_id             = data.aws_caller_identity.current.account_id
  region                 = data.aws_region.current.name
  tags                   = local.common_tags
}

# S3 Event Notification for Lambda Trigger
resource "aws_s3_bucket_notification" "raw_pdf_upload" {
  bucket = module.s3.bucket_id

  lambda_function {
    lambda_function_arn = module.lambda_trigger.function_arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "raw/"
    filter_suffix       = ".pdf"
  }

  depends_on = [module.lambda_trigger]
}

# Lambda permission for S3
resource "aws_lambda_permission" "s3_invoke_trigger" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = module.lambda_trigger.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = module.s3.bucket_arn
}
