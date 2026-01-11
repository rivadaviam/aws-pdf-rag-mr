#!/bin/bash
# Build and push Docker image to ECR

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Default values
AWS_REGION="${AWS_REGION:-us-east-1}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
ENVIRONMENT="${ENVIRONMENT:-dev}"

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --region)
            AWS_REGION="$2"
            shift 2
            ;;
        --tag)
            IMAGE_TAG="$2"
            shift 2
            ;;
        --environment)
            ENVIRONMENT="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --region REGION       AWS region (default: us-east-1)"
            echo "  --tag TAG             Image tag (default: latest)"
            echo "  --environment ENV     Environment name (default: dev)"
            echo "  --help                Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Get AWS account ID
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
if [[ -z "$ACCOUNT_ID" ]]; then
    echo "Error: Could not get AWS account ID. Check AWS credentials."
    exit 1
fi

# ECR repository name (should match Terraform output)
REPO_NAME="pdf-rag-${ENVIRONMENT}-processor"
ECR_REPO="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${REPO_NAME}"

echo "Building Docker image..."
echo "Repository: $ECR_REPO"
echo "Tag: $IMAGE_TAG"
echo ""

# Login to ECR
echo "Logging in to ECR..."
aws ecr get-login-password --region "$AWS_REGION" | \
    docker login --username AWS --password-stdin "$ECR_REPO"

# Check if repository exists, create if not
if ! aws ecr describe-repositories --repository-names "$REPO_NAME" --region "$AWS_REGION" &>/dev/null; then
    echo "Creating ECR repository: $REPO_NAME"
    aws ecr create-repository \
        --repository-name "$REPO_NAME" \
        --region "$AWS_REGION" \
        --image-scanning-configuration scanOnPush=true
fi

# Build image
echo "Building image..."
cd "$PROJECT_ROOT"
docker build -t "$REPO_NAME:$IMAGE_TAG" -f Dockerfile .

# Tag for ECR
docker tag "$REPO_NAME:$IMAGE_TAG" "$ECR_REPO:$IMAGE_TAG"

# Push to ECR
echo "Pushing image to ECR..."
docker push "$ECR_REPO:$IMAGE_TAG"

echo ""
echo "Successfully pushed: $ECR_REPO:$IMAGE_TAG"
