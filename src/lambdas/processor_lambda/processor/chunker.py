"""Smart chunking: optimized for RAG performance with command/section awareness."""
import re
from typing import List, Dict, Optional, Tuple
import tiktoken
import logging

logger = logging.getLogger(__name__)


class Chunker:
    """Chunker optimized for RAG with better command grouping, filtering, and automatic large chunk splitting."""

    def __init__(
        self,
        target_tokens: int = 500,
        overlap_tokens: int = 100,
        min_chunk_tokens: int = 150,  # Increased minimum
        max_chunk_tokens: int = 1000,  # Increased maximum
        filter_boilerplate: bool = True
    ):
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens
        self.min_chunk_tokens = min_chunk_tokens
        self.max_chunk_tokens = max_chunk_tokens
        self.filter_boilerplate = filter_boilerplate
        self.encoding = tiktoken.get_encoding("cl100k_base")
        
        # Patterns for filtering boilerplate
        self.boilerplate_patterns = [
            r'^.*(table of contents|contents|index).*$',
            r'^.*(copyright|trademark|all rights reserved).*$',
            r'^.*(specifications are subject to change).*$',
            r'^.*(preface|introduction).*$',
            r'^[IVX]+$',  # Roman numerals only
            r'^\.{20,}',  # Dots only
            r'^[0-9\s\.]+$',  # Numbers and dots only
            r'^.*chapter\s+\d+.*$',  # Chapter headings in TOC
            r'^.*\d+\s+\.{10,}\s+\d+.*$',  # TOC format: "1 ........... 10"
        ]
        
        # Patterns for detecting TOC/list content
        self.toc_patterns = [
            r'^[IVX]+\s+',  # Roman numeral at start
            r'^Chapter\s+\d+',  # Chapter references
            r'\.{10,}',  # Many dots (TOC format)
            r'^\d+\s+\.{5,}\s+\d+',  # Page number format
        ]

    def chunk(self, pages: List[Dict], doc_set: str, version: str, source_pdf: str) -> List[Dict]:
        """Chunk cleaned pages with improved logic."""
        # Filter out boilerplate pages first
        filtered_pages = self._filter_boilerplate_pages(pages) if self.filter_boilerplate else pages
        
        # Build document outline
        outline = self._build_outline(filtered_pages)
        
        # Group by command sections (improved detection)
        command_sections = self._group_by_commands(filtered_pages, outline)
        
        # Remove duplicate content from sections (after grouping pages)
        command_sections = self._deduplicate_sections(command_sections)
        
        # Chunk each command section
        chunks = []
        chunk_id = 0
        
        for section in command_sections:
            section_chunks = self._chunk_command_section(section, chunk_id)
            # Filter out chunks that are too small or boilerplate
            section_chunks = [c for c in section_chunks if self._is_valid_chunk(c)]
            chunks.extend(section_chunks)
            chunk_id += len(section_chunks)
        
        # Add metadata and final validation for chunks >2000 tokens
        final_chunks = []
        force_split_threshold = 2000
        
        for i, chunk in enumerate(chunks):
            chunk_text = chunk.get('text', '')
            chunk_tokens = len(self.encoding.encode(chunk_text))
            
            # If chunk is still too large, force split it one more time
            if chunk_tokens > force_split_threshold:
                logger.debug(f"Final validation: splitting chunk {i} with {chunk_tokens} tokens")
                # Extract original text
                original_text = chunk_text
                if original_text.startswith("## Command:"):
                    lines = original_text.split('\n')
                    header_end = 0
                    for j, line in enumerate(lines):
                        if line.strip() and not line.startswith('#') and not line.startswith('**') and not line.startswith('---'):
                            header_end = j
                            break
                    original_text = '\n'.join(lines[header_end:])
                if '*Source:' in original_text:
                    original_text = original_text.split('*Source:')[0].strip()
                
                # Force split with very conservative threshold
                content_max = force_split_threshold - 250  # Reserve 250 tokens for formatting
                # Create section dict from chunk
                section_dict = {
                    'heading_path': chunk.get('heading_path', []),
                    'command': chunk.get('command'),
                    'pages': [int(p) for p in chunk.get('page_range', '1-1').split('-')] if chunk.get('page_range') else [1]
                }
                split_chunks = self._force_split_large_chunk(original_text, section_dict, content_max)
                
                # Format and add each split chunk
                for split_chunk in split_chunks:
                    formatted_text = self._format_command_chunk(split_chunk.get('text', ''), chunk)
                    formatted_tokens = len(self.encoding.encode(formatted_text))
                    
                    # If still too large, use fixed-size split as last resort
                    if formatted_tokens > force_split_threshold:
                        logger.warning(f"Chunk still large after force split: {formatted_tokens} tokens, using fixed-size split")
                        # Fixed-size split as last resort
                        raw_text = split_chunk.get('text', '')
                        fixed_chunks = self._fixed_size_split(raw_text, section_dict, content_max)
                        for fixed_chunk in fixed_chunks:
                            fixed_formatted = self._format_command_chunk(fixed_chunk.get('text', ''), section_dict)
                            fixed_chunk['text'] = fixed_formatted
                            final_chunks.append(fixed_chunk)
                    else:
                        split_chunk['text'] = formatted_text
                        final_chunks.append(split_chunk)
            else:
                final_chunks.append(chunk)
        
        # Add metadata to all final chunks
        for i, chunk in enumerate(final_chunks):
            chunk['metadata'] = {
                'chunk_id': f"{doc_set}-{version}-{i:04d}",
                'doc_set': doc_set,
                'version': version,
                'source_pdf': source_pdf,
                'page_range': chunk.get('page_range', ''),
                'heading_path': chunk.get('heading_path', []),
                'command': chunk.get('command'),
                'content_type': chunk.get('content_type', 'prose'),
                'token_count': len(self.encoding.encode(chunk.get('text', '')))
            }
        
        logger.info(f"Created {len(final_chunks)} valid chunks (filtered from {chunk_id} total)")
        return final_chunks

    def _filter_boilerplate_pages(self, pages: List[Dict]) -> List[Dict]:
        """Filter out pages that are likely boilerplate (TOC, copyright, etc.)."""
        filtered = []
        for page in pages:
            text = page.get('cleaned_text', '').lower()
            
            # Skip if page is mostly boilerplate
            boilerplate_score = sum(
                1 for pattern in self.boilerplate_patterns
                if re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            )
            
            # If more than 2 boilerplate patterns match, likely boilerplate
            if boilerplate_score >= 2:
                logger.debug(f"Skipping boilerplate page {page['page_num']}")
                continue
            
            # Skip if page is mostly just numbers/dots (TOC)
            non_whitespace = re.sub(r'\s', '', text)
            if len(non_whitespace) < 50:  # Very short content
                continue
            
            filtered.append(page)
        
        logger.info(f"Filtered {len(pages) - len(filtered)} boilerplate pages")
        return filtered

    def _build_outline(self, pages: List[Dict]) -> List[Dict]:
        """Build document outline from headings."""
        outline = []
        for page in pages:
            headings = page.get('headings', [])
            for heading in headings:
                outline.append({
                    'text': heading['text'],
                    'level': heading['level'],
                    'page': heading['page'],
                    'y_pos': heading.get('y_pos', 0)
                })
        return outline

    def _group_by_commands(self, pages: List[Dict], outline: List[Dict]) -> List[Dict]:
        """Group content by CLI commands with improved detection."""
        sections = []
        current_section = None
        
        for page in pages:
            page_num = page['page_num']
            text = page.get('cleaned_text', '')
            
            # Find headings on this page
            page_headings = [h for h in outline if h['page'] == page_num]
            
            for heading in page_headings:
                heading_text = heading['text'].strip()
                
                # Detect if this is a command heading
                command = self._detect_command_improved(heading_text)
                
                if command:
                    # Close previous section
                    if current_section and self._is_valid_section(current_section):
                        sections.append(current_section)
                    
                    # Start new command section
                    current_section = {
                        'heading': heading_text,
                        'level': heading['level'],
                        'heading_path': self._get_heading_path(heading, outline),
                        'command': command,
                        'pages': [page_num],
                        'text': text,
                        'start_page': page_num
                    }
                elif current_section:
                    # Continue current section
                    if current_section['text']:
                        current_section['text'] += '\n\n' + text
                    else:
                        current_section['text'] = text
                    if page_num not in current_section['pages']:
                        current_section['pages'].append(page_num)
            
            # If no command detected but we have content, add to current section or create prose section
            if not page_headings and text.strip():
                if current_section:
                    current_section['text'] += '\n\n' + text
                    if page_num not in current_section['pages']:
                        current_section['pages'].append(page_num)
                else:
                    # Create a prose section for content without clear command
                    current_section = {
                        'heading': 'General Information',
                        'level': 1,
                        'heading_path': [],
                        'command': None,
                        'pages': [page_num],
                        'text': text,
                        'start_page': page_num
                    }
        
        if current_section and self._is_valid_section(current_section):
            sections.append(current_section)
        
        return sections

    def _deduplicate_sections(self, sections: List[Dict]) -> List[Dict]:
        """Remove duplicate content from sections after grouping pages."""
        deduplicated = []
        for section in sections:
            text = section.get('text', '')
            if not text:
                deduplicated.append(section)
                continue
            
            # Remove duplicate lines
            text = self._remove_duplicate_lines(text)
            
            # Remove duplicate paragraphs
            text = self._remove_duplicate_paragraphs(text)
            
            # Update section with deduplicated text
            section['text'] = text
            deduplicated.append(section)
        
        return deduplicated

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

    def _detect_command_improved(self, text: str) -> Optional[str]:
        """Improved command detection for CLI manuals."""
        text = text.strip()
        
        # Skip obvious non-commands
        skip_patterns = [
            r'^chapter\s+\d+',
            r'^table\s+of\s+contents',
            r'^preface',
            r'^introduction',
            r'^[IVX]+$',  # Roman numerals
            r'^\.{10,}',  # Dots
        ]
        
        for pattern in skip_patterns:
            if re.match(pattern, text, re.IGNORECASE):
                return None
        
        # Command patterns (more specific)
        command_patterns = [
            r'^([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})\s*$',  # CLI commands
            r'^([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})\s*:',  # With colon
            r'^([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})\s*\(',  # With parens
            r'^(show\s+[a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})',  # Show commands
            r'^(config\s+[a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})',  # Config commands
        ]
        
        for pattern in command_patterns:
            match = re.match(pattern, text, re.IGNORECASE)
            if match:
                cmd = match.group(1).strip().lower()
                # Additional validation: command should have reasonable length
                if 3 <= len(cmd) <= 50:
                    return cmd
        
        return None

    def _get_heading_path(self, heading: Dict, outline: List[Dict]) -> List[str]:
        """Get the path of headings leading to this one."""
        path = []
        try:
            heading_idx = outline.index(heading)
            for i in range(heading_idx, -1, -1):
                h = outline[i]
                if h['level'] < heading['level']:
                    path.insert(0, h['text'])
                elif h == heading:
                    path.append(h['text'])
                    break
        except ValueError:
            pass
        return path

    def _chunk_command_section(self, section: Dict, start_chunk_id: int) -> List[Dict]:
        """Chunk a command section intelligently, keeping command info together."""
        text = section['text']
        tokens = self.encoding.encode(text)
        
        # Force split if chunk is extremely large (>2000 tokens)
        # Use lower threshold to account for formatting overhead
        force_split_threshold = 2000
        content_max_tokens = force_split_threshold - 200  # Reserve 200 tokens for formatting
        
        # If section fits in one chunk and is not too large, return as-is
        if len(tokens) <= self.max_chunk_tokens and len(tokens) <= content_max_tokens:
            return [{
                'text': self._format_command_chunk(text, section),
                'heading_path': section['heading_path'],
                'command': section['command'],
                'content_type': self._detect_content_type_improved(text),
                'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
            }]
        
        # If chunk is extremely large, force split by lines/paragraphs
        if len(tokens) > content_max_tokens:
            return self._force_split_large_chunk(text, section, content_max_tokens)
        
        # Split by semantic boundaries (Syntax, Parameters, Examples, etc.)
        semantic_parts = self._split_by_semantic_boundaries(text)
        
        chunks = []
        current_chunk_parts = []
        current_tokens = 0
        
        for part in semantic_parts:
            part_tokens = len(self.encoding.encode(part))
            
            # If adding this part would exceed max, flush current chunk
            if current_tokens + part_tokens > self.max_chunk_tokens and current_chunk_parts:
                chunk_text = '\n\n'.join(current_chunk_parts)
                chunk_tokens = len(self.encoding.encode(chunk_text))
                
                # If chunk is still too large, force split it
                if chunk_tokens > content_max_tokens:
                    # Remove formatting to get original text
                    original_text = chunk_text
                    if original_text.startswith("## Command:"):
                        lines = original_text.split('\n')
                        header_end = 0
                        for i, line in enumerate(lines):
                            if line.strip() and not line.startswith('#') and not line.startswith('**'):
                                header_end = i
                                break
                        original_text = '\n'.join(lines[header_end:])
                    
                    split_chunks = self._force_split_large_chunk(original_text, section, content_max_tokens)
                    chunks.extend(split_chunks)
                else:
                    chunks.append({
                        'text': self._format_command_chunk(chunk_text, section),
                        'heading_path': section['heading_path'],
                        'command': section['command'],
                        'content_type': self._detect_content_type_improved(chunk_text),
                        'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
                    })
                
                # Start new chunk with overlap
                if self.overlap_tokens > 0 and chunks:
                    overlap = self._get_overlap_text(chunk_text, self.overlap_tokens)
                    current_chunk_parts = [overlap, part]
                    current_tokens = len(self.encoding.encode(overlap)) + part_tokens
                else:
                    current_chunk_parts = [part]
                    current_tokens = part_tokens
            else:
                current_chunk_parts.append(part)
                current_tokens += part_tokens
        
        # Flush remaining
        if current_chunk_parts:
            chunk_text = '\n\n'.join(current_chunk_parts)
            chunks.append({
                'text': self._format_command_chunk(chunk_text, section),
                'heading_path': section['heading_path'],
                'command': section['command'],
                'content_type': self._detect_content_type_improved(chunk_text),
                'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
            })
        
        # Final validation: force split any chunks that are still too large (>2000 tokens)
        final_chunks = []
        force_split_threshold = 2000
        content_max_tokens = force_split_threshold - 200  # Reserve 200 tokens for formatting overhead
        
        for chunk in chunks:
            chunk_text = chunk['text']
            chunk_tokens = len(self.encoding.encode(chunk_text))
            
            if chunk_tokens > force_split_threshold:
                # This chunk is still too large, force split it
                logger.debug(f"Force splitting chunk with {chunk_tokens} tokens")
                # Extract original text (remove formatting)
                original_text = chunk_text
                # Remove command header if present
                if original_text.startswith("## Command:"):
                    lines = original_text.split('\n')
                    # Find where command header ends
                    header_end = 0
                    for i, line in enumerate(lines):
                        if line.strip() and not line.startswith('#') and not line.startswith('**') and not line.startswith('---'):
                            header_end = i
                            break
                    original_text = '\n'.join(lines[header_end:])
                
                # Remove footer if present
                if '*Source:' in original_text:
                    original_text = original_text.split('*Source:')[0].strip()
                
                # Force split the original text
                split_chunks = self._force_split_large_chunk(original_text, section, content_max_tokens)
                
                # Verify all split chunks are within limit (with formatting)
                # Use iterative approach to ensure all chunks are < threshold
                verified_chunks = []
                chunks_to_check = split_chunks[:]  # Copy list
                max_iterations = 5  # Prevent infinite loops
                iteration = 0
                
                while chunks_to_check and iteration < max_iterations:
                    iteration += 1
                    remaining_chunks = []
                    
                    for split_chunk in chunks_to_check:
                        # Format to get final size
                        formatted_text = self._format_command_chunk(
                            split_chunk.get('text', ''),
                            section
                        )
                        formatted_tokens = len(self.encoding.encode(formatted_text))
                        
                        if formatted_tokens > force_split_threshold:
                            # Still too large, split again
                            logger.debug(f"Iteration {iteration}: splitting chunk with {formatted_tokens} tokens")
                            content = split_chunk.get('text', '')
                            
                            # Use progressively smaller threshold
                            recursive_max = max(500, content_max_tokens - (iteration * 50))
                            recursive_chunks = self._force_split_large_chunk(content, section, recursive_max)
                            remaining_chunks.extend(recursive_chunks)
                        else:
                            split_chunk['text'] = formatted_text
                            verified_chunks.append(split_chunk)
                    
                    chunks_to_check = remaining_chunks
                
                # Add any remaining chunks (even if still large, to avoid infinite loop)
                for remaining_chunk in chunks_to_check:
                    formatted_text = self._format_command_chunk(remaining_chunk.get('text', ''), section)
                    remaining_chunk['text'] = formatted_text
                    verified_chunks.append(remaining_chunk)
                    formatted_tokens = len(self.encoding.encode(formatted_text))
                    if formatted_tokens > force_split_threshold:
                        logger.warning(f"Chunk still large after {max_iterations} iterations: {formatted_tokens} tokens")
                
                final_chunks.extend(verified_chunks)
            else:
                final_chunks.append(chunk)
        
        return final_chunks

    def _format_command_chunk(self, text: str, section: Dict) -> str:
        """Format chunk text with command context."""
        lines = []
        
        # Add command context if available
        if section.get('command'):
            lines.append(f"## Command: `{section['command']}`")
            lines.append("")
        
        # Add heading path if available
        if section.get('heading_path'):
            heading = section['heading_path'][-1] if section['heading_path'] else None
            if heading and heading != section.get('command'):
                lines.append(f"### {heading}")
                lines.append("")
        
        # Add content
        lines.append(text)
        
        return '\n'.join(lines)

    def _split_by_semantic_boundaries(self, text: str) -> List[str]:
        """Split text by semantic boundaries (Syntax, Parameters, Examples, etc.)."""
        # More comprehensive patterns
        patterns = [
            r'\n\s*(Syntax|Command Syntax|Usage)\s*:?\s*\n',
            r'\n\s*(Parameters?|Arguments?|Options?)\s*:?\s*\n',
            r'\n\s*(Examples?|Example Usage|Sample)\s*:?\s*\n',
            r'\n\s*(Description|Overview)\s*:?\s*\n',
            r'\n\s*(Default|Defaults)\s*:?\s*\n',
            r'\n\s*(Note|Notes|Warning|Warnings)\s*:?\s*\n',
        ]
        
        parts = [text]
        for pattern in patterns:
            new_parts = []
            for part in parts:
                splits = re.split(pattern, part, flags=re.IGNORECASE)
                new_parts.extend(splits)
            parts = new_parts
        
        return [p.strip() for p in parts if p.strip() and len(p.strip()) > 20]

    def _detect_content_type_improved(self, text: str) -> str:
        """Improved content type detection."""
        text_lower = text.lower()
        
        # Check for examples/output
        if any(keyword in text_lower for keyword in ['example', 'sample', 'output:', 'result:', '> ']):
            return 'examples'
        
        # Check for parameters
        if any(keyword in text_lower for keyword in ['parameter', 'option', 'argument', 'flag', '-', '--']):
            return 'params'
        
        # Check for syntax/commands
        if any(keyword in text_lower for keyword in ['syntax', 'usage:', 'command:', 'show ', 'config ', 'set ', 'get ']):
            return 'syntax'
        
        return 'prose'

    def _is_valid_chunk(self, chunk: Dict) -> bool:
        """Check if chunk is valid (not too small, not boilerplate)."""
        text = chunk.get('text', '')
        tokens = len(self.encoding.encode(text))
        
        # Too small
        if tokens < self.min_chunk_tokens:
            return False
        
        # Check for boilerplate
        text_lower = text.lower()
        boilerplate_matches = sum(
            1 for pattern in self.boilerplate_patterns
            if re.search(pattern, text_lower, re.IGNORECASE)
        )
        
        # Check for TOC patterns (lines with many TOC indicators)
        lines = text.split('\n')
        toc_line_count = sum(
            1 for line in lines
            if any(re.search(pattern, line, re.IGNORECASE) for pattern in self.toc_patterns)
        )
        
        # If too many boilerplate patterns or too many TOC lines, likely not useful
        if boilerplate_matches >= 2:
            return False
        
        # If more than 30% of lines look like TOC, filter it out
        if len(lines) > 5 and toc_line_count / len(lines) > 0.3:
            return False
        
        return True

    def _is_valid_section(self, section: Dict) -> bool:
        """Check if section is valid."""
        text = section.get('text', '')
        if not text or len(text.strip()) < 50:
            return False
        
        tokens = len(self.encoding.encode(text))
        return tokens >= self.min_chunk_tokens

    def _get_overlap_text(self, text: str, overlap_tokens: int) -> str:
        """Get the last N tokens of text as overlap."""
        tokens = self.encoding.encode(text)
        if len(tokens) <= overlap_tokens:
            return text
        
        overlap_tokens_list = tokens[-overlap_tokens:]
        return self.encoding.decode(overlap_tokens_list)

    def _force_split_large_chunk(self, text: str, section: Dict, max_tokens: int) -> List[Dict]:
        """Force split extremely large chunks (e.g., long lists)."""
        # First try splitting by paragraphs (double newlines)
        paragraphs = text.split('\n\n')
        
        # If paragraphs are still too large, split by single newlines
        if len(paragraphs) == 1 or any(len(self.encoding.encode(p)) > max_tokens for p in paragraphs if p.strip()):
            # Split by lines
            lines = text.split('\n')
        else:
            # Use paragraphs
            lines = paragraphs
        
        chunks = []
        current_chunk_lines = []
        current_tokens = 0
        
        for line in lines:
            if not line.strip():
                continue
                
            line_tokens = len(self.encoding.encode(line))
            
            # If single line is larger than threshold, split it by sentences
            if line_tokens > max_tokens:
                # Split long line by sentences or commas
                sentences = re.split(r'[.!?]\s+', line)
                if len(sentences) == 1:
                    # Try splitting by commas
                    sentences = re.split(r',\s+', line)
                
                for sentence in sentences:
                    if not sentence.strip():
                        continue
                    sent_tokens = len(self.encoding.encode(sentence))
                    if current_tokens + sent_tokens > max_tokens and current_chunk_lines:
                        chunk_text = '\n'.join(current_chunk_lines)
                        # Don't format here - return raw text, formatting will be done later
                        chunks.append({
                            'text': chunk_text,  # Raw text, no formatting
                            'heading_path': section['heading_path'],
                            'command': section['command'],
                            'content_type': self._detect_content_type_improved(chunk_text),
                            'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
                        })
                        current_chunk_lines = []
                        current_tokens = 0
                    
                    current_chunk_lines.append(sentence)
                    current_tokens += sent_tokens
            elif current_tokens + line_tokens > max_tokens and current_chunk_lines:
                # Flush current chunk
                chunk_text = '\n'.join(current_chunk_lines)
                # Don't format here - return raw text, formatting will be done later
                chunks.append({
                    'text': chunk_text,  # Raw text, no formatting
                    'heading_path': section['heading_path'],
                    'command': section['command'],
                    'content_type': self._detect_content_type_improved(chunk_text),
                    'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
                })
                
                # Start new chunk with last few lines as overlap
                if self.overlap_tokens > 0 and len(current_chunk_lines) >= 3:
                    overlap_lines = current_chunk_lines[-3:]
                    current_chunk_lines = overlap_lines + [line]
                    current_tokens = sum(len(self.encoding.encode(l)) for l in current_chunk_lines)
                else:
                    current_chunk_lines = [line]
                    current_tokens = line_tokens
            else:
                current_chunk_lines.append(line)
                current_tokens += line_tokens
        
        # Flush remaining
        if current_chunk_lines:
            chunk_text = '\n'.join(current_chunk_lines)
            # Final check: if still too large, split again recursively
            chunk_tokens = len(self.encoding.encode(chunk_text))
            if chunk_tokens > max_tokens:
                # Recursive split (with safety limit)
                if max_tokens > 500:  # Prevent infinite recursion
                    sub_chunks = self._force_split_large_chunk(chunk_text, section, max_tokens - 100)
                    chunks.extend(sub_chunks)
                else:
                    # Last resort: just add it (raw, no formatting)
                    chunks.append({
                        'text': chunk_text,  # Raw text
                        'heading_path': section['heading_path'],
                        'command': section['command'],
                        'content_type': self._detect_content_type_improved(chunk_text),
                        'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
                    })
            else:
                # Raw text, formatting will be done later
                chunks.append({
                    'text': chunk_text,  # Raw text
                    'heading_path': section['heading_path'],
                    'command': section['command'],
                    'content_type': self._detect_content_type_improved(chunk_text),
                    'page_range': f"{min(section['pages'])}-{max(section['pages'])}"
                })
        
        return chunks

    def _fixed_size_split(self, text: str, section: Dict, max_tokens: int) -> List[Dict]:
        """Last resort: fixed-size split by tokens."""
        tokens = self.encoding.encode(text)
        chunks = []
        
        i = 0
        while i < len(tokens):
            chunk_tokens = tokens[i:min(i + max_tokens, len(tokens))]
            chunk_text = self.encoding.decode(chunk_tokens)
            
            chunks.append({
                'text': chunk_text,
                'heading_path': section.get('heading_path', []),
                'command': section.get('command'),
                'content_type': self._detect_content_type_improved(chunk_text),
                'page_range': section.get('page_range', '')
            })
            
            # Move forward with overlap
            i += max_tokens - self.overlap_tokens
        
        return chunks
