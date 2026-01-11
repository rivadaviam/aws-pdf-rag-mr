#!/bin/bash
# Local development script to run PDF processor

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PROCESSOR_DIR="$PROJECT_ROOT/src/processor"

# Default values
INPUT_PDF=""
OUTPUT_DIR="$PROJECT_ROOT/out"
DOC_SET="test-doc"
VERSION="v1.0.0"
TARGET_TOKENS=450
OVERLAP_TOKENS=75

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --input)
            INPUT_PDF="$2"
            shift 2
            ;;
        --out)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --doc-set)
            DOC_SET="$2"
            shift 2
            ;;
        --version)
            VERSION="$2"
            shift 2
            ;;
        --target-tokens)
            TARGET_TOKENS="$2"
            shift 2
            ;;
        --overlap-tokens)
            OVERLAP_TOKENS="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --input PATH          Input PDF file (required)"
            echo "  --out PATH            Output directory (default: ./out)"
            echo "  --doc-set NAME        Document set identifier (default: test-doc)"
            echo "  --version VERSION     Version identifier (default: v1.0.0)"
            echo "  --target-tokens N     Target tokens per chunk (default: 450)"
            echo "  --overlap-tokens N    Overlap tokens (default: 75)"
            echo "  --help                Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Validate input
if [[ -z "$INPUT_PDF" ]]; then
    echo "Error: --input is required"
    exit 1
fi

# Convert to absolute path if relative
if [[ "$INPUT_PDF" != /* ]]; then
    # Relative path - make it absolute from current directory
    INPUT_PDF="$(cd "$(dirname "$INPUT_PDF")" && pwd)/$(basename "$INPUT_PDF")"
fi

if [[ ! -f "$INPUT_PDF" ]]; then
    echo "Error: Input file not found: $INPUT_PDF"
    exit 1
fi

# Convert output directory to absolute path
if [[ "$OUTPUT_DIR" != /* ]]; then
    OUTPUT_DIR="$PROJECT_ROOT/$OUTPUT_DIR"
fi

# Create virtual environment if it doesn't exist
VENV_DIR="$PROJECT_ROOT/venv"
if [[ ! -d "$VENV_DIR" ]]; then
    echo "Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
fi

# Activate virtual environment
echo "Activating virtual environment..."
source "$VENV_DIR/bin/activate"

# Install dependencies
echo "Installing dependencies..."
pip install -q --upgrade pip
pip install -q -r "$PROCESSOR_DIR/requirements.txt"

# Run processor
echo "Processing PDF: $INPUT_PDF"
echo "Output directory: $OUTPUT_DIR"
echo "Doc set: $DOC_SET"
echo "Version: $VERSION"
echo ""

# Ensure output directory exists
mkdir -p "$OUTPUT_DIR"

cd "$PROCESSOR_DIR"
python -m main \
    --input "$INPUT_PDF" \
    --out "$OUTPUT_DIR" \
    --doc-set "$DOC_SET" \
    --version "$VERSION" \
    --target-tokens "$TARGET_TOKENS" \
    --overlap-tokens "$OVERLAP_TOKENS"

echo ""
echo "Processing complete! Output written to: $OUTPUT_DIR/$DOC_SET/$VERSION/"
