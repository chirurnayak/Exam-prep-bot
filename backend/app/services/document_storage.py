from pathlib import Path

from app.config import GCS_BUCKET, UPLOADS_DIR


class DocumentStorage:
    def __init__(self):
        self.bucket_name = GCS_BUCKET
        self._client = None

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
