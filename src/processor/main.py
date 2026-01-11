"""Main PDF processing pipeline."""
import argparse
import sys
import logging
from pathlib import Path
from typing import Optional, List, Dict
import os

from pdf_extract import PDFExtractor
from clean_text import TextCleaner
from chunker import Chunker
from metadata import MetadataGenerator
from writers import ChunkWriter

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def process_pdf(
    input_path: str,
    output_path: str,
    doc_set: str,
    version: str,
    use_s3: bool = False,
    s3_bucket: Optional[str] = None,
    enable_advanced_parsing: bool = False,
    target_tokens: int = 500,
    overlap_tokens: int = 100
):
    """
    Process a PDF through the full pipeline.
    
    Args:
        input_path: Path to input PDF (local or S3)
        output_path: Output path/prefix
        doc_set: Document set identifier
        version: Version identifier
        use_s3: Whether to use S3
        s3_bucket: S3 bucket name (if use_s3)
        enable_advanced_parsing: Enable advanced parsing
        target_tokens: Target tokens per chunk
        overlap_tokens: Overlap tokens
    """
    logger.info(f"Starting PDF processing: {input_path}")
    
    # Step 1: Extract
    logger.info("Extracting text from PDF...")
    extractor = PDFExtractor(enable_advanced_parsing=enable_advanced_parsing)
    
    if use_s3 and input_path.startswith('s3://'):
        # Download from S3 first
        import boto3
        s3_client = boto3.client('s3')
        bucket, key = input_path.replace('s3://', '').split('/', 1)
        local_path = f"/tmp/{Path(key).name}"
        s3_client.download_file(bucket, key, local_path)
        input_path = local_path
    
    extraction_result = extractor.extract(input_path)
    pages = extraction_result['pages']
    total_pages = extraction_result['total_pages']
    
    logger.info(f"Extracted {total_pages} pages")
    
    # Step 2: Clean
    logger.info("Cleaning text...")
    cleaner = TextCleaner()
    cleaned_pages = cleaner.clean(pages)
    logger.info(f"Cleaned {len(cleaned_pages)} pages")
    
    # Step 3: Chunk (using improved chunker)
    logger.info("Chunking text...")
    
    chunker = Chunker(
        target_tokens=target_tokens,
        overlap_tokens=overlap_tokens,
        min_chunk_tokens=150,  # Increased minimum for better quality
        max_chunk_tokens=1000,  # Increased maximum for command context
        filter_boilerplate=True
    )
    logger.info("Using improved chunker with boilerplate filtering")
    
    source_pdf_name = Path(input_path).name
    source_pdf_path = input_path  # Keep full path for hash calculation
    chunks = chunker.chunk(cleaned_pages, doc_set, version, source_pdf_name)
    logger.info(f"Created {len(chunks)} chunks")
    
    # Step 4: Generate metadata
    logger.info("Generating metadata...")
    metadata_gen = MetadataGenerator()
    manifest = metadata_gen.generate_manifest(
        chunks, source_pdf_path, doc_set, version, total_pages
    )
    
    # Step 5: Write output
    logger.info("Writing output...")
    writer = ChunkWriter(output_path, use_s3=use_s3, s3_bucket=s3_bucket)
    output_prefix = writer.write_chunks(chunks, doc_set, version)
    manifest_path = writer.write_manifest(manifest, doc_set, version)
    
    logger.info(f"Processing complete. Output: {output_prefix}")
    logger.info(f"Manifest: {manifest_path}")
    
    # Validation
    validate_output(chunks, manifest)
    
    return {
        'chunks': chunks,
        'manifest': manifest,
        'output_path': output_prefix
    }


def validate_output(chunks: List[Dict], manifest: Dict):
    """Validate processing output."""
    logger.info("Validating output...")
    
    errors = []
    
    # Check chunk count
    if len(chunks) == 0:
        errors.append("No chunks generated")
    
    # Check chunk sizes
    for chunk in chunks:
        text = chunk.get('text', '')
        if not text.strip():
            errors.append(f"Empty chunk: {chunk.get('metadata', {}).get('chunk_id')}")
        
        token_count = chunk.get('metadata', {}).get('token_count', 0)
        if token_count < 50:
            errors.append(f"Chunk too small: {chunk.get('metadata', {}).get('chunk_id')} ({token_count} tokens)")
        if token_count > 1000:
            errors.append(f"Chunk too large: {chunk.get('metadata', {}).get('chunk_id')} ({token_count} tokens)")
    
    # Check manifest
    if manifest.get('chunk_count', 0) != len(chunks):
        errors.append("Manifest chunk count mismatch")
    
    if errors:
        logger.warning(f"Validation found {len(errors)} issues:")
        for error in errors:
            logger.warning(f"  - {error}")
    else:
        logger.info("Validation passed")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description='Process PDF for Bedrock Knowledge Base')
    parser.add_argument('--input', help='Input PDF path (or use S3_KEY env var)')
    parser.add_argument('--out', default='processed/', help='Output path/prefix')
    parser.add_argument('--doc-set', help='Document set identifier (or use DOC_SET env var)')
    parser.add_argument('--version', help='Version identifier (or use VERSION env var)')
    parser.add_argument('--s3', action='store_true', help='Use S3 for I/O')
    parser.add_argument('--s3-bucket', help='S3 bucket name (if using S3)')
    parser.add_argument('--advanced-parsing', action='store_true', help='Enable advanced parsing')
    parser.add_argument('--target-tokens', type=int, default=500, help='Target tokens per chunk')
    parser.add_argument('--overlap-tokens', type=int, default=100, help='Overlap tokens')
    
    args = parser.parse_args()
    
    # Read from environment variables if running in ECS
    s3_bucket = args.s3_bucket or os.getenv('S3_BUCKET')
    s3_key = os.getenv('S3_KEY')
    doc_set = args.doc_set or os.getenv('DOC_SET')
    version = args.version or os.getenv('VERSION')
    
    # Construct input path
    if s3_key and s3_bucket:
        input_path = f"s3://{s3_bucket}/{s3_key}"
        use_s3 = True
    elif args.input:
        input_path = args.input
        use_s3 = args.s3 or bool(s3_bucket)
    else:
        logger.error("Either --input or S3_KEY environment variable must be provided")
        sys.exit(1)
    
    if not doc_set or not version:
        logger.error("Either --doc-set/--version or DOC_SET/VERSION environment variables must be provided")
        sys.exit(1)
    
    try:
        result = process_pdf(
            input_path=input_path,
            output_path=args.out,
            doc_set=doc_set,
            version=version,
            use_s3=use_s3,
            s3_bucket=s3_bucket,
            enable_advanced_parsing=args.advanced_parsing,
            target_tokens=args.target_tokens,
            overlap_tokens=args.overlap_tokens
        )
        logger.info("Processing completed successfully")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Processing failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
