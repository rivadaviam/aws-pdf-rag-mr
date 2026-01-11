FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY src/processor/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy processor code
COPY src/processor/ /app/

# Set Python path
ENV PYTHONPATH=/app

# Entry point
ENTRYPOINT ["python", "-m", "main"]
