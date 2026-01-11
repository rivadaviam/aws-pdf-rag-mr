resource "aws_bedrock_knowledge_base" "main" {
  name     = "${var.name_prefix}-kb"
  role_arn = var.role_arn

  knowledge_base_configuration {
    vector_knowledge_base_configuration {
      embedding_model_arn = "arn:aws:bedrock:${var.region}::foundation-model/${var.embedding_model_id}"
    }
    type = "VECTOR"
  }

  storage_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn = "arn:aws:s3:::${var.s3_bucket_name}"
    }
  }

  tags = var.tags
}

resource "aws_bedrock_data_source" "main" {
  knowledge_base_id = aws_bedrock_knowledge_base.main.knowledge_base_id
  name              = "${var.name_prefix}-data-source"
  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn            = "arn:aws:s3:::${var.s3_bucket_name}"
      bucket_owner_account_id = var.account_id
      inclusion_prefixes     = [var.s3_data_source_prefix]
    }
  }

  server_side_encryption_configuration {
    kms_key_id = var.kms_key_arn
  }

  tags = var.tags
}
