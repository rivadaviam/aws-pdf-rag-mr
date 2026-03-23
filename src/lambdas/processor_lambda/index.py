"""Lambda function to process PDFs and trigger KB ingestion."""
import json
import boto3
import os
import logging
import sys
import tempfile
from pathlib import Path

# Add processor to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'processor'))

from main import process_pdf

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3_client = boto3.client('s3')
bedrock_client = boto3.client('bedrock-agent')

KB_ID = os.environ.get('KB_ID')
DATA_SOURCE_ID = os.environ.get('DATA_SOURCE_ID')
S3_BUCKET = os.environ.get('S3_BUCKET')
TARGET_TOKENS = int(os.environ.get('TARGET_TOKENS', '500'))
OVERLAP_TOKENS = int(os.environ.get('OVERLAP_TOKENS', '100'))


def handler(event, context):
    """Handle S3 event, process PDF, and trigger KB ingestion."""
    logger.info(f"Received event: {json.dumps(event)}")
    
    if not KB_ID or not DATA_SOURCE_ID or not S3_BUCKET:
        raise ValueError("KB_ID, DATA_SOURCE_ID, and S3_BUCKET environment variables must be set")
    
    # Extract S3 event details
    records = event.get('Records', [])
    results = []
    
    for record in records:
        if record.get('eventSource') != 'aws:s3':
            continue
        
        s3_event = record.get('s3', {})
        bucket = s3_event.get('bucket', {}).get('name')
        key = s3_event.get('object', {}).get('key')
        
        if not bucket or not key:
            logger.warning(f"Missing bucket or key in event: {record}")
            continue
        
        # Parse doc-set and version from path: raw/<doc-set>/<version>/file.pdf
        parts = key.split('/')
        if len(parts) < 4 or parts[0] != 'raw':
            logger.warning(f"Unexpected S3 key format: {key}. Expected: raw/<doc-set>/<version>/file.pdf")
            continue
        
        doc_set = parts[1]
        version = parts[2]
        filename = parts[-1]
        
        if not filename.endswith('.pdf'):
            logger.info(f"Skipping non-PDF file: {filename}")
            continue
        
        logger.info(f"Processing PDF: {key} (doc_set={doc_set}, version={version})")
        
        try:
            # Download PDF to temporary file
            with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp_pdf:
                pdf_path = tmp_pdf.name
                s3_client.download_fileobj(bucket, key, tmp_pdf)
            
            # Process PDF
            # Pass only the base prefix; writers.py will add doc_set/version
            output_prefix = "processed"
            
            logger.info(f"Starting PDF processing...")
            result = process_pdf(
                input_path=pdf_path,
                output_path=output_prefix,  # Base prefix: "processed"
                doc_set=doc_set,
                version=version,
                use_s3=True,
                s3_bucket=bucket,
                enable_advanced_parsing=False,
                target_tokens=TARGET_TOKENS,
                overlap_tokens=OVERLAP_TOKENS
            )
            
            logger.info(f"PDF processing completed. Chunks: {len(result.get('chunks', []))}")
            
            # Clean up temporary file
            try:
                os.unlink(pdf_path)
            except Exception as e:
                logger.warning(f"Failed to delete temp file: {e}")
            
            # Start KB ingestion job
            logger.info(f"Starting KB ingestion job...")
            try:
                ingestion_response = bedrock_client.start_ingestion_job(
                    knowledgeBaseId=KB_ID,
                    dataSourceId=DATA_SOURCE_ID
                )
                
                ingestion_job = ingestion_response.get('ingestionJob', {})
                ingestion_job_id = ingestion_job.get('ingestionJobId')
                status = ingestion_job.get('status')
                
                logger.info(f"Started ingestion job: {ingestion_job_id} with status: {status}")
                
                results.append({
                    'status': 'success',
                    'doc_set': doc_set,
                    'version': version,
                    'chunks_created': len(result.get('chunks', [])),
                    'ingestion_job_id': ingestion_job_id,
                    'ingestion_status': status
                })
            except bedrock_client.exceptions.ConflictException as e:
                logger.warning(f"Ingestion job already running: {e}")
                results.append({
                    'status': 'success',
                    'doc_set': doc_set,
                    'version': version,
                    'chunks_created': len(result.get('chunks', [])),
                    'ingestion_job_id': None,
                    'ingestion_status': 'already_running'
                })
            except Exception as e:
                logger.error(f"Failed to start ingestion job: {e}", exc_info=True)
                results.append({
                    'status': 'partial_success',
                    'doc_set': doc_set,
                    'version': version,
                    'chunks_created': len(result.get('chunks', [])),
                    'error': str(e)
                })
        
        except Exception as e:
            logger.error(f"Failed to process PDF {key}: {e}", exc_info=True)
            results.append({
                'status': 'error',
                'doc_set': doc_set,
                'version': version,
                'error': str(e)
            })
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': f'Processed {len(results)} PDF(s)',
            'results': results
        })
    }
