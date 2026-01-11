"""Lambda function to trigger Step Functions pipeline on S3 upload."""
import json
import boto3
import os
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

sfn_client = boto3.client('stepfunctions')
state_machine_arn = os.environ.get('STATE_MACHINE_ARN')


def handler(event, context):
    """Handle S3 event and trigger Step Functions."""
    logger.info(f"Received event: {json.dumps(event)}")
    
    if not state_machine_arn:
        raise ValueError("STATE_MACHINE_ARN environment variable not set")
    
    # Extract S3 event details
    records = event.get('Records', [])
    executions = []
    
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
            logger.warning(f"Unexpected S3 key format: {key}")
            continue
        
        doc_set = parts[1]
        version = parts[2]
        filename = parts[-1]
        
        # Prepare Step Functions input
        input_data = {
            's3_bucket': bucket,
            's3_key': key,
            'doc_set': doc_set,
            'version': version,
            'filename': filename
        }
        
        # Start execution
        try:
            response = sfn_client.start_execution(
                stateMachineArn=state_machine_arn,
                name=f"pdf-process-{doc_set}-{version}-{context.request_id}",
                input=json.dumps(input_data)
            )
            executions.append({
                'execution_arn': response['executionArn'],
                'doc_set': doc_set,
                'version': version
            })
            logger.info(f"Started execution: {response['executionArn']}")
        except Exception as e:
            logger.error(f"Failed to start execution: {e}", exc_info=True)
            raise
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': f'Triggered {len(executions)} pipeline executions',
            'executions': executions
        })
    }
