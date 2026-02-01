"""
Query Router - Central orchestration for the Agentic RAG System
Routes queries to deterministic, probabilistic, or hybrid pipelines
"""

import time
from typing import Optional, Dict, Any
from .gemini_client import get_gemini_client
from .n8n_handler import get_deterministic_handler
from .rag_handler import get_rag_handler


class QueryRouter:
    """
    Central router that:
    1. Classifies incoming queries
    2. Routes to appropriate pipeline
    3. Handles hybrid queries
    4. Logs queries for analytics
    """

    def __init__(self, db_pool=None):
        self.db_pool = db_pool
        self.gemini_client = get_gemini_client()
        self.deterministic_handler = get_deterministic_handler(db_pool)
        self.rag_handler = get_rag_handler(db_pool, self.gemini_client)

    async def route_query(
        self,
        query: str,
        tenant_id: int,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Main entry point for routing queries

        Args:
            query: User's natural language query
            tenant_id: Tenant ID for data isolation
            user_id: Optional user ID for logging

        Returns:
            Response dict with answer, sources, and metadata
        """
        start_time = time.time()

        try:
            # Step 1: Classify the query
            classification = await self.gemini_client.classify_query(query)
            query_type = classification.get("type", "probabilistic")
            confidence = classification.get("confidence", 0.5)

            # Step 2: Route based on classification
            if query_type == "deterministic":
                result = await self._handle_deterministic(query, tenant_id, user_id)
            elif query_type == "probabilistic":
                result = await self._handle_probabilistic(query, tenant_id, user_id)
            else:  # hybrid
                result = await self._handle_hybrid(query, tenant_id, user_id)

            # Add metadata
            latency_ms = int((time.time() - start_time) * 1000)
            result["metadata"] = {
                "query_type": query_type,
                "classification_confidence": confidence,
                "classification_reasoning": classification.get("reasoning", ""),
                "latency_ms": latency_ms
            }

            # Log the query
            await self._log_query(
                tenant_id=tenant_id,
                user_id=user_id,
                query_text=query,
                query_type=query_type,
                response=result,
                latency_ms=latency_ms
            )

            return result

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            error_result = {
                "success": False,
                "error": str(e),
                "metadata": {
                    "query_type": "error",
                    "latency_ms": latency_ms
                }
            }

            await self._log_query(
                tenant_id=tenant_id,
                user_id=user_id,
                query_text=query,
                query_type="error",
                response=error_result,
                latency_ms=latency_ms,
                success=False,
                error_message=str(e)
            )

            return error_result

    async def _handle_deterministic(
        self,
        query: str,
        tenant_id: int,
        user_id: Optional[int]
    ) -> Dict[str, Any]:
        """Handle deterministic queries via N8N"""
        result = await self.deterministic_handler.execute_query(
            query=query,
            tenant_id=tenant_id,
            gemini_client=self.gemini_client,
            user_id=user_id
        )

        # Format response
        if result.get("success"):
            return {
                "success": True,
                "type": "deterministic",
                "data": result.get("data"),
                "workflow_used": result.get("workflow_used"),
                "parameters": result.get("parameters_extracted")
            }
        else:
            # Fallback to RAG if N8N fails
            return await self._handle_probabilistic(query, tenant_id, user_id)

    async def _handle_probabilistic(
        self,
        query: str,
        tenant_id: int,
        user_id: Optional[int]
    ) -> Dict[str, Any]:
        """Handle probabilistic queries via RAG"""
        result = await self.rag_handler.generate_response(
            query=query,
            tenant_id=tenant_id,
            user_id=user_id
        )

        return {
            "success": result.get("success", False),
            "type": "probabilistic",
            "answer": result.get("answer"),
            "sources": result.get("sources", []),
            "chunks_used": result.get("chunks_used", 0),
            "error": result.get("error")
        }

    async def _handle_hybrid(
        self,
        query: str,
        tenant_id: int,
        user_id: Optional[int]
    ) -> Dict[str, Any]:
        """Handle hybrid queries - combine deterministic and probabilistic results"""

        # Run both pipelines
        det_result = await self._handle_deterministic(query, tenant_id, user_id)
        prob_result = await self._handle_probabilistic(query, tenant_id, user_id)

        # Merge results
        combined_answer = ""

        # Add deterministic data if available
        if det_result.get("success") and det_result.get("data"):
            combined_answer += "**Data from your records:**\n"
            combined_answer += self._format_data(det_result.get("data"))
            combined_answer += "\n\n"

        # Add probabilistic answer
        if prob_result.get("answer"):
            combined_answer += "**Additional Information:**\n"
            combined_answer += prob_result.get("answer", "")

        return {
            "success": True,
            "type": "hybrid",
            "answer": combined_answer,
            "deterministic_data": det_result.get("data") if det_result.get("success") else None,
            "probabilistic_answer": prob_result.get("answer"),
            "sources": prob_result.get("sources", []),
            "workflow_used": det_result.get("workflow_used")
        }

    def _format_data(self, data: Any) -> str:
        """Format deterministic data for display"""
        if isinstance(data, list):
            if len(data) == 0:
                return "No records found."
            elif len(data) == 1:
                return self._format_single_record(data[0])
            else:
                return f"Found {len(data)} records:\n" + "\n".join(
                    [f"- {self._format_single_record(item)}" for item in data[:10]]
                )
        elif isinstance(data, dict):
            return self._format_single_record(data)
        else:
            return str(data)

    def _format_single_record(self, record: dict) -> str:
        """Format a single record for display"""
        if isinstance(record, dict):
            key_fields = ["name", "title", "id", "total", "count", "amount", "balance"]
            parts = []
            for key in key_fields:
                if key in record:
                    parts.append(f"{key}: {record[key]}")
            if parts:
                return ", ".join(parts)
            return str(record)
        return str(record)

    async def _log_query(
        self,
        tenant_id: int,
        user_id: Optional[int],
        query_text: str,
        query_type: str,
        response: Dict,
        latency_ms: int,
        success: bool = True,
        error_message: str = None
    ):
        """Log query to database for analytics"""
        if not self.db_pool:
            return

        try:
            import json
            async with self.db_pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO query_logs
                    (tenant_id, user_id, query_text, query_type, response_text,
                     sources, latency_ms, success, error_message)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                """,
                    tenant_id,
                    user_id,
                    query_text,
                    query_type,
                    response.get("answer") or json.dumps(response.get("data", {})),
                    json.dumps(response.get("sources", [])),
                    latency_ms,
                    success,
                    error_message
                )
        except Exception as e:
            print(f"Error logging query: {e}")


# Singleton
_query_router: Optional[QueryRouter] = None


def get_query_router(db_pool=None) -> QueryRouter:
    """Get or create the query router"""
    global _query_router
    if _query_router is None:
        _query_router = QueryRouter(db_pool)
    elif db_pool and _query_router.db_pool is None:
        _query_router.db_pool = db_pool
        _query_router.deterministic_handler.db_pool = db_pool
        _query_router.rag_handler.db_pool = db_pool
    return _query_router
