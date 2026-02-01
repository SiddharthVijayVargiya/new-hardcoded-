"""
Chat Router - API endpoints for the Agentic RAG System
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from typing import List, Optional
import json

from models.chat_models import (
    ChatQuery, ChatResponse, ChatMetadata, ChatSource,
    DocumentUpload, DocumentResponse, DocumentInfo
)
from services.query_router import get_query_router
from services.rag_handler import get_rag_handler
from services.gemini_client import get_gemini_client

router = APIRouter(prefix="/api/chat", tags=["Chat"])


def get_tenant_id(request: Request) -> int:
    """
    Extract tenant_id from request.
    In production, this would come from JWT token.
    For now, using header or default to 1.
    """
    tenant_id = request.headers.get("X-Tenant-ID")
    if tenant_id:
        return int(tenant_id)
    return 1  # Default tenant for testing


def get_user_id(request: Request) -> Optional[int]:
    """Extract user_id from request (from JWT in production)"""
    user_id = request.headers.get("X-User-ID")
    if user_id:
        return int(user_id)
    return None


@router.post("/query", response_model=ChatResponse)
async def chat_query(
    query: ChatQuery,
    request: Request,
    tenant_id: int = Depends(get_tenant_id),
    user_id: Optional[int] = Depends(get_user_id)
):
    """
    Process a chat query through the intelligent routing system.

    The system will:
    1. Classify the query as deterministic, probabilistic, or hybrid
    2. Route to the appropriate pipeline
    3. Return formatted response with sources

    **Examples:**
    - Deterministic: "Show my recent clients", "How many clients do I have?"
    - Probabilistic: "What are the KYC requirements?", "Explain SIP benefits"
    - Hybrid: "List my active SIPs and explain tax benefits"
    """
    try:
        # Get the query router (db_pool will be set from main app)
        query_router = get_query_router()

        # Route the query
        result = await query_router.route_query(
            query=query.query,
            tenant_id=tenant_id,
            user_id=user_id
        )

        # Format response
        metadata = result.get("metadata", {})

        return ChatResponse(
            success=result.get("success", False),
            type=result.get("type", "unknown"),
            answer=result.get("answer"),
            data=result.get("data") or result.get("deterministic_data"),
            sources=[
                ChatSource(**s) if isinstance(s, dict) else s
                for s in result.get("sources", [])
            ],
            metadata=ChatMetadata(
                query_type=metadata.get("query_type", "unknown"),
                classification_confidence=metadata.get("classification_confidence", 0),
                classification_reasoning=metadata.get("classification_reasoning"),
                latency_ms=metadata.get("latency_ms", 0),
                workflow_used=result.get("workflow_used")
            ),
            error=result.get("error")
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/documents", response_model=DocumentResponse)
async def upload_document(
    document: DocumentUpload,
    request: Request,
    tenant_id: int = Depends(get_tenant_id)
):
    """
    Upload a document to the knowledge base for RAG.

    The document will be:
    1. Stored in the documents table
    2. Split into chunks
    3. Embedded using Gemini
    4. Stored in vector database for similarity search

    **Document Types:**
    - knowledge: General knowledge articles
    - policy: Company policies
    - faq: Frequently asked questions
    - product: Product information
    - process: Process documentation
    """
    try:
        rag_handler = get_rag_handler()
        gemini_client = get_gemini_client()
        rag_handler.gemini_client = gemini_client

        result = await rag_handler.add_document(
            tenant_id=tenant_id,
            title=document.title,
            content=document.content,
            doc_type=document.doc_type,
            metadata=document.metadata
        )

        return DocumentResponse(**result)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents", response_model=List[DocumentInfo])
async def list_documents(
    request: Request,
    tenant_id: int = Depends(get_tenant_id)
):
    """Get all documents in the knowledge base for the tenant"""
    try:
        rag_handler = get_rag_handler()
        documents = await rag_handler.get_documents(tenant_id)

        return [DocumentInfo(**doc) for doc in documents]

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/documents/{document_id}", response_model=DocumentResponse)
async def delete_document(
    document_id: int,
    request: Request,
    tenant_id: int = Depends(get_tenant_id)
):
    """Delete a document from the knowledge base"""
    try:
        rag_handler = get_rag_handler()
        result = await rag_handler.delete_document(document_id, tenant_id)

        return DocumentResponse(**result)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/test-classification")
async def test_classification(
    query: str,
    request: Request
):
    """
    Test endpoint to see how a query would be classified.
    Useful for debugging and understanding the routing logic.
    """
    try:
        gemini_client = get_gemini_client()
        classification = await gemini_client.classify_query(query)

        return {
            "query": query,
            "classification": classification
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def chat_health():
    """Health check for the chat system"""
    try:
        gemini_client = get_gemini_client()

        return {
            "status": "healthy",
            "gemini": "connected" if gemini_client else "not configured"
        }

    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e)
        }


@router.post("/embed-documents")
async def embed_existing_documents(
    request: Request,
    tenant_id: int = Depends(get_tenant_id)
):
    """
    Generate embeddings for all documents that don't have them yet.
    Run this after adding sample documents to enable RAG search.
    """
    try:
        rag_handler = get_rag_handler()
        gemini_client = get_gemini_client()
        rag_handler.gemini_client = gemini_client

        result = await rag_handler.embed_existing_documents(tenant_id)

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
