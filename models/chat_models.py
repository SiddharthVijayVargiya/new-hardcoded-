"""
Pydantic models for Chat API
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


class ChatQuery(BaseModel):
    """Input model for chat queries"""
    query: str = Field(..., min_length=1, max_length=2000, description="User's question or command")
    session_id: Optional[int] = Field(None, description="Optional chat session ID for conversation history")


class ChatSource(BaseModel):
    """Source reference for RAG responses"""
    title: str
    doc_id: Optional[int] = None
    relevance: Optional[float] = None


class ChatMetadata(BaseModel):
    """Metadata about the query processing"""
    query_type: str  # deterministic, probabilistic, hybrid
    classification_confidence: float
    classification_reasoning: Optional[str] = None
    latency_ms: int
    workflow_used: Optional[str] = None


class ChatResponse(BaseModel):
    """Response model for chat queries"""
    success: bool
    type: str  # deterministic, probabilistic, hybrid
    answer: Optional[str] = None
    data: Optional[Any] = None  # For deterministic queries
    sources: List[ChatSource] = []
    metadata: ChatMetadata
    error: Optional[str] = None


class DocumentUpload(BaseModel):
    """Input model for document upload"""
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=10)
    doc_type: str = Field(default="knowledge", pattern="^(knowledge|policy|faq|product|process)$")
    metadata: Optional[Dict[str, Any]] = None


class DocumentResponse(BaseModel):
    """Response model for document operations"""
    success: bool
    document_id: Optional[int] = None
    chunks_created: Optional[int] = None
    message: Optional[str] = None
    error: Optional[str] = None


class DocumentInfo(BaseModel):
    """Document information model"""
    id: int
    title: str
    doc_type: str
    content_length: int
    created_at: datetime
    updated_at: datetime


class ChatSession(BaseModel):
    """Chat session model"""
    id: int
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ChatMessage(BaseModel):
    """Chat message model"""
    id: int
    role: str  # user or assistant
    content: str
    query_type: Optional[str] = None
    sources: List[ChatSource] = []
    created_at: datetime


class ChatHistoryResponse(BaseModel):
    """Response model for chat history"""
    session: ChatSession
    messages: List[ChatMessage]
