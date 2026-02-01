"""
RAG Handler for Probabilistic Pipeline
Handles document storage, embedding, and retrieval
Uses JSONB for embeddings (no pgvector required)
"""

import os
import json
import numpy as np
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv

load_dotenv()

# Configuration
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "50"))
TOP_K_RESULTS = int(os.getenv("TOP_K_RESULTS", "5"))


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """
    Split text into overlapping chunks for embedding

    Args:
        text: Text to split
        chunk_size: Maximum characters per chunk
        overlap: Number of characters to overlap between chunks

    Returns:
        List of text chunks
    """
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size

        # Try to break at sentence boundary
        if end < len(text):
            # Look for sentence endings
            for sep in ['. ', '.\n', '! ', '? ', '\n\n']:
                last_sep = text[start:end].rfind(sep)
                if last_sep > chunk_size // 2:
                    end = start + last_sep + len(sep)
                    break

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        start = end - overlap

    return chunks


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors"""
    a = np.array(vec1)
    b = np.array(vec2)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


class RAGHandler:
    """
    Handles RAG operations: document storage, embedding, and retrieval
    Uses JSONB for storing embeddings, calculates similarity in Python
    """

    def __init__(self, db_pool=None, gemini_client=None):
        self.db_pool = db_pool
        self.gemini_client = gemini_client
        self.top_k = TOP_K_RESULTS

    async def add_document(
        self,
        tenant_id: int,
        title: str,
        content: str,
        doc_type: str = "knowledge",
        metadata: Dict = None
    ) -> Dict[str, Any]:
        """
        Add a document to the knowledge base

        1. Store document in documents table
        2. Chunk the content
        3. Generate embeddings for each chunk
        4. Store chunks with embeddings as JSONB
        """
        if not self.db_pool:
            return {"success": False, "error": "Database not connected"}

        if not self.gemini_client:
            return {"success": False, "error": "Gemini client not available"}

        try:
            async with self.db_pool.acquire() as conn:
                # Insert document
                doc_id = await conn.fetchval("""
                    INSERT INTO documents (tenant_id, title, content, doc_type, metadata)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING id
                """, tenant_id, title, content, doc_type, json.dumps(metadata or {}))

                # Chunk the content
                chunks = chunk_text(content)

                # Generate embeddings and store chunks
                for i, chunk in enumerate(chunks):
                    embedding = await self.gemini_client.generate_embedding(chunk)

                    # Store embedding as JSONB
                    await conn.execute("""
                        INSERT INTO document_embeddings
                        (document_id, tenant_id, chunk_text, chunk_index, embedding)
                        VALUES ($1, $2, $3, $4, $5)
                    """, doc_id, tenant_id, chunk, i, json.dumps(embedding))

                return {
                    "success": True,
                    "document_id": doc_id,
                    "chunks_created": len(chunks)
                }

        except Exception as e:
            return {"success": False, "error": str(e)}

    async def search_similar(
        self,
        query: str,
        tenant_id: int,
        top_k: int = None
    ) -> List[Dict]:
        """
        Search for similar documents using vector similarity

        Args:
            query: Search query
            tenant_id: Tenant ID for isolation
            top_k: Number of results to return

        Returns:
            List of similar document chunks with metadata
        """
        if not self.db_pool or not self.gemini_client:
            return []

        top_k = top_k or self.top_k

        try:
            # Generate query embedding
            query_embedding = await self.gemini_client.generate_query_embedding(query)

            async with self.db_pool.acquire() as conn:
                # Get all embeddings for this tenant
                rows = await conn.fetch("""
                    SELECT
                        de.id,
                        de.document_id,
                        de.chunk_text,
                        de.chunk_index,
                        de.embedding,
                        d.title,
                        d.doc_type
                    FROM document_embeddings de
                    JOIN documents d ON de.document_id = d.id
                    WHERE de.tenant_id = $1 AND d.is_active = true
                """, tenant_id)

                if not rows:
                    return []

                # Calculate similarity for each chunk
                results = []
                for row in rows:
                    stored_embedding = json.loads(row["embedding"])
                    similarity = cosine_similarity(query_embedding, stored_embedding)

                    results.append({
                        "document_id": row["document_id"],
                        "text": row["chunk_text"],
                        "chunk_index": row["chunk_index"],
                        "title": row["title"],
                        "doc_type": row["doc_type"],
                        "similarity": similarity
                    })

                # Sort by similarity and return top_k
                results.sort(key=lambda x: x["similarity"], reverse=True)
                return results[:top_k]

        except Exception as e:
            print(f"Error searching similar documents: {e}")
            return []

    async def generate_response(
        self,
        query: str,
        tenant_id: int,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Generate a RAG response for a query

        1. Search for relevant document chunks
        2. Use Gemini to generate a response with context
        """
        if not self.gemini_client:
            return {
                "success": False,
                "error": "Gemini client not available",
                "query_type": "probabilistic"
            }

        # Search for relevant chunks
        chunks = await self.search_similar(query, tenant_id)

        if not chunks:
            # No relevant documents found, generate a general response
            try:
                response = await self.gemini_client.generate_text(
                    f"You are a helpful assistant for a Financial Advisor. "
                    f"Answer this question to the best of your ability: {query}",
                    temperature=0.5
                )
                return {
                    "success": True,
                    "answer": response,
                    "sources": [],
                    "query_type": "probabilistic",
                    "note": "No specific documents found, provided general response"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "query_type": "probabilistic"
                }

        # Filter chunks with reasonable similarity (> 0.3)
        relevant_chunks = [c for c in chunks if c["similarity"] > 0.3]

        if not relevant_chunks:
            relevant_chunks = chunks[:3]  # Use top 3 anyway

        # Generate response using RAG
        try:
            result = await self.gemini_client.generate_rag_response(
                query=query,
                context_chunks=relevant_chunks
            )

            return {
                "success": True,
                "answer": result["answer"],
                "sources": result["sources"],
                "query_type": "probabilistic",
                "chunks_used": len(relevant_chunks)
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "query_type": "probabilistic"
            }

    async def get_documents(self, tenant_id: int) -> List[Dict]:
        """Get all documents for a tenant"""
        if not self.db_pool:
            return []

        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT id, title, doc_type, created_at, updated_at,
                           LENGTH(content) as content_length
                    FROM documents
                    WHERE tenant_id = $1 AND is_active = true
                    ORDER BY created_at DESC
                """, tenant_id)

                return [dict(row) for row in rows]

        except Exception as e:
            print(f"Error fetching documents: {e}")
            return []

    async def delete_document(self, document_id: int, tenant_id: int) -> Dict:
        """Delete a document (soft delete)"""
        if not self.db_pool:
            return {"success": False, "error": "Database not connected"}

        try:
            async with self.db_pool.acquire() as conn:
                result = await conn.execute("""
                    UPDATE documents
                    SET is_active = false, updated_at = NOW()
                    WHERE id = $1 AND tenant_id = $2
                """, document_id, tenant_id)

                if result == "UPDATE 1":
                    return {"success": True, "message": "Document deleted"}
                else:
                    return {"success": False, "error": "Document not found"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    async def embed_existing_documents(self, tenant_id: int) -> Dict:
        """
        Generate embeddings for documents that don't have them yet.
        Useful for migrating existing documents.
        """
        if not self.db_pool or not self.gemini_client:
            return {"success": False, "error": "Database or Gemini not available"}

        try:
            async with self.db_pool.acquire() as conn:
                # Find documents without embeddings
                docs = await conn.fetch("""
                    SELECT d.id, d.content
                    FROM documents d
                    LEFT JOIN document_embeddings de ON d.id = de.document_id
                    WHERE d.tenant_id = $1 AND d.is_active = true AND de.id IS NULL
                """, tenant_id)

                embedded_count = 0
                for doc in docs:
                    chunks = chunk_text(doc["content"])

                    for i, chunk in enumerate(chunks):
                        embedding = await self.gemini_client.generate_embedding(chunk)

                        await conn.execute("""
                            INSERT INTO document_embeddings
                            (document_id, tenant_id, chunk_text, chunk_index, embedding)
                            VALUES ($1, $2, $3, $4, $5)
                        """, doc["id"], tenant_id, chunk, i, json.dumps(embedding))

                    embedded_count += 1

                return {
                    "success": True,
                    "documents_embedded": embedded_count
                }

        except Exception as e:
            return {"success": False, "error": str(e)}


# Singleton
_rag_handler: Optional[RAGHandler] = None


def get_rag_handler(db_pool=None, gemini_client=None) -> RAGHandler:
    """Get or create the RAG handler"""
    global _rag_handler
    if _rag_handler is None:
        _rag_handler = RAGHandler(db_pool, gemini_client)
    else:
        if db_pool and _rag_handler.db_pool is None:
            _rag_handler.db_pool = db_pool
        if gemini_client and _rag_handler.gemini_client is None:
            _rag_handler.gemini_client = gemini_client
    return _rag_handler
