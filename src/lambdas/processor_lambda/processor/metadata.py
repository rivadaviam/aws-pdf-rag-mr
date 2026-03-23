"""Metadata generation and hash-based deduplication."""
import hashlib
import json
import os
from typing import List, Dict, Optional
from datetime import datetime
import subprocess
import logging

logger = logging.getLogger(__name__)


class MetadataGenerator:
    """Generate metadata and handle deduplication."""

    def generate_manifest(
        self,
        chunks: List[Dict],
        source_pdf: str,
        doc_set: str,
        version: str,
        total_pages: int
    ) -> Dict:
        """Generate manifest.json with processing summary."""
        # Get git SHA if available
        git_sha = self._get_git_sha()
        
        # Calculate checksums (source_pdf can be full path or just filename)
        pdf_hash = None
        if source_pdf:
            # Try to calculate hash if it's a valid file path
            if os.path.exists(source_pdf):
                pdf_hash = self._calculate_file_hash(source_pdf)
            else:
                # If it's just a filename, log warning but continue
                logger.warning(f"Could not calculate file hash: file not found: {source_pdf}")
        
        # Estimate total tokens
        total_tokens = sum(chunk.get('metadata', {}).get('token_count', 0) for chunk in chunks)
        
        # Extract top headings
        top_headings = self._extract_top_headings(chunks)
        
        return {
            'source_pdf': source_pdf,
            'doc_set': doc_set,
            'version': version,
            'processing_timestamp': datetime.utcnow().isoformat() + 'Z',
            'git_sha': git_sha,
            'pdf_checksum': pdf_hash,
            'total_pages': total_pages,
            'chunk_count': len(chunks),
            'total_tokens_estimate': total_tokens,
            'top_headings': top_headings,
            'chunk_hashes': [self._hash_chunk(chunk) for chunk in chunks]
        }

    def hash_chunk(self, chunk: Dict) -> str:
        """Generate hash for a chunk (for deduplication)."""
        return self._hash_chunk(chunk)

    def _hash_chunk(self, chunk: Dict) -> str:
        """Internal: generate normalized hash for chunk."""
        # Normalize text: lowercase, remove extra whitespace
        text = chunk.get('text', '').lower().strip()
        text = ' '.join(text.split())
        
        # Include key metadata in hash
        metadata = chunk.get('metadata', {})
        key_parts = [
            text,
            str(metadata.get('command', '')),
            str(metadata.get('heading_path', []))
        ]
        
        content = '|'.join(key_parts)
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def _calculate_file_hash(self, file_path: str) -> Optional[str]:
        """Calculate SHA256 hash of file."""
        try:
            with open(file_path, 'rb') as f:
                return hashlib.sha256(f.read()).hexdigest()
        except Exception as e:
            logger.warning(f"Could not calculate file hash: {e}")
            return None

    def _get_git_sha(self) -> Optional[str]:
        """Get current git SHA."""
        try:
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()[:8]  # Short SHA
        except Exception:
            pass
        return None

    def _extract_top_headings(self, chunks: List[Dict], top_n: int = 10) -> List[str]:
        """Extract most common top-level headings."""
        headings = []
        for chunk in chunks:
            heading_path = chunk.get('metadata', {}).get('heading_path', [])
            if heading_path:
                headings.append(heading_path[0])
        
        # Count and return top N
        from collections import Counter
        counter = Counter(headings)
        return [h for h, _ in counter.most_common(top_n)]

    def should_skip_chunk(self, chunk: Dict, existing_hashes: set) -> bool:
        """Check if chunk should be skipped (already exists)."""
        chunk_hash = self._hash_chunk(chunk)
        return chunk_hash in existing_hashes
