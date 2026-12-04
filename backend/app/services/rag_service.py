import os
import logging
import threading
import time

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["ANONYMIZED_TELEMETRY"] = "False"

from typing import List, Dict, Any, Optional
from pathlib import Path
from app.config import CHROMADB_DIR, EMBEDDING_MODEL_NAME

logger = logging.getLogger(__name__)

class LocalSTEmbeddingFunction:
    def __init__(self, model, model_name: str = EMBEDDING_MODEL_NAME):
        self.model = model
        self.model_name = model_name

    def __call__(self, input: list) -> list:
        return self.model.encode(input).tolist()

    @staticmethod
    def name() -> str:
        return "exammate_local_sentence_transformer"

    @staticmethod
    def build_from_config(config: Dict[str, Any]):
        from sentence_transformers import SentenceTransformer

        model_name = config["model_name"]
        model = SentenceTransformer(model_name, local_files_only=True)
        return LocalSTEmbeddingFunction(model, model_name)

    def get_config(self) -> Dict[str, Any]:
        return {"model_name": self.model_name}

class RAGService:
    _instance = None
    _chroma_client = None
    _collection = None
    _embedding_model = None
    _query_cache = {}

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._initialization_lock = threading.RLock()

    @staticmethod
    def _upsert_chroma_batch(collection, **batch) -> None:
        for attempt in range(3):
            try:
                collection.upsert(**batch)
                return
            except Exception:
                if attempt == 2:
                    raise
                delay = 0.25 * (2 ** attempt)
                logger.warning(
                    "ChromaDB batch insertion failed; retrying in %.2f seconds.",
                    delay,
                    exc_info=True,
                )
                time.sleep(delay)

    def _get_embedding_model(self):
        if self._embedding_model is not None:
            return self._embedding_model
        with self._initialization_lock:
            if self._embedding_model is None:
                try:
                    from sentence_transformers import SentenceTransformer
                    self._embedding_model = SentenceTransformer(
                        EMBEDDING_MODEL_NAME,
                        local_files_only=True,
                    )
                except Exception as e:
                    logger.warning("Could not load local SentenceTransformer: %s", e)
        return self._embedding_model

    def _init_db(self):
        from app.database import engine

        if engine.dialect.name == "postgresql":
            return
        if self._collection is not None:
            return
        with self._initialization_lock:
            if self._collection is not None:
                return
            try:
                import chromadb
                from chromadb.config import Settings

                self._chroma_client = chromadb.PersistentClient(
                    path=str(CHROMADB_DIR),
                    settings=Settings(anonymized_telemetry=False)
                )

                model = self._get_embedding_model()
                if model is not None:
                    from chromadb.utils.embedding_functions import register_embedding_function

                    register_embedding_function(LocalSTEmbeddingFunction)
                    emb_fn = LocalSTEmbeddingFunction(model)
                else:
                    emb_fn = None

                self._collection = self._chroma_client.get_or_create_collection(
                    name="exammate_study_materials",
                    metadata={"description": "Study materials and PDF chunks for ExamMate AI"},
                    embedding_function=emb_fn
                )
                logger.info("ChromaDB initialized successfully with local embeddings.")
            except Exception as e:
                logger.warning("Could not initialize ChromaDB: %s. SQLite retrieval remains available.", e)

    def add_document_chunks(
        self,
        document_id: int,
        filename: str,
        chunks: List[Dict[str, Any]],
        *,
        reuse_existing: bool = False,
    ):
        """
        Embeds and stores document chunks in Cloud SQL pgvector or local ChromaDB.
        Each chunk is tagged with doc_id, filename, page_number, chunk_index.
        """
        if not chunks:
            return
        self._query_cache.clear()

        from app.database import SessionLocal, engine
        if engine.dialect.name == "postgresql":
            from app.models import DocumentChunk

            model = self._get_embedding_model()
            if model is None:
                logger.warning("Local embedding model unavailable; Cloud SQL keyword fallback will be used.")
                return
            try:
                db = SessionLocal()
                try:
                    batch_size = 64
                    for start in range(0, len(chunks), batch_size):
                        batch = chunks[start:start + batch_size]
                        batch_indices = [chunk["chunk_index"] for chunk in batch]
                        rows = (
                            db.query(DocumentChunk)
                            .filter(
                                DocumentChunk.document_id == document_id,
                                DocumentChunk.chunk_index.in_(batch_indices),
                            )
                            .all()
                        )
                        rows_by_index = {row.chunk_index: row for row in rows}
                        if len(rows_by_index) != len(batch):
                            raise RuntimeError(
                                f"Document {document_id} is missing persisted chunks during indexing."
                            )
                        missing_chunks = [
                            chunk
                            for chunk in batch
                            if rows_by_index[chunk["chunk_index"]].embedding is None
                        ]
                        if missing_chunks:
                            embeddings = model.encode(
                                [chunk["content"] for chunk in missing_chunks],
                                batch_size=32,
                                normalize_embeddings=True,
                            ).tolist()
                            for chunk, embedding in zip(missing_chunks, embeddings):
                                rows_by_index[chunk["chunk_index"]].embedding = embedding
                        db.commit()
                finally:
                    db.close()
            except Exception:
                logger.exception("Could not save study-material embeddings to Cloud SQL.")
                raise
            return

        if self._collection is None:
            self._init_db()

        if self._collection is None:
            logger.warning("Vector collection not available, relying on SQLite chunks.")
            return

        model = self._get_embedding_model()
        batch_size = 64
        try:
            for start in range(0, len(chunks), batch_size):
                batch = chunks[start:start + batch_size]
                ids = [f"doc_{document_id}_chunk_{c['chunk_index']}" for c in batch]
                documents = [c["content"] for c in batch]
                metadatas = [{
                    "document_id": int(document_id),
                    "filename": str(filename),
                    "page_number": int(c["page_number"]),
                    "chunk_index": int(c["chunk_index"])
                } for c in batch]
                embeddings_by_id = {}
                if reuse_existing:
                    try:
                        existing = self._collection.get(ids=ids, include=["embeddings"])
                        existing_embeddings = existing.get("embeddings")
                        embeddings_by_id = {
                            chunk_id: embedding
                            for chunk_id, embedding in zip(
                                existing.get("ids", []),
                                existing_embeddings if existing_embeddings is not None else [],
                            )
                            if embedding is not None
                        }
                    except Exception:
                        logger.warning(
                            "Could not reuse existing ChromaDB embeddings for document %s; "
                            "the missing vectors will be generated again.",
                            document_id,
                            exc_info=True,
                        )
                if model is None:
                    if len(embeddings_by_id) == len(ids):
                        self._upsert_chroma_batch(
                            self._collection,
                            ids=ids,
                            documents=documents,
                            metadatas=metadatas,
                            embeddings=[embeddings_by_id[chunk_id] for chunk_id in ids],
                        )
                    else:
                        self._upsert_chroma_batch(
                            self._collection,
                            ids=ids,
                            documents=documents,
                            metadatas=metadatas,
                        )
                    continue
                missing_indices = [
                    index for index, chunk_id in enumerate(ids)
                    if chunk_id not in embeddings_by_id
                ]
                if missing_indices:
                    generated = model.encode(
                        [documents[index] for index in missing_indices],
                        batch_size=32,
                    ).tolist()
                    for index, embedding in zip(missing_indices, generated):
                        embeddings_by_id[ids[index]] = embedding
                self._upsert_chroma_batch(
                    self._collection,
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas,
                    embeddings=[embeddings_by_id[chunk_id] for chunk_id in ids],
                )
        except Exception:
            logger.exception("Could not index study-material chunks in ChromaDB.")
            raise

    def query_relevant_chunks(self, query: str, document_id: Optional[int] = None, top_k: int = 4) -> List[Dict[str, Any]]:
        """
        Retrieves the most semantically relevant text chunks for a query.
        Optionally filters by a specific document_id.
        Falls back to keyword retrieval from database chunks when vector retrieval is unavailable.
        """
        cache_key = (query.strip().lower(), document_id, top_k)
        if cache_key in self._query_cache:
            return self._query_cache[cache_key]

        relevant_chunks = []

        from app.database import engine
        if engine.dialect.name == "postgresql":
            try:
                from app.database import SessionLocal
                from app.models import Document, DocumentChunk

                model = self._get_embedding_model()
                if model is not None:
                    query_embedding = model.encode(
                        [query],
                        normalize_embeddings=True,
                    )[0].tolist()
                    db = SessionLocal()
                    try:
                        distance = DocumentChunk.embedding.cosine_distance(query_embedding)
                        query_rows = (
                            db.query(DocumentChunk, Document, distance)
                            .join(Document, DocumentChunk.document_id == Document.id)
                            .filter(DocumentChunk.embedding.isnot(None))
                        )
                        if document_id is not None:
                            query_rows = query_rows.filter(
                                DocumentChunk.document_id == document_id
                            )
                        records = query_rows.order_by(distance).limit(top_k).all()
                        relevant_chunks = [
                            {
                                "content": chunk.content,
                                "document": document.filename,
                                "page": chunk.page_number,
                                "distance": float(vector_distance),
                            }
                            for chunk, document, vector_distance in records
                        ]
                    finally:
                        db.close()
                    if relevant_chunks:
                        self._query_cache[cache_key] = relevant_chunks
                        return relevant_chunks
            except Exception:
                logger.exception("Cloud SQL vector search failed; falling back to keyword search.")

        # Try local ChromaDB when running with SQLite.
        if engine.dialect.name == "sqlite" and self._collection is not None:
            where_filter = {"document_id": int(document_id)} if document_id else None
            try:
                model = self._get_embedding_model()
                if model is not None:
                    query_embedding = model.encode([query]).tolist()
                    results = self._collection.query(
                        query_embeddings=query_embedding,
                        n_results=top_k,
                        where=where_filter
                    )
                else:
                    results = self._collection.query(
                        query_texts=[query],
                        n_results=top_k,
                        where=where_filter
                    )

                if results and results.get("documents") and len(results["documents"]) > 0:
                    docs = results["documents"][0]
                    metas = results.get("metadatas", [[]])[0]
                    distances = results.get("distances", [[]])[0] if results.get("distances") else [0.0] * len(docs)

                    for i, doc_text in enumerate(docs):
                        meta = metas[i] if i < len(metas) else {}
                        relevant_chunks.append({
                            "content": doc_text,
                            "document": meta.get("filename", "Uploaded Material"),
                            "page": meta.get("page_number", 1),
                            "distance": distances[i] if i < len(distances) else 0.0
                        })

                if relevant_chunks:
                    self._query_cache[cache_key] = relevant_chunks
                    return relevant_chunks
            except Exception as e:
                logger.warning(f"ChromaDB query failed or timed out: {e}. Falling back to SQLite knowledge search.")

        # Fast keyword fallback from persisted document chunks.
        try:
            from app.database import SessionLocal
            from app.models import DocumentChunk, Document
            import re

            db = SessionLocal()
            try:
                query_words = set(re.findall(r'\w+', query.lower()))
                # remove common stopwords
                stopwords = {"what", "is", "the", "a", "an", "and", "or", "how", "why", "in", "of", "for", "with", "to", "explain", "describe"}
                keywords = [w for w in query_words if w not in stopwords and len(w) > 2]

                q = db.query(DocumentChunk, Document).join(Document, DocumentChunk.document_id == Document.id)
                if document_id:
                    q = q.filter(DocumentChunk.document_id == document_id)
                all_records = q.all()

                scored_chunks = []
                for chunk, doc in all_records:
                    text_lower = chunk.content.lower()
                    score = sum(text_lower.count(k) for k in keywords)
                    if score > 0 or len(keywords) == 0:
                        scored_chunks.append((score, chunk, doc))

                scored_chunks.sort(key=lambda x: x[0], reverse=True)
                for score, chunk, doc in scored_chunks[:top_k]:
                    relevant_chunks.append({
                        "content": chunk.content,
                        "document": doc.filename,
                        "page": chunk.page_number,
                        "distance": 0.1
                    })
            finally:
                db.close()
        except Exception as fallback_err:
            logger.error(f"Fallback search error: {fallback_err}")

        self._query_cache[cache_key] = relevant_chunks
        return relevant_chunks

    def delete_document_chunks(self, document_id: int):
        """
        Deletes Cloud SQL vectors with their source chunks or removes local ChromaDB entries.
        """
        from app.database import engine

        if self._collection is None:
            if engine.dialect.name == "sqlite":
                self._init_db()

        self._query_cache.clear()
        if engine.dialect.name == "postgresql":
            return
        if self._collection is not None:
            try:
                self._collection.delete(where={"document_id": int(document_id)})
            except Exception as e:
                logger.error(f"Error deleting chunks from ChromaDB for doc {document_id}: {e}")

rag_service = RAGService.get_instance()
