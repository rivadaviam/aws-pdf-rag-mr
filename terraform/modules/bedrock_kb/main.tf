# S3 Vectors and Bedrock Knowledge Base using native Terraform resources
# AWS Provider v6.28.0+ supports native resources for S3 Vectors

# Create S3 Vectors bucket
resource "aws_s3vectors_vector_bucket" "main" {
  vector_bucket_name = var.s3_bucket_name
  tags               = var.tags
}

# Create S3 Vectors bucket policy to allow Bedrock KB service access
# IMPORTANT: S3 Vectors requires Service Principal (bedrock.amazonaws.com), not IAM Role ARN
resource "aws_s3vectors_vector_bucket_policy" "main" {
  vector_bucket_arn = aws_s3vectors_vector_bucket.main.vector_bucket_arn
  
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowBedrockKB"
        Effect = "Allow"
        Principal = {
          Service = "bedrock.amazonaws.com"
        }
        Action = [
          "s3vectors:QueryVectors",
          "s3vectors:PutVectors",
          "s3vectors:DeleteVectors",
          "s3vectors:GetVectors",
          "s3vectors:ListVectors"
        ]
        Resource = [
          aws_s3vectors_vector_bucket.main.vector_bucket_arn,
          "${aws_s3vectors_vector_bucket.main.vector_bucket_arn}/index/*"
        ]
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = var.account_id
          }
        }
      }
    ]
  })
  
  depends_on = [aws_s3vectors_vector_bucket.main]
}

# Create S3 Vectors index
resource "aws_s3vectors_index" "main" {
  index_name         = "${var.name_prefix}-vectors-index"
  vector_bucket_name = aws_s3vectors_vector_bucket.main.vector_bucket_name
  
  data_type       = "float32"
  dimension       = var.s3_vectors_dimensions
  distance_metric = "cosine"
  
  # Configure metadata: mark Bedrock fields as non-filterable
  # This prevents file content from counting toward 2048-byte filterable limit
  metadata_configuration {
    non_filterable_metadata_keys = [
      "AMAZON_BEDROCK_TEXT",
      "AMAZON_BEDROCK_METADATA"
    ]
  }
  
  tags = var.tags
  
  depends_on = [aws_s3vectors_vector_bucket_policy.main]
}

# Create Bedrock Knowledge Base with S3 Vectors storage
resource "aws_bedrockagent_knowledge_base" "main" {
  name     = "${var.name_prefix}-kb"
  role_arn = var.role_arn
  
  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = "arn:aws:bedrock:${var.region}::foundation-model/${var.embedding_model_id}"
      embedding_model_configuration {
        bedrock_embedding_model_configuration {
          dimensions          = var.s3_vectors_dimensions
          embedding_data_type = "FLOAT32"
        }
      }
    }
  }
  
  storage_configuration {
    type = "S3_VECTORS"
    s3_vectors_configuration {
      index_arn = aws_s3vectors_index.main.index_arn
    }
  }
  
  tags = var.tags
  
  depends_on = [aws_s3vectors_index.main]
}

# Create Bedrock Data Source
resource "aws_bedrockagent_data_source" "main" {
  knowledge_base_id     = aws_bedrockagent_knowledge_base.main.id
  name                  = "${var.name_prefix}-data-source"
  data_deletion_policy  = "RETAIN"  # RETAIN allows easier deletion; vectors are cleaned up separately
  
  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn              = "arn:aws:s3:::${var.s3_bucket_name}"
      bucket_owner_account_id = var.account_id
      inclusion_prefixes      = [var.s3_data_source_prefix]
    }
  }

  # Use "no chunking" since documents are pre-chunked by our pipeline
  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = "NONE"
    }
  }

  server_side_encryption_configuration {
    kms_key_arn = var.kms_key_arn
  }
}
