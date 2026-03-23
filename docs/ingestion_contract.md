# PDF Ingestion Contract

This document defines the contract for ingesting PDFs into the Bedrock Knowledge Base.

## Input Contract

### S3 Structure
PDFs must be uploaded to:
```
s3://<bucket>/raw/<doc-set>/<version>/<filename>.pdf
```

Where:
- `<doc-set>`: Document set identifier (e.g., "tl-sl3428", "cli-reference")
- `<version>`: Version identifier (e.g., "rev1.2.1", "v2.0.0")
- `<filename>`: PDF filename

### Supported Formats
- PDF files (`.pdf` extension)
- Text-based PDFs (not scanned images)
- Recommended: Technical manuals, CLI reference documents

## Processing Contract

### Pipeline Stages

1. **Extraction**: Extract text and structure from PDF
   - Preserves headings, font sizes, formatting hints
   - Detects code blocks and CLI syntax

2. **Cleaning**: Remove artifacts
   - Headers/footers (identified by frequency across pages)
   - Hyphenation at line breaks
   - Line wrapping (joins wrapped paragraphs)

3. **Chunking**: Split into semantic chunks
   - Command/section-aware chunking
   - Target: 300-600 tokens per chunk
   - Overlap: 50-100 tokens when needed

4. **Metadata**: Generate metadata
   - Document set, version, source PDF
   - Heading path, command (if detected)
   - Content type (prose/syntax/params/examples)
   - Hash for deduplication

## Output Contract

### S3 Structure
Processed artifacts are written to:
```
s3://<bucket>/processed/<doc-set>/<version>/
```

### File Formats

#### Chunk Files
- `<chunk-id>.md`: Markdown format with content
- `<chunk-id>.metadata.json`: JSON metadata

#### Manifest
- `manifest.json`: Processing summary
  ```json
  {
    "source_pdf": "filename.pdf",
    "doc_set": "doc-set",
    "version": "version",
    "processing_timestamp": "ISO8601",
    "git_sha": "short-sha",
    "pdf_checksum": "sha256",
    "total_pages": 123,
    "chunk_count": 45,
    "total_tokens_estimate": 20250,
    "top_headings": ["Heading1", "Heading2", ...],
    "chunk_hashes": ["hash1", "hash2", ...]
  }
  ```

### Chunk Metadata Schema
```json
{
  "chunk_id": "doc-set-version-0001",
  "doc_set": "doc-set",
  "version": "version",
  "source_pdf": "filename.pdf",
  "page_range": "10-15",
  "heading_path": ["Section", "Subsection"],
  "command": "show qos",
  "content_type": "syntax|params|examples|prose",
  "token_count": 450
}
```

## Deduplication

- Chunks are hashed based on normalized text + metadata
- Re-processing the same PDF will skip unchanged chunks
- Hash stored in manifest for tracking

## Validation

After processing, the pipeline validates:
- Non-empty output
- Chunk count > 0
- Average chunk length within bounds (50-1000 tokens)
- No excessive header/footer remnants

## Bedrock Knowledge Base

- Uses **S3 Vectors** as the vector store backend
- Data source points to `processed/` prefix
- Sync triggered after successful processing
- Ingestion job status tracked in logs
- Vectors stored in the same S3 bucket (managed by Bedrock)

## Error Handling

- Processing failures are logged to CloudWatch
- Step Functions tracks execution state
- Failed executions can be retried

## Cost Controls

- Skip embedding for boilerplate (TOC, index, legal)
- Only re-process if content hash changed
- Store per-chunk hashes to avoid re-writing unchanged artifacts
- S3 Vectors provides cost-effective storage at scale

## Preflight Validation

Before processing, run preflight checks to verify:
- Knowledge Base exists and uses S3 storage
- Data source is configured correctly
- S3 bucket is accessible
- Embedding dimensions match model output

```bash
./scripts/preflight_check.sh --kb-id <kb-id> --region <region>
```