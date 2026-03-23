"""Text cleaning: remove headers/footers, de-hyphenate, fix line wraps."""
import re
from typing import List, Dict
from collections import Counter
import logging

logger = logging.getLogger(__name__)


class TextCleaner:
    """Clean extracted PDF text."""

    def __init__(self, header_footer_threshold: float = 0.3):
        """
        Args:
            header_footer_threshold: Minimum frequency to consider a line a header/footer
        """
        self.header_footer_threshold = header_footer_threshold

    def clean(self, pages: List[Dict]) -> List[Dict]:
        """
        Clean text across all pages.
        
        Args:
            pages: List of page dicts with 'lines' and 'plain_text'
        
        Returns:
            List of cleaned page dicts
        """
        # Identify headers/footers
        header_footer_lines = self._identify_headers_footers(pages)
        
        cleaned_pages = []
        for page in pages:
            cleaned = self._clean_page(page, header_footer_lines)
            cleaned_pages.append(cleaned)
        
        return cleaned_pages

    def _identify_headers_footers(self, pages: List[Dict]) -> set:
        """Identify repeating header/footer lines across pages."""
        line_counts = Counter()
        
        for page in pages:
            lines = page.get('lines', [])
            # Check first 3 and last 3 lines of each page
            for i, line_data in enumerate(lines):
                if i < 3 or i >= len(lines) - 3:
                    text = line_data.get('text', '').strip()
                    if text and len(text) < 200:  # Headers/footers are usually short
                        line_counts[text] += 1
        
        # Lines appearing in more than threshold of pages are likely headers/footers
        threshold_count = max(1, int(len(pages) * self.header_footer_threshold))
        header_footer_lines = {
            line for line, count in line_counts.items()
            if count >= threshold_count
        }
        
        logger.info(f"Identified {len(header_footer_lines)} header/footer lines")
        return header_footer_lines

    def _clean_page(self, page: Dict, header_footer_lines: set) -> Dict:
        """Clean a single page."""
        lines = page.get('lines', [])
        plain_text = page.get('plain_text', '')
        
        # Remove header/footer lines
        filtered_lines = [
            line for line in lines
            if line.get('text', '').strip() not in header_footer_lines
        ]
        
        # Reconstruct text from filtered lines
        cleaned_text = '\n'.join(line.get('text', '') for line in filtered_lines)
        
        # Remove duplicate lines FIRST (before other processing that might merge lines)
        cleaned_text = self._remove_duplicate_lines(cleaned_text)
        
        # De-hyphenate
        cleaned_text = self._dehyphenate(cleaned_text)
        
        # Fix line wraps (join wrapped paragraphs)
        cleaned_text = self._fix_line_wraps(cleaned_text)
        
        # Remove duplicate paragraphs (after line wrapping)
        cleaned_text = self._remove_duplicate_paragraphs(cleaned_text)
        
        # Remove excessive whitespace
        cleaned_text = self._normalize_whitespace(cleaned_text)
        
        return {
            **page,
            'cleaned_text': cleaned_text,
            'lines': filtered_lines
        }

    def _dehyphenate(self, text: str) -> str:
        """Remove hyphenation at line breaks."""
        # Pattern: word ending with hyphen, followed by newline, followed by continuation
        # e.g., "exam-\nple" -> "example"
        pattern = r'(\w+)-\s*\n\s*(\w+)'
        
        def replace(match):
            return match.group(1) + match.group(2)
        
        text = re.sub(pattern, replace, text)
        return text

    def _fix_line_wraps(self, text: str) -> str:
        """Join wrapped lines within paragraphs while preserving lists and code blocks."""
        lines = text.split('\n')
        result = []
        current_paragraph = []
        
        for line in lines:
            stripped = line.strip()
            
            if not stripped:
                # Empty line: flush current paragraph
                if current_paragraph:
                    result.append(' '.join(current_paragraph))
                    current_paragraph = []
                result.append('')
            elif self._is_list_item(stripped) or self._is_code_line(stripped):
                # List item or code: flush paragraph and keep as-is
                if current_paragraph:
                    result.append(' '.join(current_paragraph))
                    current_paragraph = []
                result.append(stripped)
            elif stripped.endswith(('.', '!', '?', ':', ';')):
                # End of sentence: add to paragraph and flush
                current_paragraph.append(stripped)
                result.append(' '.join(current_paragraph))
                current_paragraph = []
            else:
                # Continuation: add to current paragraph
                current_paragraph.append(stripped)
        
        # Flush remaining paragraph
        if current_paragraph:
            result.append(' '.join(current_paragraph))
        
        return '\n'.join(result)

    def _is_list_item(self, line: str) -> bool:
        """Check if line is a list item."""
        patterns = [
            r'^\s*[-*•]\s+',  # Bullet
            r'^\s*\d+[.)]\s+',  # Numbered
            r'^\s*[a-z][.)]\s+',  # Lettered
        ]
        return any(re.match(p, line) for p in patterns)

    def _is_code_line(self, line: str) -> bool:
        """Check if line looks like code/CLI."""
        patterns = [
            r'^\s*[<>\[\]{}]',  # Brackets
            r'^\s*(show|config|set|get|delete|create|run|exec)\s+',  # Commands
            r'^\s*#\s+',  # Comments
            r'^\s*\$\s+',  # Shell prompt
            r'^\s*[A-Z_][A-Z0-9_]+=',  # Environment variable
        ]
        return any(re.match(p, line, re.IGNORECASE) for p in patterns)

    def _remove_duplicate_lines(self, text: str) -> str:
        """Remove consecutive duplicate lines."""
        lines = text.split('\n')
        result = []
        prev_normalized = None
        
        for line in lines:
            stripped = line.strip()
            
            # Always keep empty lines
            if not stripped:
                result.append(line)
                prev_normalized = None
                continue
            
            # Normalize line for comparison (remove extra spaces)
            normalized = re.sub(r'\s+', ' ', stripped)
            
            # Check if this line is the same as previous (consecutive duplicate)
            if normalized == prev_normalized:
                # Skip duplicate line
                logger.debug(f"Skipping duplicate line: {normalized[:100]}...")
                continue
            else:
                # Different line, add it
                result.append(line)
                prev_normalized = normalized
        
        return '\n'.join(result)
    
    def _remove_duplicate_paragraphs(self, text: str) -> str:
        """Remove consecutive duplicate paragraphs."""
        # Split by double newlines (paragraphs)
        paragraphs = text.split('\n\n')
        result = []
        prev_para = None
        
        for para in paragraphs:
            # Normalize paragraph (remove extra whitespace)
            normalized = re.sub(r'\s+', ' ', para.strip())
            
            # Skip if empty or very short (likely not meaningful)
            if len(normalized) < 10:
                result.append(para)
                prev_para = None
                continue
            
            # Check if this paragraph is the same as previous
            if normalized == prev_para:
                # Skip duplicate paragraph
                continue
            else:
                result.append(para)
                prev_para = normalized
        
        return '\n\n'.join(result)

    def _normalize_whitespace(self, text: str) -> str:
        """Remove excessive whitespace."""
        # Multiple spaces -> single space
        text = re.sub(r' +', ' ', text)
        # Multiple newlines -> max 2 newlines
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()
