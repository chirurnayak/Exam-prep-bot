import os
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

from app.config import GCS_BUCKET, UPLOADS_DIR


class DocumentStorage:
    def __init__(self):
        self.bucket_name = GCS_BUCKET
        self._client = None

    @property
    def staging_directory(self) -> Path:
        return UPLOADS_DIR / ".staging"

    def _get_client(self):
        if self._client is None:
            from google.cloud import storage

            self._client = storage.Client()
        return self._client

    def save_pdf(self, object_name: str, data: bytes) -> str:
        if Path(object_name).name != object_name:
            raise ValueError("The PDF storage name is invalid.")
        if self.bucket_name:
            blob = self._get_client().bucket(self.bucket_name).blob(object_name)
            blob.upload_from_string(data, content_type="application/pdf")
            return f"gs://{self.bucket_name}/{object_name}"

        destination = UPLOADS_DIR / object_name
        destination.write_bytes(data)
        return str(destination)

    def save_document_from_file(
        self,
        object_name: str,
        source_path: Path,
        content_type: str,
    ) -> str:
        if Path(object_name).name != object_name:
            raise ValueError("The document storage name is invalid.")
        if self.bucket_name:
            blob = self._get_client().bucket(self.bucket_name).blob(object_name)
            blob.upload_from_filename(str(source_path), content_type=content_type)
            return f"gs://{self.bucket_name}/{object_name}"

        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        destination = UPLOADS_DIR / object_name
        if source_path.resolve().parent == self.staging_directory.resolve():
            os.replace(source_path, destination)
            return str(destination)

        temporary_destination = destination.with_name(
            f".{destination.name}.{uuid.uuid4().hex}.tmp"
        )
        try:
            shutil.copyfile(source_path, temporary_destination)
            os.replace(temporary_destination, destination)
        except Exception:
            temporary_destination.unlink(missing_ok=True)
            raise
        return str(destination)

    @contextmanager
    def local_document_file(self, stored_path: str):
        if stored_path.startswith("gs://"):
            bucket_name, separator, object_name = stored_path[5:].partition("/")
            if not separator or not bucket_name or not object_name:
                raise ValueError("The stored document URI is invalid.")
            if self.bucket_name and bucket_name != self.bucket_name:
                raise ValueError("The stored document belongs to a different Cloud Storage bucket.")
            with tempfile.TemporaryDirectory(prefix="exammate-document-") as directory:
                local_path = Path(directory) / Path(object_name).name
                self._get_client().bucket(bucket_name).blob(object_name).download_to_filename(
                    str(local_path)
                )
                yield local_path
            return

        local_path = Path(stored_path)
        if not local_path.is_file():
            raise FileNotFoundError("The stored study material is missing.")
        yield local_path

    def delete_pdf(self, stored_path: str) -> None:
        if stored_path.startswith("gs://"):
            bucket_name, separator, object_name = stored_path[5:].partition("/")
            if not separator or not bucket_name or not object_name:
                raise ValueError("The stored PDF URI is invalid.")
            if self.bucket_name and bucket_name != self.bucket_name:
                raise ValueError("The stored PDF belongs to a different Cloud Storage bucket.")
            self._get_client().bucket(bucket_name).blob(object_name).delete()
            return

        path = Path(stored_path)
        if path.exists():
            if not path.is_file():
                raise ValueError("Stored PDF path is not a file.")
            path.unlink()


document_storage = DocumentStorage()
