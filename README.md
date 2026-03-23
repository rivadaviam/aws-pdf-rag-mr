# AWS PDF RAG Pipeline

An infrastructure-as-code pipeline for ingesting PDFs into AWS Bedrock Knowledge Base with S3 Vectors. Built for processing technical manuals and CLI reference documents with high retrieval quality and controlled costs.

## Project Overview

This project provides a complete, automated pipeline that:
- Processes PDFs uploaded to S3
- Extracts, cleans, and intelligently chunks text
- Ingests processed chunks into Bedrock Knowledge Base
- Uses S3 Vectors as the vector store backend

The pipeline is designed for technical documentation (CLI references, API manuals) where command-aware chunking and metadata preservation are critical for good RAG performance.

## Context & Motivation

**The Problem**: Building a production-ready RAG system for technical documentation requires more than just uploading PDFs to a vector store. Technical manuals need:
- Intelligent chunking that preserves command context
- Boilerplate filtering (TOCs, copyright pages)
- Rich metadata for filtering and retrieval
- Cost control (avoid re-embedding unchanged content)

**The Learning Goal**: Understand how to build an end-to-end, production-ready RAG pipeline on AWS using Bedrock Knowledge Base, with a focus on data quality and cost optimization.

## Design Decisions

### Keep It Simple: Single Lambda

We started with ECS Fargate + Step Functions (because "enterprise architecture"), but quickly realized it was overkill. A single Lambda does everything:
- Processes PDFs (fits in 15-minute timeout)
- Triggers KB sync
- Simpler to deploy, debug, and maintain

**Lesson**: Start simple. Add complexity only when you need it.

### Key Choices

**S3 Vectors**: Chosen for cost and simplicity. No separate vector DB to manage - Bedrock handles it.

**Pre-processing**: Custom Python pipeline does extraction, cleaning, and chunking before Bedrock. Bedrock uses default parser with "no chunking" - each `.md` file is a pre-crafted chunk.

**Command-aware chunking**: Groups CLI commands with their syntax, parameters, and examples. Technical queries target specific commands, so keeping context together improves retrieval.

**Multi-level deduplication**: Hash-based dedup at lines, paragraphs, and chunks. Prevents re-embedding unchanged content = cost savings.

**Lambda config**: 15-minute timeout, 3008 MB memory (max). Trade-off: higher memory cost but faster processing for complex PDFs.

**Native Terraform**: AWS Provider v6.28.0+ gives us 100% native S3 Vectors support. No workarounds needed.

### Trade-offs

- **Lambda size**: PyMuPDF and tiktoken are large. We install dependencies during Terraform apply.
- **Large PDFs**: 2000+ pages may hit timeout. Consider splitting very large docs.
- **Cost vs quality**: Aggressive boilerplate filtering saves tokens but needs tuning.
- **S3 Vectors**: Less flexible than dedicated vector DBs, but simpler and cheaper at scale.

## Lessons Learned

**Chunking is harder than it looks**: Started with too many fragmented chunks. Ended with command-aware grouping + forced splitting for large sections.

**Deduplication saves money**: PDFs repeat content (headers, examples). Multi-level dedup (lines → paragraphs → chunks) cuts token counts significantly.

**Default parser is enough**: For pre-processed Markdown, Bedrock's default parser works great and costs less than Data Automation.

**S3 Vectors = operational simplicity**: No vector DB to manage or scale. Bedrock handles everything.

**IAM permissions are critical**: S3 Vectors bucket policies need Service Principal (`bedrock.amazonaws.com`), not IAM role ARNs. This one got us for a while.

### Surprises & Gotchas

- **Content duplication**: Some PDFs repeat content across pages. Multi-level deduplication (lines, paragraphs) solved this.
- **Chunk size limits**: Bedrock has a 2000-token limit. Implemented recursive splitting with overlap preservation.
- **Path handling**: Lambda's working directory changes - always use absolute paths.
- **S3 Vectors quirks**: Service Principal (not role ARN) in bucket policies, case-sensitive enum values, and unique ARN format. See the S3 Vectors section for details.
- **Data deletion policy blocks destroy**: By default, Bedrock data sources have `data_deletion_policy = "DELETE"`, which tries to delete vectors from the S3 Vectors store when the data source is deleted. If the S3 Vectors bucket/index was already deleted, this causes `DELETE_UNSUCCESSFUL` errors. **Solution**: Set `data_deletion_policy = "RETAIN"` in the Terraform configuration (already done). For existing resources, manually change it to RETAIN in the console or via CLI before destroying.

## Architecture

The pipeline uses a simplified Lambda-based architecture:

```
PDF Upload → S3 (raw/) → Lambda Trigger → PDF Processing → S3 (processed/) → KB Ingestion
```

**Components**:
1. **S3 Bucket**: Stores PDFs in `raw/<doc-set>/<version>/` and processed chunks in `processed/<doc-set>/<version>/`
2. **Lambda Processor**: Single function that processes PDFs and triggers KB sync
3. **Bedrock Knowledge Base**: Indexes chunks using S3 Vectors and default parser
4. **KMS**: Encryption at rest for all data

### Processing Flow

1. PDF uploaded to `s3://bucket/raw/<doc-set>/<version>/file.pdf`
2. S3 event triggers Lambda automatically
3. Lambda:
   - Downloads PDF to `/tmp`
   - Extracts text with PyMuPDF
   - Cleans (removes headers/footers, de-hyphenates, fixes line wraps)
   - Chunks intelligently (command-aware, filters boilerplate)
   - Writes chunks to `processed/<doc-set>/<version>/`
   - Starts Bedrock KB ingestion job
4. Bedrock KB processes chunks using default parser with "no chunking" (each `.md` file is a pre-chunked document)

## Prerequisites

- **Terraform >= 1.14.3** (required for AWS Provider v6.28.0)
- **AWS Provider v6.28.0+** (for native S3 Vectors support)
- AWS CLI configured with appropriate credentials
- Permissions to create: S3, Lambda, Bedrock, IAM, KMS, S3 Vectors resources
- Python 3.11+ (for local development/testing)

## Configuration

1. Copy the example variables file:
   ```bash
   cp terraform/terraform.tfvars.example terraform/terraform.tfvars
   ```

2. Edit `terraform.tfvars` with your values:
   ```hcl
   aws_region   = "us-east-1"
   project_name = "pdf-rag"
   environment  = "dev"
   
   embedding_model_id    = "amazon.titan-embed-text-v2:0"
   s3_vectors_dimensions = 1024
   
   chunk_target_tokens  = 500
   chunk_overlap_tokens = 100
   ```

## Deployment

1. Initialize Terraform:
   ```bash
   cd terraform
   terraform init
   ```

2. Review the plan:
   ```bash
   terraform plan
   ```

3. Apply changes:
   ```bash
   terraform apply
   ```

4. Note important outputs:
   ```bash
   terraform output
   ```

The deployment creates:
- S3 bucket with versioning and encryption
- KMS key for encryption
- Lambda function with processing code
- Bedrock Knowledge Base with S3 Vectors
- IAM roles and policies
- S3 event notification for automatic processing

## Usage

### Upload a PDF for Processing

Upload a PDF to the S3 bucket using the required path format:

```bash
aws s3 cp your-document.pdf \
  s3://<bucket-name>/raw/<doc-set>/<version>/your-document.pdf
```

**Required path format**: `raw/<doc-set>/<version>/file.pdf`

Example:
```bash
aws s3 cp manual.pdf \
  s3://pdf-rag-dev-bucket/raw/tl-sl3428/v1.0.0/manual.pdf
```

The Lambda will automatically:
1. Process the PDF
2. Write chunks to `processed/tl-sl3428/v1.0.0/`
3. Start Bedrock KB ingestion

### Verify Processing

1. **Processed chunks**: Check `s3://<bucket>/processed/<doc-set>/<version>/`
2. **Lambda logs**: CloudWatch Logs at `/aws/lambda/<name-prefix>-processor`
3. **Ingestion status**: Use the preflight script:
   ```bash
   ./scripts/preflight_check.sh --kb-id <kb-id> --region <region>
   ```

### Query the Knowledge Base

Once ingestion is complete, query the KB using Bedrock:

```python
import boto3

bedrock_agent_runtime = boto3.client('bedrock-agent-runtime')

response = bedrock_agent_runtime.retrieve(
    knowledgeBaseId='<kb-id>',
    retrievalQuery={
        'text': 'How do I configure command X?'
    },
    retrievalConfiguration={
        'vectorSearchConfiguration': {
            'numberOfResults': 5
        }
    }
)
```

## S3 Vectors with Terraform: The Native Way

**Good news!** With AWS Provider v6.28.0+, S3 Vectors has **full native Terraform support**. No workarounds needed.

### Quick Setup

The configuration is straightforward:

```hcl
# S3 Vectors bucket
resource "aws_s3vectors_vector_bucket" "main" {
  vector_bucket_name = var.s3_bucket_name
  tags               = var.tags
}

# Bucket policy (IMPORTANT: Use Service Principal, not IAM Role ARN)
resource "aws_s3vectors_vector_bucket_policy" "main" {
  vector_bucket_arn = aws_s3vectors_vector_bucket.main.vector_bucket_arn
  
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "bedrock.amazonaws.com"  # Service Principal, not role ARN!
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
    }]
  })
}

# S3 Vectors index
resource "aws_s3vectors_index" "main" {
  index_name         = "${var.name_prefix}-vectors-index"
  vector_bucket_name = aws_s3vectors_vector_bucket.main.vector_bucket_name
  
  data_type       = "float32"  # lowercase!
  dimension       = var.s3_vectors_dimensions
  distance_metric = "cosine"    # lowercase!
  
  depends_on = [aws_s3vectors_vector_bucket_policy.main]
}

# Bedrock Knowledge Base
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
  
  depends_on = [aws_s3vectors_index.main]
}
```

### Key Gotchas We Learned

1. **Service Principal, not Role ARN**: The bucket policy needs `Principal = { Service = "bedrock.amazonaws.com" }`, not the IAM role ARN. This is different from standard S3 bucket policies.

2. **Case-sensitive values**: Use `"float32"` and `"cosine"` (lowercase), not `"FLOAT32"` or `"COSINE"`. The API validation is strict.

3. **ARN format**: S3 Vectors uses `arn:aws:s3vectors:...`, not `arn:aws:s3:...`. Different namespace.

4. **Dependency order**: Bucket → Policy → Index → Knowledge Base. Terraform handles this with `depends_on`, but it's worth understanding the flow.

### Why This Matters

This project uses **AWS Provider v6.28.0** specifically for native S3 Vectors support. Earlier versions required AWS CLI workarounds. If you're on an older provider, upgrade first - it's worth it for the cleaner code and better state management.

## Why Default Parser + No Chunking?

We pre-process everything in Python, so Bedrock just needs to:
- Use the default parser (detects Markdown automatically)
- Skip chunking (each `.md` file is already a perfect chunk)

**Why?** Full control over chunking logic, better boilerplate filtering, lower embedding costs.

**Trade-off**: Lose page number filtering in citations, but keep our custom chunk boundaries and metadata - more valuable for technical docs.

## Local Development

Test the processing pipeline locally:

```bash
./scripts/local_run.sh \
  --input ./input-pdf/document.pdf \
  --out ./output \
  --doc-set my-doc \
  --version v1.0.0 \
  --target-tokens 500 \
  --overlap-tokens 100
```

This runs the same processing logic without AWS, useful for:
- Testing chunking strategies
- Debugging extraction issues
- Validating output before uploading to S3

## Pipeline Features

- **Intelligent extraction**: PyMuPDF preserves document structure (headings, formatting hints)
- **Advanced cleaning**: Removes headers/footers, de-hyphenates, fixes line wraps, deduplicates
- **Optimized chunking**:
  - Filters boilerplate (TOC, copyright, prefaces)
  - Groups by commands/sections
  - Forces splitting for chunks >2000 tokens
  - Target: 300-1000 tokens per chunk
- **Rich metadata**: Includes doc_set, version, page_range, command, content_type, token_count
- **Validation**: Verifies chunk quality before writing (size, content, structure)

## Project Structure

```
.
├── terraform/              # Infrastructure as Code
│   ├── main.tf            # Root configuration
│   ├── variables.tf       # Input variables
│   ├── outputs.tf         # Output values
│   └── modules/           # Reusable modules
│       ├── s3/           # S3 bucket configuration
│       ├── lambda/       # Lambda function module
│       ├── iam/          # IAM roles and policies
│       ├── kms/          # KMS encryption key
│       └── bedrock_kb/   # Bedrock Knowledge Base
├── src/
│   ├── processor/        # Python processing pipeline
│   │   ├── main.py       # Main pipeline orchestration
│   │   ├── pdf_extract.py # PDF text extraction
│   │   ├── clean_text.py # Text cleaning and deduplication
│   │   ├── chunker.py    # Intelligent chunking
│   │   ├── metadata.py   # Metadata generation
│   │   └── writers.py    # S3/local file writing
│   └── lambdas/
│       └── processor_lambda/  # Lambda function code
│           ├── index.py       # Lambda handler
│           ├── requirements.txt
│           └── processor/    # Copied processor code
└── scripts/
    ├── local_run.sh      # Local processing script
    ├── deploy.sh         # Deployment automation
    └── preflight_check.sh # KB configuration validation
```

## Cost Estimates

- **Lambda**: ~$0.20 per million requests + compute time (~$0.0000166667 per GB-second)
- **S3**: ~$0.023 per GB stored per month
- **Bedrock Embeddings**: ~$0.0005 per 1K tokens (titan-embed-text-v2)
- **Bedrock KB**: No additional cost (only embeddings)

**Example**: 500-page PDF (~2,500 chunks, ~1.25M tokens)
- Lambda processing: ~$0.01
- Embeddings: ~$0.63
- S3 storage: ~$0.01/month

## Teardown & Cleanup

### Standard Teardown

To destroy all resources:

```bash
cd terraform
terraform destroy
```

### Handling DELETE_UNSUCCESSFUL Errors

If `terraform destroy` fails with `DELETE_UNSUCCESSFUL` when deleting the Bedrock data source, it's because the data source has `data_deletion_policy = "DELETE"` (default) and the S3 Vectors bucket/index was already deleted.

**Solution**: The Terraform configuration now sets `data_deletion_policy = "RETAIN"` by default, which prevents this issue. For existing resources created before this change:

1. **Via AWS Console**:
   - Go to Bedrock → Knowledge Bases
   - Select your knowledge base
   - Edit the data source
   - Under Advanced settings, change "Data deletion policy" to "RETAIN"
   - Save and delete the data source

2. **Via AWS CLI**:
   ```bash
   # Update policy to RETAIN
   aws bedrock-agent update-data-source \
     --knowledge-base-id <KB_ID> \
     --data-source-id <DS_ID> \
     --data-deletion-policy RETAIN \
     --region us-east-1
   
   # Wait a few seconds, then delete
   aws bedrock-agent delete-data-source \
     --knowledge-base-id <KB_ID> \
     --data-source-id <DS_ID> \
     --region us-east-1
   ```

3. **Then proceed with terraform destroy**

### Force Cleanup Script

If you need to force-delete resources (e.g., after a failed destroy):

```bash
./scripts/cleanup_s3vectors_force.sh
```

This script will:
- Delete all Knowledge Bases and data sources
- Delete S3 Vectors indexes and buckets
- Clean up orphaned resources

**Note**: Always set `data_deletion_policy = "RETAIN"` before cleanup to avoid errors.

## Troubleshooting

### Lambda doesn't trigger
- Verify PDF is in `raw/<doc-set>/<version>/` path
- Check S3 → Lambda permissions
- Review CloudWatch Logs for errors

### Chunks don't appear in processed/
- Check Lambda logs for processing errors
- Verify Lambda IAM role has S3 write permissions
- Ensure S3 bucket exists and is accessible

### KB doesn't ingest chunks
- Run `preflight_check.sh` to verify KB configuration
- Verify chunks exist in `processed/` prefix
- Check ingestion job status in Bedrock console
- Review Bedrock KB IAM role permissions

### Chunks fail with "Filterable metadata must have at most 2048 bytes"

**Symptom**: Some chunks fail during ingestion with error: `Filterable metadata must have at most 2048 bytes`

**Cause**: The S3 Vectors index doesn't have `metadata_configuration` set to mark Bedrock's internal fields (`AMAZON_BEDROCK_TEXT`, `AMAZON_BEDROCK_METADATA`) as non-filterable. When Bedrock ingests a file, it adds the file content to metadata, and if this isn't marked as non-filterable, it counts toward the 2048-byte limit for filterable metadata.

**Solution**: The Terraform configuration now includes `metadata_configuration` with `non_filterable_metadata_keys` set to `["AMAZON_BEDROCK_TEXT", "AMAZON_BEDROCK_METADATA"]`. This allows:
- File content to be stored in non-filterable metadata (up to 40 KB total)
- Only small metadata fields (doc_set, version, command, heading_path) count toward the 2048-byte filterable limit

**Migration**: If you have an existing index:
1. The index configuration cannot be modified in place
2. You'll need to destroy and recreate:
   ```bash
   cd terraform
   terraform destroy  # Or manually delete KB/data source
   terraform apply    # Creates new index with correct configuration
   ```
3. Re-ingest all documents after recreation

**Note**: This affects chunks with content >1500-2000 bytes. Smaller chunks may work without this configuration, but it's recommended for all use cases.

## Who This Is For

This project is useful for:
- **AWS practitioners** learning Bedrock Knowledge Base and S3 Vectors
- **ML engineers** building RAG systems for technical documentation
- **DevOps engineers** implementing infrastructure-as-code for data pipelines
- **Anyone** processing large volumes of technical PDFs for RAG

The codebase serves as a learning artifact showing:
- How to structure a production RAG pipeline
- Trade-offs between different AWS architectures
- Cost optimization strategies for embeddings
- Best practices for chunking technical documentation

## Next Steps (Optional)

Potential improvements for future iterations:
- Support for other document types (Word, HTML)
- Incremental updates (only process changed pages)
- Multi-language support
- Custom embedding models
- Monitoring and alerting dashboard

## License

MIT
