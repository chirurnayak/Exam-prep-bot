import re
from pathlib import Path
from typing import List, Dict, Any, Tuple
import pymupdf as fitz
from app.config import CHUNK_SIZE, CHUNK_OVERLAP, MAX_FILE_SIZE_MB

class PDFService:
    @staticmethod
    def validate_file(file_path: Path, file_size: int) -> Tuple[bool, str]:
        if not str(file_path).lower().endswith(".pdf"):
            return False, "Only PDF (.pdf) files are supported."
        if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
            return False, f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE_MB}MB."
        return True, ""

    @staticmethod
    def extract_text_and_chunks(file_path: Path) -> Tuple[int, List[Dict[str, Any]], str]:
        """
        Extracts text from PDF page by page using PyMuPDF (fitz),
        creates intelligent chunks with page citations and metadata.
        Returns: (page_count, chunks_list, full_text_preview)
        """
        doc = fitz.open(str(file_path))
        try:
            return PDFService._extract_text_and_chunks(doc)
        finally:
            doc.close()

    @staticmethod
    def extract_text_and_chunks_from_bytes(pdf_data: bytes) -> Tuple[int, List[Dict[str, Any]], str]:
        try:
            doc = fitz.open(stream=pdf_data, filetype="pdf")
        except fitz.FileDataError as exc:
            raise ValueError("The uploaded PDF is invalid or unreadable.") from exc
        try:
            return PDFService._extract_text_and_chunks(doc)
        finally:
            doc.close()

    @staticmethod
    def _extract_text_and_chunks(doc) -> Tuple[int, List[Dict[str, Any]], str]:
        page_count = len(doc)
        all_chunks: List[Dict[str, Any]] = []
        full_text_preview = ""
        chunk_counter = 0

        for page_idx in range(page_count):
            page_num = page_idx + 1
            page = doc[page_idx]
            text = page.get_text("text")

            # Clean and normalize text
            cleaned_text = re.sub(r'\s+', ' ', text).strip()
            if not cleaned_text:
                continue

            if len(full_text_preview) < 500:
                full_text_preview += f"[Page {page_num}] {cleaned_text[:300]}...\n"

            # Break text into chunks with overlap
            words = cleaned_text.split()
            if not words:
                continue

            current_pos = 0
            # Rough character-based windowing while keeping words intact
            text_len = len(cleaned_text)
            start = 0

            while start < text_len:
                end = min(start + CHUNK_SIZE, text_len)
                
                # If not at the very end, try to break at a sentence or word boundary
                if end < text_len:
                    boundary = cleaned_text.rfind('. ', start + CHUNK_SIZE // 2, end)
                    if boundary != -1:
                        end = boundary + 1
                    else:
                        space_boundary = cleaned_text.rfind(' ', start + CHUNK_SIZE // 2, end)
                        if space_boundary != -1:
                            end = space_boundary

                chunk_content = cleaned_text[start:end].strip()
                if len(chunk_content) > 30: # Ignore tiny noise
                    all_chunks.append({
                        "chunk_index": chunk_counter,
                        "page_number": page_num,
                        "content": chunk_content
                    })
                    chunk_counter += 1

                # Advance with overlap
                start = max(end - CHUNK_OVERLAP, start + 1)
                if start >= text_len or end >= text_len:
                    break

        return page_count, all_chunks, full_text_preview

    @staticmethod
    def extract_text_from_bytes(pdf_data: bytes) -> Tuple[int, str]:
        """Extract page-labelled text from an in-memory PDF without saving the upload."""
        try:
            doc = fitz.open(stream=pdf_data, filetype="pdf")
        except fitz.FileDataError as exc:
            raise ValueError("The uploaded PDF is invalid or unreadable.") from exc

        try:
            if doc.is_encrypted:
                raise ValueError("Password-protected PDFs are not supported.")
            pages = [
                f"[Page {page_number}] {doc[page_number - 1].get_text('text').strip()}"
                for page_number in range(1, len(doc) + 1)
            ]
            return len(doc), "\n".join(text for text in pages if text.strip())
        finally:
            doc.close()
