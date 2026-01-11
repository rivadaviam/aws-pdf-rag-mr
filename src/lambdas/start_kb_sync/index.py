"""Lambda function to start Bedrock Knowledge Base sync."""
import json
import boto3
import os
import logging
import time

logger = logging.getLogger()
logger.setLevel(logging.INFO)

bedrock_client = boto3.client('bedrock-agent')
kb_id = os.environ.get('KB_ID')
data_source_id = os.environ.get('DATA_SOURCE_ID')


def handler(event, context):
    """Start KB ingestion job."""
    logger.info(f"Received event: {json.dumps(event)}")
    
    if not kb_id or not data_source_id:
        raise ValueError("KB_ID and DATA_SOURCE_ID environment variables must be set")
    
    try:
        # Start ingestion job using StartIngestionJob API
        # Note: Bedrock Knowledge Base uses StartIngestionJob API
        response = bedrock_client.start_ingestion_job(
            knowledgeBaseId=kb_id,
            dataSourceId=data_source_id
        )
        
        ingestion_job = response.get('ingestionJob', {})
        ingestion_job_id = ingestion_job.get('ingestionJobId')
        status = ingestion_job.get('status')
        
        logger.info(f"Started ingestion job: {ingestion_job_id} with status: {status}")
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'ingestion_job_id': ingestion_job_id,
                'status': status,
                'knowledge_base_id': kb_id,
                'data_source_id': data_source_id
            })
        }
    except bedrock_client.exceptions.ConflictException as e:
        # Ingestion job already running
        logger.warning(f"Ingestion job already running: {e}")
        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'Ingestion job already running',
                'knowledge_base_id': kb_id,
                'data_source_id': data_source_id
            })
        }
    except Exception as e:
        logger.error(f"Failed to start ingestion job: {e}", exc_info=True)
        raise


def get_ingestion_status(ingestion_job_id: str):
    """Get status of an ingestion job (helper function)."""
    try:
        response = bedrock_client.get_ingestion_job(
            knowledgeBaseId=kb_id,
            dataSourceId=data_source_id,
            ingestionJobId=ingestion_job_id
        )
        return response.get('ingestionJob', {})
    except Exception as e:
        logger.error(f"Failed to get ingestion status: {e}")
        return None
