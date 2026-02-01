"""
N8N Workflow Handler for Deterministic Pipeline
Integrates with N8N webhooks to execute database queries
Falls back to direct DB queries when N8N is not available
"""

import os
import httpx
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv
from .db_query_handler import get_db_handler

load_dotenv()

N8N_BASE_URL = os.getenv("N8N_BASE_URL", "http://localhost:5678")
N8N_WEBHOOK_PATH = os.getenv("N8N_WEBHOOK_PATH", "/webhook")


class N8NHandler:
    """Handles communication with N8N workflows"""

    def __init__(self):
        self.base_url = N8N_BASE_URL
        self.webhook_path = N8N_WEBHOOK_PATH
        self.timeout = 30.0  # seconds

    async def call_workflow(
        self,
        workflow_name: str,
        webhook_url: str,
        tenant_id: int,
        parameters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Call an N8N workflow via webhook

        Args:
            workflow_name: Name of the workflow (for logging)
            webhook_url: Full webhook URL
            tenant_id: Tenant ID for data isolation
            parameters: Parameters to pass to the workflow

        Returns:
            Response from the N8N workflow
        """
        payload = {
            "tenant_id": tenant_id,
            "workflow": workflow_name,
            **parameters
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    webhook_url,
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )

                if response.status_code == 200:
                    return {
                        "success": True,
                        "data": response.json(),
                        "workflow": workflow_name
                    }
                else:
                    return {
                        "success": False,
                        "error": f"N8N returned status {response.status_code}",
                        "details": response.text,
                        "workflow": workflow_name
                    }

        except httpx.TimeoutException:
            return {
                "success": False,
                "error": "N8N workflow timed out",
                "workflow": workflow_name
            }
        except httpx.ConnectError:
            return {
                "success": False,
                "error": "Could not connect to N8N. Is it running?",
                "workflow": workflow_name
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "workflow": workflow_name
            }

    async def check_n8n_health(self) -> bool:
        """Check if N8N is reachable"""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/healthz")
                return response.status_code == 200
        except:
            return False

    def build_webhook_url(self, endpoint: str) -> str:
        """Build full webhook URL from endpoint"""
        if endpoint.startswith("http"):
            return endpoint
        return f"{self.base_url}{self.webhook_path}/{endpoint}"


class DeterministicQueryHandler:
    """
    Handles deterministic queries by routing to appropriate N8N workflows
    Falls back to direct DB queries when N8N is not available
    """

    def __init__(self, db_pool=None):
        self.n8n = N8NHandler()
        self.db_pool = db_pool
        self.db_handler = get_db_handler(db_pool)
        self.use_direct_db = True  # Fallback to direct DB when N8N unavailable

    async def get_available_workflows(self) -> List[Dict]:
        """Get list of available N8N workflows from database"""
        if not self.db_pool:
            # Return default workflows if no DB connection
            return self._get_default_workflows()

        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT workflow_name, webhook_url, description,
                           required_params, sample_queries, intent_keywords
                    FROM n8n_workflows
                    WHERE is_active = true
                """)
                return [dict(row) for row in rows]
        except Exception as e:
            print(f"Error fetching workflows: {e}")
            return self._get_default_workflows()

    def _get_default_workflows(self) -> List[Dict]:
        """Default workflows when DB is not available"""
        return [
            {
                "workflow_name": "get_client_by_id",
                "webhook_url": "http://localhost:5678/webhook/get-client",
                "description": "Fetch client details by their ID",
                "required_params": ["client_id"],
                "sample_queries": ["Show client 123", "Get details of client ID 5"],
                "intent_keywords": ["client", "details", "information", "profile", "id"]
            },
            {
                "workflow_name": "search_clients",
                "webhook_url": "http://localhost:5678/webhook/search-clients",
                "description": "Search clients by name, mobile, PAN, or Aadhaar",
                "required_params": ["search_term"],
                "sample_queries": ["Find client named Rajesh", "Search for PAN ABCDE1234F"],
                "intent_keywords": ["search", "find", "lookup", "name", "mobile", "pan"]
            },
            {
                "workflow_name": "get_recent_clients",
                "webhook_url": "http://localhost:5678/webhook/recent-clients",
                "description": "Get most recently added clients",
                "required_params": ["limit"],
                "sample_queries": ["Show my recent clients", "List last 10 clients"],
                "intent_keywords": ["recent", "latest", "new", "last"]
            },
            {
                "workflow_name": "get_client_stats",
                "webhook_url": "http://localhost:5678/webhook/client-stats",
                "description": "Get overall statistics - total clients, SIP amounts, etc.",
                "required_params": [],
                "sample_queries": ["How many clients do I have?", "Show my statistics"],
                "intent_keywords": ["stats", "statistics", "summary", "total", "count"]
            },
            {
                "workflow_name": "get_sip_summary",
                "webhook_url": "http://localhost:5678/webhook/sip-summary",
                "description": "Get SIP investment summary and breakdown",
                "required_params": [],
                "sample_queries": ["Show SIP summary", "My SIP investments"],
                "intent_keywords": ["sip", "investment", "mutual fund"]
            }
        ]

    async def execute_query(
        self,
        query: str,
        tenant_id: int,
        gemini_client,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Execute a deterministic query by:
        1. Getting available workflows
        2. Using Gemini to select the best workflow
        3. Extracting parameters from the query
        4. Calling N8N workflow OR direct DB (fallback)
        """
        # Get available workflows
        workflows = await self.get_available_workflows()

        if not workflows:
            return {
                "success": False,
                "error": "No workflows available",
                "query_type": "deterministic"
            }

        # Use Gemini to select the best workflow
        selection = await gemini_client.select_workflow(query, workflows)

        if not selection.get("workflow_name"):
            return {
                "success": False,
                "error": "Could not determine which workflow to use for this query",
                "query_type": "deterministic"
            }

        workflow_name = selection["workflow_name"]

        # Find the selected workflow
        selected_workflow = next(
            (w for w in workflows if w["workflow_name"] == workflow_name),
            None
        )

        if not selected_workflow:
            return {
                "success": False,
                "error": f"Workflow '{workflow_name}' not found",
                "query_type": "deterministic"
            }

        # Extract parameters from the query
        required_params = selected_workflow.get("required_params", [])
        if isinstance(required_params, str):
            import json
            required_params = json.loads(required_params)

        parameters = {}
        if required_params:
            parameters = await gemini_client.extract_query_parameters(
                query,
                workflow_name,
                required_params
            )

        # Try N8N first, fallback to direct DB
        n8n_available = await self.n8n.check_n8n_health()

        if n8n_available:
            # Call the N8N workflow
            result = await self.n8n.call_workflow(
                workflow_name=workflow_name,
                webhook_url=selected_workflow["webhook_url"],
                tenant_id=tenant_id,
                parameters=parameters
            )
        else:
            # Fallback to direct DB queries
            result = await self._execute_direct_db(
                workflow_name=workflow_name,
                tenant_id=tenant_id,
                parameters=parameters
            )

        return {
            **result,
            "query_type": "deterministic",
            "workflow_used": workflow_name,
            "parameters_extracted": parameters,
            "source": "n8n" if n8n_available else "direct_db"
        }

    async def _execute_direct_db(
        self,
        workflow_name: str,
        tenant_id: int,
        parameters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute query directly against database (fallback when N8N unavailable)"""

        # Update db_handler pool if needed
        if self.db_pool and not self.db_handler.db_pool:
            self.db_handler.db_pool = self.db_pool

        try:
            if workflow_name == "get_client_stats":
                data = await self.db_handler.get_client_stats(tenant_id)
                return {"success": True, "data": data, "workflow": workflow_name}

            elif workflow_name == "get_recent_clients":
                limit = parameters.get("limit", 10)
                if limit is None:
                    limit = 10
                data = await self.db_handler.get_recent_clients(tenant_id, int(limit))
                return {"success": True, "data": data, "workflow": workflow_name}

            elif workflow_name == "search_clients":
                search_term = parameters.get("search_term", "")
                if not search_term:
                    return {"success": False, "error": "Search term required", "workflow": workflow_name}
                data = await self.db_handler.search_clients(tenant_id, search_term)
                return {"success": True, "data": data, "workflow": workflow_name}

            elif workflow_name == "get_client_by_id":
                client_id = parameters.get("client_id")
                if not client_id:
                    return {"success": False, "error": "Client ID required", "workflow": workflow_name}
                data = await self.db_handler.get_client_by_id(tenant_id, int(client_id))
                if data:
                    return {"success": True, "data": data, "workflow": workflow_name}
                else:
                    return {"success": False, "error": "Client not found", "workflow": workflow_name}

            elif workflow_name == "get_sip_summary":
                data = await self.db_handler.get_sip_summary(tenant_id)
                return {"success": True, "data": data, "workflow": workflow_name}

            elif workflow_name == "get_clients_by_status":
                status_type = parameters.get("status_type", "sip")
                status_value = parameters.get("status_value", "active")
                data = await self.db_handler.get_clients_by_status(tenant_id, status_type, status_value)
                return {"success": True, "data": data, "workflow": workflow_name}

            else:
                return {
                    "success": False,
                    "error": f"Unknown workflow: {workflow_name}",
                    "workflow": workflow_name
                }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "workflow": workflow_name
            }


# Singleton
_deterministic_handler: Optional[DeterministicQueryHandler] = None


def get_deterministic_handler(db_pool=None) -> DeterministicQueryHandler:
    """Get or create the deterministic query handler"""
    global _deterministic_handler
    if _deterministic_handler is None:
        _deterministic_handler = DeterministicQueryHandler(db_pool)
    elif db_pool and _deterministic_handler.db_pool is None:
        _deterministic_handler.db_pool = db_pool
        _deterministic_handler.db_handler.db_pool = db_pool
    return _deterministic_handler
