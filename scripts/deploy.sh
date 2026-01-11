#!/bin/bash
# Deployment script for Terraform infrastructure

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TERRAFORM_DIR="$PROJECT_ROOT/terraform"

# Default values
ACTION="plan"
AWS_REGION="${AWS_REGION:-us-east-1}"
ENVIRONMENT="${ENVIRONMENT:-dev}"

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --action)
            ACTION="$2"
            shift 2
            ;;
        --region)
            AWS_REGION="$2"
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
            echo "  --action ACTION       Terraform action: init, plan, apply, destroy (default: plan)"
            echo "  --region REGION       AWS region (default: us-east-1)"
            echo "  --environment ENV     Environment name (default: dev)"
            echo "  --help                Show this help message"
            echo ""
            echo "Environment variables:"
            echo "  AWS_REGION            AWS region (overrides --region)"
            echo "  AWS_PROFILE           AWS profile to use"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Validate action
if [[ ! "$ACTION" =~ ^(init|plan|apply|destroy|validate)$ ]]; then
    echo "Error: Invalid action: $ACTION"
    echo "Valid actions: init, plan, apply, destroy, validate"
    exit 1
fi

# Check AWS credentials
if ! aws sts get-caller-identity &>/dev/null; then
    echo "Error: AWS credentials not configured"
    echo "Please configure AWS credentials using 'aws configure' or set AWS_PROFILE"
    exit 1
fi

echo "Deploying infrastructure..."
echo "Action: $ACTION"
echo "Region: $AWS_REGION"
echo "Environment: $ENVIRONMENT"
echo ""

cd "$TERRAFORM_DIR"

# Initialize Terraform
if [[ "$ACTION" != "init" ]]; then
    echo "Initializing Terraform..."
    terraform init
fi

# Run Terraform action
case "$ACTION" in
    init)
        terraform init
        ;;
    validate)
        terraform validate
        ;;
    plan)
        terraform plan \
            -var="aws_region=$AWS_REGION" \
            -var="environment=$ENVIRONMENT"
        ;;
    apply)
        terraform apply \
            -var="aws_region=$AWS_REGION" \
            -var="environment=$ENVIRONMENT"
        ;;
    destroy)
        echo "WARNING: This will destroy all infrastructure!"
        read -p "Are you sure? (yes/no): " confirm
        if [[ "$confirm" != "yes" ]]; then
            echo "Aborted"
            exit 0
        fi
        terraform destroy \
            -var="aws_region=$AWS_REGION" \
            -var="environment=$ENVIRONMENT"
        ;;
esac

echo ""
echo "Deployment complete!"
