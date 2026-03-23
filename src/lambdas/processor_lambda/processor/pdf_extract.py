"""PDF text extraction with structure preservation."""
import fitz  # PyMuPDF
import re
from typing import List, Dict, Tuple, Optional
import logging

logger = logging.getLogger(__name__)


class PDFExtractor:
    """Extract text from PDF while preserving structure and formatting hints."""

    def __init__(self, enable_advanced_parsing: bool = False):
        self.enable_advanced_parsing = enable_advanced_parsing

    def extract(self, pdf_path: str) -> Dict:
        """
        Extract text and structure from PDF.
        
        Returns:
            {
                'pages': List[Dict],
                'total_pages': int,
                'metadata': Dict
            }
        """
        doc = fitz.open(pdf_path)
        total_pages = len(doc)  # Save before closing
        pages_data = []
        
        for page_num in range(total_pages):
            page = doc[page_num]
            page_data = self._extract_page(page, page_num)
            pages_data.append(page_data)
        
        metadata = doc.metadata
        
        doc.close()
        
        return {
            'pages': pages_data,
            'total_pages': total_pages,  # Use saved value
            'metadata': metadata
        }

    def _extract_page(self, page, page_num: int) -> Dict:
        """Extract text and structure from a single page."""
        text_blocks = page.get_text("dict")
        
        # Extract text with formatting hints
        lines = []
        headings = []
        
        for block in text_blocks.get("blocks", []):
            if "lines" not in block:
                continue
                
            for line in block["lines"]:
                line_text = ""
                line_font_size = None
                line_is_bold = False
                
                for span in line.get("spans", []):
                    text = span.get("text", "").strip()
                    if not text:
                        continue
                    
                    font_size = span.get("size", 0)
                    flags = span.get("flags", 0)
                    is_bold = bool(flags & 16)  # Bit 4 indicates bold
                    
                    if line_font_size is None:
                        line_font_size = font_size
                    if not line_is_bold:
                        line_is_bold = is_bold
                    
                    line_text += text + " "
                
                line_text = line_text.strip()
                if line_text:
                    lines.append({
                        'text': line_text,
                        'font_size': line_font_size,
                        'is_bold': line_is_bold,
                        'y_pos': line.get("bbox", [0, 0, 0, 0])[1]
                    })
                    
                    # Detect potential headings
                    if self._is_heading_candidate(line_text, line_font_size, line_is_bold):
                        headings.append({
                            'text': line_text,
                            'level': self._estimate_heading_level(line_text, line_font_size, line_is_bold),
                            'page': page_num + 1,
                            'y_pos': line.get("bbox", [0, 0, 0, 0])[1]
                        })
        
        # Extract plain text for fallback
        plain_text = page.get_text()
        
        return {
            'page_num': page_num + 1,
            'lines': lines,
            'headings': headings,
            'plain_text': plain_text
        }

    def _is_heading_candidate(self, text: str, font_size: Optional[float], is_bold: bool) -> bool:
        """Detect if a line is likely a heading."""
        if not text:
            return False
        
        # All caps (likely heading)
        if text.isupper() and len(text) > 3 and len(text) < 100:
            return True
        
        # Numbered heading pattern (e.g., "1.2.3 Section Name")
        if re.match(r'^\d+(\.\d+)*\s+[A-Z]', text):
            return True
        
        # Bold and larger font
        if is_bold and font_size and font_size > 12:
            return True
        
        # Short line, likely heading
        if len(text.split()) <= 8 and font_size and font_size > 10:
            return True
        
        return False

    def _estimate_heading_level(self, text: str, font_size: Optional[float], is_bold: bool) -> int:
        """Estimate heading level (1-3)."""
        # Numbered headings: count depth
        match = re.match(r'^(\d+(\.\d+)*)', text)
        if match:
            depth = match.group(1).count('.') + 1
            return min(depth, 3)
        
        # Font size heuristic
        if font_size:
            if font_size >= 16:
                return 1
            elif font_size >= 14:
                return 2
            else:
                return 3
        
        return 2  # Default

    def detect_code_blocks(self, text: str) -> List[Tuple[int, int]]:
        """
        Detect code block patterns in text.
        Returns list of (start_pos, end_pos) tuples.
        """
        code_patterns = [
            r'^\s*[<>\[\]{}]',  # Lines starting with brackets
            r'^\s*(show|config|set|get|delete|create)\s+',  # CLI commands
            r'^\s*#\s+',  # Comments
            r'^\s*\$\s+',  # Shell prompts
        ]
        
        lines = text.split('\n')
        code_ranges = []
        in_code_block = False
        start_pos = 0
        
        for i, line in enumerate(lines):
            is_code_line = any(re.match(pattern, line, re.IGNORECASE) for pattern in code_patterns)
            
            if is_code_line and not in_code_block:
                in_code_block = True
                start_pos = sum(len(l) + 1 for l in lines[:i])
            elif not is_code_line and in_code_block:
                in_code_block = False
                end_pos = sum(len(l) + 1 for l in lines[:i])
                code_ranges.append((start_pos, end_pos))
        
        if in_code_block:
            end_pos = len(text)
            code_ranges.append((start_pos, end_pos))
        
        return code_ranges
