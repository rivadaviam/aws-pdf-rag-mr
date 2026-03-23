"""Write chunks to S3 or local filesystem."""
import json
import os
from typing import List, Dict, Optional
import boto3
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class ChunkWriter:
    """Write chunks to output (S3 or local)."""

    def __init__(self, output_path: str, use_s3: bool = False, s3_bucket: Optional[str] = None):
        """
        Args:
            output_path: Local path or S3 prefix
            use_s3: Whether to write to S3
            s3_bucket: S3 bucket name (if use_s3)
        """
        self.output_path = output_path
        self.use_s3 = use_s3
        self.s3_bucket = s3_bucket
        self.s3_client = boto3.client('s3') if use_s3 else None

    def write_chunks(self, chunks: List[Dict], doc_set: str, version: str) -> str:
        """
        Write chunks to output.
        
        Returns:
            Path/prefix where chunks were written
        """
        if self.use_s3:
            return self._write_to_s3(chunks, doc_set, version)
        else:
            return self._write_to_local(chunks, doc_set, version)

    def write_manifest(self, manifest: Dict, doc_set: str, version: str) -> str:
        """Write manifest.json to metadata/ prefix (outside processed/ to avoid Bedrock ingestion)."""
        manifest_json = json.dumps(manifest, indent=2)
        
        if self.use_s3:
            # Write to metadata/ prefix instead of processed/ to avoid Bedrock ingestion
            # Bedrock monitors processed/ prefix, so manifest.json should be elsewhere
            key = f"metadata/{doc_set}/{version}/manifest.json"
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=key,
                Body=manifest_json.encode('utf-8'),
                ContentType='application/json'
            )
            return key
        else:
            # For local filesystem, still write relative to output_path for consistency
            output_dir = Path(self.output_path) / doc_set / version
            output_dir.mkdir(parents=True, exist_ok=True)
            
            manifest_path = output_dir / "manifest.json"
            manifest_path.write_text(manifest_json)
            return str(manifest_path)

    def _write_to_s3(self, chunks: List[Dict], doc_set: str, version: str) -> str:
        """Write chunks to S3 (one file per chunk)."""
        prefix = f"{self.output_path}/{doc_set}/{version}/"
        
        for i, chunk in enumerate(chunks):
            chunk_id = chunk.get('metadata', {}).get('chunk_id', f"chunk-{i:04d}")
            
            # Write as Markdown
            md_key = f"{prefix}{chunk_id}.md"
            md_content = self._chunk_to_markdown(chunk)
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=md_key,
                Body=md_content.encode('utf-8'),
                ContentType='text/markdown'
            )
            
            # Write metadata as JSON
            metadata_key = f"{prefix}{chunk_id}.metadata.json"
            metadata_json = json.dumps(chunk.get('metadata', {}), indent=2)
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=metadata_key,
                Body=metadata_json.encode('utf-8'),
                ContentType='application/json'
            )
        
        logger.info(f"Wrote {len(chunks)} chunks to s3://{self.s3_bucket}/{prefix}")
        return prefix

    def _write_to_local(self, chunks: List[Dict], doc_set: str, version: str) -> str:
        """Write chunks to local filesystem."""
        output_dir = Path(self.output_path) / doc_set / version
        output_dir.mkdir(parents=True, exist_ok=True)
        
        for i, chunk in enumerate(chunks):
            chunk_id = chunk.get('metadata', {}).get('chunk_id', f"chunk-{i:04d}")
            
            # Write as Markdown
            md_path = output_dir / f"{chunk_id}.md"
            md_content = self._chunk_to_markdown(chunk)
            md_path.write_text(md_content)
            
            # Write metadata
            metadata_path = output_dir / f"{chunk_id}.metadata.json"
            metadata_json = json.dumps(chunk.get('metadata', {}), indent=2)
            metadata_path.write_text(metadata_json)
        
        logger.info(f"Wrote {len(chunks)} chunks to {output_dir}")
        return str(output_dir)

    def _chunk_to_markdown(self, chunk: Dict) -> str:
        """Convert chunk to Markdown format."""
        lines = []
        
        # Heading path
        heading_path = chunk.get('metadata', {}).get('heading_path', [])
        if heading_path:
            level = len(heading_path)
            heading = heading_path[-1]
            lines.append('#' * min(level, 6) + f' {heading}\n')
        
        # Command (if present)
        command = chunk.get('metadata', {}).get('command')
        if command:
            lines.append(f"**Command:** `{command}`\n")
        
        # Content type
        content_type = chunk.get('metadata', {}).get('content_type', 'prose')
        if content_type != 'prose':
            lines.append(f"**Type:** {content_type}\n")
        
        # Text content
        lines.append('\n' + chunk.get('text', ''))
        
        # Metadata footer
        metadata = chunk.get('metadata', {})
        lines.append(f"\n\n---\n")
        lines.append(f"*Source: {metadata.get('source_pdf', 'unknown')} | ")
        lines.append(f"Pages: {metadata.get('page_range', 'unknown')} | ")
        lines.append(f"Chunk ID: {metadata.get('chunk_id', 'unknown')}*")
        
        return '\n'.join(lines)
