#!/bin/bash
# Preflight validation script for S3 Vectors setup

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Default values
AWS_REGION="${AWS_REGION:-us-east-1}"
KB_ID=""
EMBEDDING_MODEL="amazon.titan-embed-text-v2:0"
EXPECTED_DIMENSIONS=1024

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --kb-id)
            KB_ID="$2"
            shift 2
            ;;
        --region)
            AWS_REGION="$2"
            shift 2
            ;;
        --embedding-model)
            EMBEDDING_MODEL="$2"
            shift 2
            ;;
        --expected-dimensions)
            EXPECTED_DIMENSIONS="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --kb-id ID            Bedrock Knowledge Base ID (required)"
            echo "  --region REGION       AWS region (default: us-east-1)"
            echo "  --embedding-model ID  Embedding model ID (default: amazon.titan-embed-text-v2:0)"
            echo "  --expected-dimensions N  Expected embedding dimensions (default: 1024)"
            echo "  --help                Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

if [[ -z "$KB_ID" ]]; then
    echo "Error: --kb-id is required"
    echo "Get it from: terraform output knowledge_base_id"
    exit 1
fi

echo "Running preflight checks for S3 Vectors setup..."
echo "Knowledge Base ID: $KB_ID"
echo "Region: $AWS_REGION"
echo "Embedding Model: $EMBEDDING_MODEL"
echo "Expected Dimensions: $EXPECTED_DIMENSIONS"
echo ""

ERRORS=0

# Check 1: Verify KB exists and uses S3 storage
echo "[1/4] Checking Bedrock Knowledge Base configuration..."
KB_INFO=$(aws bedrock-agent get-knowledge-base \
    --knowledge-base-id "$KB_ID" \
    --region "$AWS_REGION" 2>&1) || {
    echo "  ❌ ERROR: Knowledge Base not found or inaccessible"
    echo "     $KB_INFO"
    ((ERRORS++))
    exit 1
}

STORAGE_TYPE=$(echo "$KB_INFO" | jq -r '.knowledgeBase.storageConfiguration.type // "UNKNOWN"')
if [[ "$STORAGE_TYPE" != "S3" ]]; then
    echo "  ❌ ERROR: Knowledge Base is not using S3 storage (found: $STORAGE_TYPE)"
    ((ERRORS++))
else
    echo "  ✅ Knowledge Base uses S3 storage"
fi

EMBEDDING_MODEL_ARN=$(echo "$KB_INFO" | jq -r '.knowledgeBase.knowledgeBaseConfiguration.vectorKnowledgeBaseConfiguration.embeddingModelArn // ""')
if [[ -z "$EMBEDDING_MODEL_ARN" ]]; then
    echo "  ❌ ERROR: Could not determine embedding model ARN"
    ((ERRORS++))
else
    echo "  ✅ Embedding model: $EMBEDDING_MODEL_ARN"
    # Verify model matches expected
    if [[ "$EMBEDDING_MODEL_ARN" == *"$EMBEDDING_MODEL"* ]]; then
        echo "  ✅ Embedding model matches expected: $EMBEDDING_MODEL"
    else
        echo "  ⚠️  WARNING: Embedding model may not match expected"
    fi
fi

# Check 2: Verify data source exists and points to processed/ prefix
echo ""
echo "[2/4] Checking data source configuration..."
DATA_SOURCES=$(aws bedrock-agent list-data-sources \
    --knowledge-base-id "$KB_ID" \
    --region "$AWS_REGION" \
    --query 'dataSourceSummaries[*].dataSourceId' \
    --output text 2>&1) || {
    echo "  ❌ ERROR: Could not list data sources"
    echo "     $DATA_SOURCES"
    ((ERRORS++))
}

if [[ -z "$DATA_SOURCES" ]]; then
    echo "  ❌ ERROR: No data sources found"
    ((ERRORS++))
else
    DATA_SOURCE_ID=$(echo "$DATA_SOURCES" | awk '{print $1}')
    echo "  ✅ Found data source: $DATA_SOURCE_ID"
    
    DS_INFO=$(aws bedrock-agent get-data-source \
        --knowledge-base-id "$KB_ID" \
        --data-source-id "$DATA_SOURCE_ID" \
        --region "$AWS_REGION" 2>&1) || {
        echo "  ❌ ERROR: Could not get data source details"
        ((ERRORS++))
    }
    
    PREFIX=$(echo "$DS_INFO" | jq -r '.dataSource.dataSourceConfiguration.s3Configuration.inclusionPrefixes[0] // ""')
    if [[ "$PREFIX" == "processed/" ]]; then
        echo "  ✅ Data source points to processed/ prefix"
    else
        echo "  ⚠️  WARNING: Data source prefix is '$PREFIX' (expected: processed/)"
    fi
fi

# Check 3: Verify S3 bucket and processed/ prefix are accessible
echo ""
echo "[3/4] Checking S3 bucket accessibility..."
BUCKET_ARN=$(echo "$KB_INFO" | jq -r '.knowledgeBase.storageConfiguration.s3Configuration.bucketArn // ""')
if [[ -z "$BUCKET_ARN" ]]; then
    echo "  ❌ ERROR: Could not determine S3 bucket ARN"
    ((ERRORS++))
else
    BUCKET_NAME=$(echo "$BUCKET_ARN" | sed 's/arn:aws:s3:::\(.*\)/\1/')
    echo "  ✅ S3 bucket: $BUCKET_NAME"
    
    # Check if bucket exists and is accessible
    if aws s3 ls "s3://$BUCKET_NAME" &>/dev/null; then
        echo "  ✅ Bucket is accessible"
        
        # Check processed/ prefix
        if aws s3 ls "s3://$BUCKET_NAME/processed/" &>/dev/null; then
            OBJECT_COUNT=$(aws s3 ls "s3://$BUCKET_NAME/processed/" --recursive | wc -l | tr -d ' ')
            echo "  ✅ processed/ prefix exists with $OBJECT_COUNT objects"
        else
            echo "  ⚠️  WARNING: processed/ prefix does not exist yet (will be created on first upload)"
        fi
    else
        echo "  ❌ ERROR: Bucket is not accessible"
        ((ERRORS++))
    fi
fi

# Check 4: Verify embedding dimensions (if we can determine them)
echo ""
echo "[4/4] Checking embedding dimensions compatibility..."
# Note: Bedrock doesn't expose dimensions directly, but we can verify the model
# For amazon.titan-embed-text-v2:0, dimensions are 1024
if [[ "$EMBEDDING_MODEL" == "amazon.titan-embed-text-v2:0" ]]; then
    if [[ "$EXPECTED_DIMENSIONS" == "1024" ]]; then
        echo "  ✅ Embedding dimensions match expected (1024 for titan-embed-text-v2:0)"
    else
        echo "  ⚠️  WARNING: Expected dimensions ($EXPECTED_DIMENSIONS) may not match model (1024)"
    fi
else
    echo "  ⚠️  WARNING: Unknown embedding model dimensions. Verify manually."
fi

# Summary
echo ""
echo "=========================================="
if [[ $ERRORS -eq 0 ]]; then
    echo "✅ All preflight checks passed!"
    exit 0
else
    echo "❌ Preflight checks failed with $ERRORS error(s)"
    echo "Please fix the errors above before proceeding."
    exit 1
fi
