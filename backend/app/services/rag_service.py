import os
import logging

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
        # Do not block at import/module load time
        pass

    def _get_embedding_model(self):
        if self._embedding_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
            except Exception as e:
                logger.warning(f"Could not load local SentenceTransformer: {e}")
        return self._embedding_model

    def _init_db(self):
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

            # Create or get collection with local embedding function to prevent external download
            self._collection = self._chroma_client.get_or_create_collection(
                name="exammate_study_materials",
                metadata={"description": "Study materials and PDF chunks for ExamMate AI"},
                embedding_function=emb_fn
            )
            logger.info("ChromaDB initialized successfully with local embeddings.")
        except Exception as e:
            logger.warning(f"Could not initialize ChromaDB: {e}. Graceful fallback will be used.")

    def add_document_chunks(self, document_id: int, filename: str, chunks: List[Dict[str, Any]]):
        """
        Embeds and stores document chunks in ChromaDB.
        Each chunk is tagged with doc_id, filename, page_number, chunk_index.
        """
        if not chunks:
            return

        if self._collection is None:
            self._init_db()

        if self._collection is None:
            logger.warning("Vector collection not available, relying on SQLite chunks.")
            return

        ids = [f"doc_{document_id}_chunk_{c['chunk_index']}" for c in chunks]
        documents = [c["content"] for c in chunks]
        metadatas = [{
            "document_id": int(document_id),
            "filename": str(filename),
            "page_number": int(c["page_number"]),
            "chunk_index": int(c["chunk_index"])
        } for c in chunks]

        # Check if we should compute custom embeddings or let chromadb handle it
        model = self._get_embedding_model()
        if model is not None:
            try:
                embeddings = model.encode(documents).tolist()
                self._collection.upsert(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas,
                    embeddings=embeddings
                )
                return
            except Exception as e:
                logger.error(f"Error computing SentenceTransformer embeddings: {e}")

        # ChromaDB default embedding fallback
        try:
            self._collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas
            )
        except Exception as e:
            logger.error(f"Error adding chunks to ChromaDB: {e}")

    def query_relevant_chunks(self, query: str, document_id: Optional[int] = None, top_k: int = 4) -> List[Dict[str, Any]]:
        """
        Retrieves the most semantically relevant text chunks for a query.
        Optionally filters by a specific document_id.
        Has zero-hang SQLite keyword & semantic fallback.
        """
        cache_key = (query.strip().lower(), document_id, top_k)
        if cache_key in self._query_cache:
            return self._query_cache[cache_key]

        relevant_chunks = []

        # 1. Try vector retrieval via ChromaDB if available
        if self._collection is not None:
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

        # 2. Fast, robust SQLite chunk search fallback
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
        Deletes all chunks associated with a document_id from ChromaDB.
        """
        if self._collection is None:
            self._init_db()

        self._query_cache.clear()
        if self._collection is not None:
            try:
                self._collection.delete(where={"document_id": int(document_id)})
            except Exception as e:
                logger.error(f"Error deleting chunks from ChromaDB for doc {document_id}: {e}")

rag_service = RAGService.get_instance()
