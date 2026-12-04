import codecs
import hashlib
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pymupdf as fitz

from app.config import CHUNK_OVERLAP, CHUNK_SIZE, MAX_FILE_SIZE_MB

MAX_DOCX_XML_SIZE_BYTES = 50 * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024
TEXT_SEGMENT_SIZE = 64 * 1024
DOCX_DOCUMENT_XML = "word/document.xml"
WORD_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

SUPPORTED_FILE_TYPES = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".jpg": {"image/jpeg", "application/octet-stream"},
    ".jpeg": {"image/jpeg", "application/octet-stream"},
    ".png": {"image/png", "application/octet-stream"},
}


class DocumentFileError(ValueError):
    def __init__(
        self,
        detail: str,
        status_code: int = 400,
        *,
        needs_review: bool = False,
    ):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.needs_review = needs_review


@dataclass(frozen=True)
class StagedUpload:
    file_path: Path
    content_hash: str
    file_size: int
    extension: str


class PDFService:
    @staticmethod
    def stage_upload(
        upload_stream,
        filename: str,
        content_type: str = "",
        staging_directory: Optional[Path] = None,
    ) -> StagedUpload:
        extension = Path(filename).suffix.casefold()
        accepted_content_types = SUPPORTED_FILE_TYPES.get(extension)
        if accepted_content_types is None:
            supported = ", ".join(item.upper().lstrip(".") for item in SUPPORTED_FILE_TYPES)
            raise DocumentFileError(
                f"Unsupported file type. Upload a {supported} study material.",
                status_code=415,
            )

        supplied_type = (content_type or "").split(";", 1)[0].strip().casefold()
        if supplied_type and supplied_type not in accepted_content_types:
            raise DocumentFileError(
                "The file extension and content type do not match. Choose the original document.",
                status_code=415,
            )

        staged_path = None
        digest = hashlib.sha256()
        file_size = 0
        header = bytearray()
        try:
            if staging_directory:
                staging_directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                prefix="exammate-upload-",
                suffix=extension,
                delete=False,
                dir=str(staging_directory) if staging_directory else None,
            ) as staged_file:
                staged_path = Path(staged_file.name)
                while True:
                    data = upload_stream.read(UPLOAD_CHUNK_SIZE)
                    if not data:
                        break
                    file_size += len(data)
                    if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
                        raise DocumentFileError(
                            f"File exceeds the {MAX_FILE_SIZE_MB}MB upload limit.",
                            status_code=413,
                        )
                    digest.update(data)
                    if len(header) < 4096:
                        header.extend(data[: 4096 - len(header)])
                    staged_file.write(data)

            if file_size == 0:
                raise DocumentFileError("The selected file is empty.")

            PDFService._validate_staged_content(staged_path, extension, bytes(header))
            return StagedUpload(staged_path, digest.hexdigest(), file_size, extension)
        except Exception:
            if staged_path:
                staged_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _validate_staged_content(file_path: Path, extension: str, header: bytes) -> None:
        if extension == ".pdf":
            if b"%PDF-" not in header:
                raise DocumentFileError("The file is not a valid PDF.")
            return

        if extension == ".docx":
            try:
                with zipfile.ZipFile(file_path) as archive:
                    document_xml = archive.getinfo(DOCX_DOCUMENT_XML)
                    if document_xml.flag_bits & 0x1:
                        raise DocumentFileError("Password-protected DOCX files are not supported.")
                    if document_xml.file_size > MAX_DOCX_XML_SIZE_BYTES:
                        raise DocumentFileError(
                            "The DOCX document expands beyond the supported processing limit.",
                            status_code=413,
                        )
            except DocumentFileError:
                raise
            except (KeyError, zipfile.BadZipFile, OSError) as exc:
                raise DocumentFileError("The uploaded file is not a valid DOCX document.") from exc
            return

        if extension in {".jpg", ".jpeg", ".png"}:
            if extension in {".jpg", ".jpeg"}:
                if not header.startswith(b"\xff\xd8"):
                    raise DocumentFileError("The uploaded JPEG image is invalid or corrupted.")
            elif not header.startswith(b"\x89PNG\r\n\x1a\n"):
                raise DocumentFileError("The uploaded PNG image is invalid or corrupted.")
            return

        if b"\x00" in header:
            raise DocumentFileError("TXT files must contain readable UTF-8 text.")
        PDFService._validate_utf8_file(file_path)

    @staticmethod
    def _validate_utf8_file(file_path: Path) -> None:
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        try:
            with file_path.open("rb") as source:
                while True:
                    data = source.read(UPLOAD_CHUNK_SIZE)
                    if not data:
                        break
                    if b"\x00" in data:
                        raise DocumentFileError("TXT files must contain readable UTF-8 text.")
                    decoder.decode(data)
                decoder.decode(b"", final=True)
        except UnicodeDecodeError as exc:
            raise DocumentFileError("TXT files must be encoded as UTF-8.") from exc

    @staticmethod
    def validate_file(file_path: Path, file_size: int) -> Tuple[bool, str]:
        if Path(file_path).suffix.casefold() not in {".pdf", ".docx", ".txt", ".jpg", ".jpeg", ".png"}:
            return False, "Only PDF, DOCX, TXT, JPG, JPEG, and PNG files are supported."
        if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
            return False, f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE_MB}MB."
        return True, ""

    @staticmethod
    def extract_text_and_chunks(file_path: Path) -> Tuple[int, List[Dict[str, Any]], str]:
        return PDFService._extract_pdf_file(file_path)

    @staticmethod
    def extract_document_text_and_chunks(
        file_path: Path,
        filename: str,
    ) -> Tuple[int, List[Dict[str, Any]], str]:
        extension = Path(filename).suffix.casefold()
        if extension == ".pdf":
            return PDFService._extract_pdf_file(file_path)
        if extension == ".txt":
            try:
                with file_path.open("r", encoding="utf-8-sig") as source:
                    chunks, preview = PDFService._extract_text_segments(
                        iter(lambda: source.read(64 * 1024), "")
                    )
            except UnicodeDecodeError as exc:
                raise DocumentFileError("TXT files must be encoded as UTF-8.") from exc
            return (1 if chunks else 0), chunks, preview
        if extension == ".docx":
            chunks, preview = PDFService._extract_docx(file_path)
            return (1 if chunks else 0), chunks, preview
        if extension in {".jpg", ".jpeg", ".png"}:
            try:
                with file_path.open("rb") as source:
                    image_data = source.read()
                document = fitz.open(
                    stream=image_data,
                    filetype="png" if extension == ".png" else "jpg",
                )
                if document.is_encrypted:
                    raise DocumentFileError("Encrypted images are not supported.")
                text_parts = []
                for page_number, page in enumerate(document, start=1):
                    text = PDFService._extract_pdf_page_text(page, page_number).strip()
                    if text:
                        text_parts.append(f"[Page {page_number}] {text}")
                document.close()
            except DocumentFileError:
                raise
            except (fitz.FileDataError, RuntimeError, OSError) as exc:
                raise DocumentFileError("The uploaded image is invalid or unreadable.") from exc
            chunks, preview = PDFService._extract_text_segments(text_parts)
            return (1 if chunks else 0), chunks, preview
        raise DocumentFileError("Unsupported file type. Upload a PDF, DOCX, or TXT study material.", 415)

    @staticmethod
    def _extract_pdf_file(file_path: Path) -> Tuple[int, List[Dict[str, Any]], str]:
        try:
            doc = fitz.open(str(file_path))
        except (fitz.FileDataError, RuntimeError) as exc:
            raise DocumentFileError("The uploaded PDF is invalid or unreadable.") from exc
        try:
            if doc.is_encrypted:
                raise DocumentFileError("Password-protected PDFs are not supported.")
            return PDFService._extract_text_and_chunks(doc)
        except fitz.FileDataError as exc:
            raise DocumentFileError("The uploaded PDF is corrupted or unreadable.") from exc
        finally:
            doc.close()

    @staticmethod
    def _extract_docx(file_path: Path) -> Tuple[List[Dict[str, Any]], str]:
        try:
            with zipfile.ZipFile(file_path) as archive:
                document_xml = archive.getinfo(DOCX_DOCUMENT_XML)
                if document_xml.flag_bits & 0x1:
                    raise DocumentFileError("Password-protected DOCX files are not supported.")
                if document_xml.file_size > MAX_DOCX_XML_SIZE_BYTES:
                    raise DocumentFileError(
                        "The DOCX document expands beyond the supported processing limit.",
                        status_code=413,
                    )

                with archive.open(document_xml) as source:
                    def paragraphs():
                        for _, element in ET.iterparse(source, events=("end",)):
                            if element.tag == f"{WORD_NAMESPACE}p":
                                paragraph = "".join(
                                    text.text or ""
                                    for text in element.iter(f"{WORD_NAMESPACE}t")
                                )
                                if paragraph:
                                    yield paragraph
                                element.clear()

                    return PDFService._extract_text_segments(paragraphs())
        except DocumentFileError:
            raise
        except (KeyError, zipfile.BadZipFile, ET.ParseError, OSError, RuntimeError) as exc:
            raise DocumentFileError("The uploaded DOCX document is corrupted or unreadable.") from exc

    @staticmethod
    def extract_text_and_chunks_from_bytes(
        pdf_data: bytes,
    ) -> Tuple[int, List[Dict[str, Any]], str]:
        try:
            doc = fitz.open(stream=pdf_data, filetype="pdf")
        except (fitz.FileDataError, RuntimeError) as exc:
            raise DocumentFileError("The uploaded PDF is invalid or unreadable.") from exc
        try:
            if doc.is_encrypted:
                raise DocumentFileError("Password-protected PDFs are not supported.")
            return PDFService._extract_text_and_chunks(doc)
        finally:
            doc.close()

    @staticmethod
    def _extract_text_and_chunks(doc) -> Tuple[int, List[Dict[str, Any]], str]:
        page_count = len(doc)
        all_chunks: List[Dict[str, Any]] = []
        preview = ""
        chunk_counter = 0

        for page_idx in range(page_count):
            page_number = page_idx + 1
            text = PDFService._extract_pdf_page_text(doc[page_idx], page_number)
            page_chunks, page_preview = PDFService._extract_text_segments(
                [text],
                page_number=page_number,
                start_index=chunk_counter,
                preview_limit=max(0, 500 - len(preview)),
            )
            all_chunks.extend(page_chunks)
            chunk_counter += len(page_chunks)
            preview += page_preview

        return page_count, all_chunks, preview

    @staticmethod
    def _extract_pdf_page_text(page, page_number: int) -> str:
        text = page.get_text("text")
        if len(text.strip()) >= 40:
            return text
        if not page.get_images(full=True):
            return text

        if shutil.which("tesseract") is None:
            raise DocumentFileError(
                f"Scanned or image-only content was found on page {page_number}, but Tesseract OCR "
                "is not installed on the server. Install Tesseract with English language data, "
                "then retry this study material.",
                needs_review=True,
            )

        try:
            text_page = page.get_textpage_ocr(language="eng", dpi=200, full=False)
            return page.get_text("text", textpage=text_page)
        except (RuntimeError, ValueError, OSError) as exc:
            raise DocumentFileError(
                f"OCR could not read page {page_number}. Check the Tesseract installation and "
                "English language data, then retry."
            ) from exc

    @staticmethod
    def _extract_text_segments(
        segments: Iterable[str],
        page_number: int = 1,
        start_index: int = 0,
        preview_limit: int = 500,
    ) -> Tuple[List[Dict[str, Any]], str]:
        chunks: List[Dict[str, Any]] = []
        preview = ""
        buffer = ""
        chunk_index = start_index

        def append_chunk(text: str) -> None:
            nonlocal chunk_index
            content = text.strip()
            if len(content) > 30:
                chunks.append(
                    {
                        "chunk_index": chunk_index,
                        "page_number": page_number,
                        "content": content,
                    }
                )
                chunk_index += 1

        for segment in segments:
            cleaned = re.sub(r"\s+", " ", segment).strip()
            if not cleaned:
                continue
            if len(preview) < preview_limit:
                preview += f"[Page {page_number}] {cleaned[: max(0, preview_limit - len(preview))]}...\n"
            segment_start = 0
            while segment_start < len(cleaned):
                segment_end = min(segment_start + TEXT_SEGMENT_SIZE, len(cleaned))
                if segment_end < len(cleaned):
                    boundary = cleaned.rfind(" ", segment_start + CHUNK_SIZE, segment_end)
                    if boundary > segment_start:
                        segment_end = boundary + 1
                piece = cleaned[segment_start:segment_end]
                if buffer:
                    buffer += " "
                buffer += piece
                segment_start = segment_end

                while len(buffer) > CHUNK_SIZE:
                    end = PDFService._chunk_boundary(buffer)
                    append_chunk(buffer[:end])
                    buffer = buffer[max(1, end - CHUNK_OVERLAP):].lstrip()

        if buffer:
            append_chunk(buffer)
        return chunks, preview

    @staticmethod
    def _chunk_boundary(text: str) -> int:
        end = min(CHUNK_SIZE, len(text))
        if end < len(text):
            boundary = text.rfind(". ", CHUNK_SIZE // 2, end)
            if boundary != -1:
                return boundary + 1
            boundary = text.rfind(" ", CHUNK_SIZE // 2, end)
            if boundary != -1:
                return boundary
        return end

    @staticmethod
    def extract_text_from_bytes(pdf_data: bytes) -> Tuple[int, str]:
        """Extract page-labelled text from an in-memory PDF without saving the upload."""
        try:
            doc = fitz.open(stream=pdf_data, filetype="pdf")
        except (fitz.FileDataError, RuntimeError) as exc:
            raise DocumentFileError("The uploaded PDF is invalid or unreadable.") from exc

        try:
            if doc.is_encrypted:
                raise DocumentFileError("Password-protected PDFs are not supported.")
            pages = []
            for page_number in range(1, len(doc) + 1):
                page_text = PDFService._extract_pdf_page_text(
                    doc[page_number - 1],
                    page_number,
                ).strip()
                if page_text:
                    pages.append(f"[Page {page_number}] {page_text}")
            return len(doc), "\n".join(text for text in pages if text.strip())
        finally:
            doc.close()
