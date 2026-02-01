"""
Direct Database Query Handler
Fallback for deterministic queries when N8N is not available
"""

import json
from typing import Optional, Dict, Any, List
from decimal import Decimal


class DecimalEncoder(json.JSONEncoder):
    """Handle Decimal serialization"""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def row_to_dict(row) -> dict:
    """Convert asyncpg Record to dictionary"""
    d = dict(row)
    for key in ['created_at', 'updated_at']:
        if key in d and d[key]:
            d[key] = d[key].isoformat()
    if 'sip_amount' in d and d['sip_amount']:
        d['sip_amount'] = float(d['sip_amount'])
    # Handle JSONB fields
    for key in ['mutual_funds', 'life_insurance', 'health_insurance', 'metadata']:
        if key in d and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except:
                pass
    return d


class DirectDBHandler:
    """
    Handles deterministic queries directly against PostgreSQL
    Used as fallback when N8N is not available
    """

    def __init__(self, db_pool=None):
        self.db_pool = db_pool

    async def get_client_stats(self, tenant_id: int) -> Dict[str, Any]:
        """Get overall client statistics"""
        if not self.db_pool:
            return {"error": "Database not connected"}

        try:
            async with self.db_pool.acquire() as conn:
                stats = await conn.fetchrow("""
                    SELECT
                        COUNT(*) as total_clients,
                        COUNT(CASE WHEN sip_status = 'active' THEN 1 END) as active_sip_clients,
                        COUNT(CASE WHEN sip_status = 'paused' THEN 1 END) as paused_sip_clients,
                        COUNT(CASE WHEN sip_status = 'inactive' THEN 1 END) as inactive_sip_clients,
                        COALESCE(SUM(sip_amount), 0) as total_sip_amount,
                        COALESCE(AVG(sip_amount), 0) as avg_sip_amount,
                        COUNT(CASE WHEN gst_status = 'registered' THEN 1 END) as gst_registered,
                        COUNT(CASE WHEN itr_status = 'filed' THEN 1 END) as itr_filed
                    FROM clients
                """)

                return {
                    "total_clients": stats["total_clients"],
                    "active_sip_clients": stats["active_sip_clients"],
                    "paused_sip_clients": stats["paused_sip_clients"],
                    "inactive_sip_clients": stats["inactive_sip_clients"],
                    "total_sip_amount": float(stats["total_sip_amount"]),
                    "avg_sip_amount": round(float(stats["avg_sip_amount"]), 2),
                    "gst_registered": stats["gst_registered"],
                    "itr_filed": stats["itr_filed"]
                }

        except Exception as e:
            return {"error": str(e)}

    async def get_recent_clients(self, tenant_id: int, limit: int = 10) -> List[Dict]:
        """Get most recently added clients"""
        if not self.db_pool:
            return []

        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT id, name, mobile, email, pan_number, sip_status, sip_amount, created_at
                    FROM clients
                    ORDER BY created_at DESC
                    LIMIT $1
                """, limit)

                return [row_to_dict(row) for row in rows]

        except Exception as e:
            print(f"Error: {e}")
            return []

    async def search_clients(self, tenant_id: int, search_term: str) -> List[Dict]:
        """Search clients by name, mobile, PAN, or Aadhaar"""
        if not self.db_pool:
            return []

        try:
            search_pattern = f"%{search_term}%"
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT id, name, mobile, email, pan_number, aadhaar_number,
                           sip_status, sip_amount, created_at
                    FROM clients
                    WHERE
                        name ILIKE $1 OR
                        mobile ILIKE $1 OR
                        pan_number ILIKE $1 OR
                        aadhaar_number ILIKE $1 OR
                        email ILIKE $1
                    ORDER BY name
                    LIMIT 20
                """, search_pattern)

                return [row_to_dict(row) for row in rows]

        except Exception as e:
            print(f"Error: {e}")
            return []

    async def get_client_by_id(self, tenant_id: int, client_id: int) -> Optional[Dict]:
        """Get client details by ID"""
        if not self.db_pool:
            return None

        try:
            async with self.db_pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT * FROM clients WHERE id = $1
                """, client_id)

                if row:
                    return row_to_dict(row)
                return None

        except Exception as e:
            print(f"Error: {e}")
            return None

    async def get_sip_summary(self, tenant_id: int) -> Dict[str, Any]:
        """Get SIP investment summary"""
        if not self.db_pool:
            return {"error": "Database not connected"}

        try:
            async with self.db_pool.acquire() as conn:
                # Get SIP breakdown by status
                sip_stats = await conn.fetch("""
                    SELECT
                        sip_status,
                        COUNT(*) as count,
                        COALESCE(SUM(sip_amount), 0) as total_amount
                    FROM clients
                    GROUP BY sip_status
                    ORDER BY total_amount DESC
                """)

                # Get top SIP investors
                top_investors = await conn.fetch("""
                    SELECT name, sip_amount, sip_status
                    FROM clients
                    WHERE sip_amount > 0
                    ORDER BY sip_amount DESC
                    LIMIT 5
                """)

                return {
                    "by_status": [
                        {
                            "status": row["sip_status"],
                            "count": row["count"],
                            "total_amount": float(row["total_amount"])
                        }
                        for row in sip_stats
                    ],
                    "top_investors": [
                        {
                            "name": row["name"],
                            "sip_amount": float(row["sip_amount"]),
                            "status": row["sip_status"]
                        }
                        for row in top_investors
                    ]
                }

        except Exception as e:
            return {"error": str(e)}

    async def get_clients_by_status(
        self,
        tenant_id: int,
        status_type: str,
        status_value: str
    ) -> List[Dict]:
        """Filter clients by SIP/ITR/GST status"""
        if not self.db_pool:
            return []

        status_column_map = {
            "sip": "sip_status",
            "itr": "itr_status",
            "gst": "gst_status"
        }

        column = status_column_map.get(status_type.lower())
        if not column:
            return []

        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch(f"""
                    SELECT id, name, mobile, email, pan_number,
                           sip_status, sip_amount, itr_status, gst_status
                    FROM clients
                    WHERE {column} = $1
                    ORDER BY name
                    LIMIT 50
                """, status_value)

                return [row_to_dict(row) for row in rows]

        except Exception as e:
            print(f"Error: {e}")
            return []


# Singleton
_db_handler: Optional[DirectDBHandler] = None


def get_db_handler(db_pool=None) -> DirectDBHandler:
    """Get or create the direct DB handler"""
    global _db_handler
    if _db_handler is None:
        _db_handler = DirectDBHandler(db_pool)
    elif db_pool and _db_handler.db_pool is None:
        _db_handler.db_pool = db_pool
    return _db_handler
