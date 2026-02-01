"""
Audit Logging Module
====================
Comprehensive activity logging for security, monitoring, and troubleshooting.

Tracks:
- WHO: User ID, email, role
- WHAT: Action, resource, changes made
- WHEN: Timestamp
- WHERE: IP address, user agent
"""

from fastapi import APIRouter, HTTPException, Depends, Request, Query
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from decimal import Decimal
from pydantic import BaseModel
import json

# Custom JSON encoder to handle Decimal and datetime types
class AuditJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

# Import auth for admin protection
import auth

# =============================================
# Router Setup
# =============================================

router = APIRouter(prefix="/api/audit", tags=["Audit Logs"])

# Database pool - set from main.py
db_pool = None

def set_db_pool(pool):
    global db_pool
    db_pool = pool

async def get_db():
    if not db_pool:
        raise HTTPException(status_code=503, detail="Database not available")
    return db_pool

# =============================================
# Pydantic Models
# =============================================

class AuditLogEntry(BaseModel):
    id: int
    user_id: Optional[int]
    user_email: Optional[str]
    user_role: Optional[str]
    action: str
    resource_type: str
    resource_id: Optional[int]
    description: Optional[str]
    ip_address: Optional[str]
    created_at: datetime
    changed_fields: Optional[List[str]]
    old_values: Optional[Dict]
    new_values: Optional[Dict]

class AuditStats(BaseModel):
    total_actions: int
    creates: int
    reads: int
    updates: int
    deletes: int
    searches: int
    unique_users: int
    period_start: datetime
    period_end: datetime

# =============================================
# Audit Logging Function
# =============================================

async def log_activity(
    pool,
    user: Optional[dict],
    action: str,
    resource_type: str,
    resource_id: Optional[int] = None,
    old_values: Optional[dict] = None,
    new_values: Optional[dict] = None,
    description: Optional[str] = None,
    request: Optional[Request] = None,
    response_status: int = 200,
    search_criteria: Optional[dict] = None,
    results_count: Optional[int] = None
):
    """
    Log an activity to the audit trail.

    Args:
        pool: Database connection pool
        user: Current user dict (id, email, role)
        action: Action type (CREATE, READ, UPDATE, DELETE, SEARCH, etc.)
        resource_type: Type of resource (clients, users, etc.)
        resource_id: ID of the affected resource
        old_values: Previous values (for UPDATE/DELETE)
        new_values: New values (for CREATE/UPDATE)
        description: Human-readable description
        request: FastAPI Request object (for IP, user agent)
        response_status: HTTP status code
        search_criteria: Search parameters (for SEARCH action)
        results_count: Number of results (for SEARCH/LIST action)
    """

    # Calculate changed fields
    changed_fields = None
    if old_values and new_values:
        changed_fields = [
            key for key in new_values.keys()
            if key in old_values and old_values[key] != new_values[key]
        ]

    # Extract request info
    ip_address = None
    user_agent = None
    request_path = None
    request_method = None

    if request:
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent", "")[:500]
        request_path = str(request.url.path)
        request_method = request.method

    # Generate description if not provided
    if not description and user:
        resource_desc = f"{resource_type}"
        if resource_id:
            resource_desc += f" #{resource_id}"
        description = f"{user.get('email', 'Unknown')} performed {action} on {resource_desc}"

    query = """
        INSERT INTO audit_logs (
            user_id, user_email, user_role,
            action, resource_type, resource_id,
            old_values, new_values, changed_fields,
            ip_address, user_agent,
            description, request_path, request_method, response_status,
            search_criteria, results_count
        ) VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17
        )
    """

    try:
        async with pool.acquire() as conn:
            await conn.execute(
                query,
                user.get("id") if user else None,
                user.get("email") if user else None,
                user.get("role") if user else None,
                action,
                resource_type,
                resource_id,
                json.dumps(old_values, cls=AuditJSONEncoder) if old_values else None,
                json.dumps(new_values, cls=AuditJSONEncoder) if new_values else None,
                changed_fields,
                ip_address,
                user_agent,
                description,
                request_path,
                request_method,
                response_status,
                json.dumps(search_criteria, cls=AuditJSONEncoder) if search_criteria else None,
                results_count
            )
    except Exception as e:
        # Don't let audit logging failures break the main operation
        print(f"Audit logging failed: {e}")

# =============================================
# Admin Endpoints for Viewing Audit Logs
# =============================================

@router.get("/logs")
async def get_audit_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    action: Optional[str] = Query(None, description="Filter by action type"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    user_id: Optional[int] = Query(None, description="Filter by user ID"),
    from_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get audit logs with filtering options.
    """
    pool = await get_db()

    # Build query with filters
    conditions = []
    params = []
    param_count = 0

    if action:
        param_count += 1
        conditions.append(f"action = ${param_count}")
        params.append(action)

    if resource_type:
        param_count += 1
        conditions.append(f"resource_type = ${param_count}")
        params.append(resource_type)

    if user_id:
        param_count += 1
        conditions.append(f"user_id = ${param_count}")
        params.append(user_id)

    if from_date:
        param_count += 1
        conditions.append(f"created_at >= ${param_count}")
        params.append(from_date)

    if to_date:
        param_count += 1
        conditions.append(f"created_at <= ${param_count}::date + interval '1 day'")
        params.append(to_date)

    where_clause = ""
    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # Count query
    count_query = f"SELECT COUNT(*) FROM audit_logs {where_clause}"

    # Data query
    param_count += 1
    skip_param = param_count
    param_count += 1
    limit_param = param_count
    params.extend([skip, limit])

    data_query = f"""
        SELECT id, user_id, user_email, user_role, action, resource_type, resource_id,
               old_values, new_values, changed_fields, description,
               ip_address, user_agent, request_path, request_method, response_status,
               search_criteria, results_count, created_at
        FROM audit_logs
        {where_clause}
        ORDER BY created_at DESC
        OFFSET ${skip_param} LIMIT ${limit_param}
    """

    try:
        async with pool.acquire() as conn:
            if params[:-2]:  # If we have filter params
                total = await conn.fetchval(count_query, *params[:-2])
                rows = await conn.fetch(data_query, *params)
            else:
                total = await conn.fetchval(count_query)
                rows = await conn.fetch(data_query, skip, limit)

            logs = []
            for row in rows:
                log_entry = dict(row)
                # Convert datetime to ISO string
                if log_entry.get('created_at'):
                    log_entry['created_at'] = log_entry['created_at'].isoformat()
                logs.append(log_entry)

            return {
                "total": total,
                "skip": skip,
                "limit": limit,
                "logs": logs
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch audit logs: {str(e)}")

@router.get("/logs/{log_id}")
async def get_audit_log_detail(
    log_id: int,
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get detailed view of a single audit log entry.
    """
    pool = await get_db()

    query = """
        SELECT * FROM audit_logs WHERE id = $1
    """

    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(query, log_id)
            if not row:
                raise HTTPException(status_code=404, detail="Audit log not found")

            log_entry = dict(row)
            if log_entry.get('created_at'):
                log_entry['created_at'] = log_entry['created_at'].isoformat()

            return log_entry
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch audit log: {str(e)}")

@router.get("/stats")
async def get_audit_stats(
    days: int = Query(7, ge=1, le=90, description="Number of days to analyze"),
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get audit statistics for the specified period.
    """
    pool = await get_db()

    query = """
        SELECT
            COUNT(*) as total_actions,
            COUNT(*) FILTER (WHERE action = 'CREATE') as creates,
            COUNT(*) FILTER (WHERE action = 'READ') as reads,
            COUNT(*) FILTER (WHERE action = 'UPDATE') as updates,
            COUNT(*) FILTER (WHERE action = 'DELETE') as deletes,
            COUNT(*) FILTER (WHERE action = 'SEARCH') as searches,
            COUNT(*) FILTER (WHERE action = 'LOGIN') as logins,
            COUNT(*) FILTER (WHERE action = 'LOGOUT') as logouts,
            COUNT(*) FILTER (WHERE action = 'EXPORT') as exports,
            COUNT(DISTINCT user_id) as unique_users,
            COUNT(DISTINCT ip_address) as unique_ips,
            MIN(created_at) as first_activity,
            MAX(created_at) as last_activity
        FROM audit_logs
        WHERE created_at > NOW() - ($1 || ' days')::INTERVAL
    """

    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(query, str(days))

            stats = dict(row)
            if stats.get('first_activity'):
                stats['first_activity'] = stats['first_activity'].isoformat()
            if stats.get('last_activity'):
                stats['last_activity'] = stats['last_activity'].isoformat()
            stats['period_days'] = days

            return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch stats: {str(e)}")

@router.get("/activity-by-user")
async def get_activity_by_user(
    days: int = Query(7, ge=1, le=90),
    limit: int = Query(20, ge=1, le=100),
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get activity breakdown by user.
    """
    pool = await get_db()

    query = """
        SELECT
            user_id,
            user_email,
            user_role,
            COUNT(*) as total_actions,
            COUNT(*) FILTER (WHERE action = 'CREATE') as creates,
            COUNT(*) FILTER (WHERE action = 'UPDATE') as updates,
            COUNT(*) FILTER (WHERE action = 'DELETE') as deletes,
            MAX(created_at) as last_activity
        FROM audit_logs
        WHERE created_at > NOW() - ($1 || ' days')::INTERVAL
        GROUP BY user_id, user_email, user_role
        ORDER BY total_actions DESC
        LIMIT $2
    """

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, str(days), limit)

            users = []
            for row in rows:
                user_data = dict(row)
                if user_data.get('last_activity'):
                    user_data['last_activity'] = user_data['last_activity'].isoformat()
                users.append(user_data)

            return {"period_days": days, "users": users}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch user activity: {str(e)}")

@router.get("/activity-by-resource/{resource_id}")
async def get_activity_for_resource(
    resource_id: int,
    resource_type: str = Query("clients", description="Resource type"),
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get all activity for a specific resource (e.g., client).
    """
    pool = await get_db()

    query = """
        SELECT id, user_email, user_role, action, description,
               old_values, new_values, changed_fields,
               ip_address, created_at
        FROM audit_logs
        WHERE resource_type = $1 AND resource_id = $2
        ORDER BY created_at DESC
        LIMIT 100
    """

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, resource_type, resource_id)

            logs = []
            for row in rows:
                log_entry = dict(row)
                if log_entry.get('created_at'):
                    log_entry['created_at'] = log_entry['created_at'].isoformat()
                logs.append(log_entry)

            return {
                "resource_type": resource_type,
                "resource_id": resource_id,
                "activity_count": len(logs),
                "logs": logs
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch resource activity: {str(e)}")

@router.get("/recent")
async def get_recent_activity(
    hours: int = Query(24, ge=1, le=168, description="Hours to look back"),
    limit: int = Query(50, ge=1, le=200),
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get recent activity feed.
    """
    pool = await get_db()

    query = """
        SELECT id, user_email, user_role, action, resource_type, resource_id,
               description, ip_address, created_at, response_status
        FROM audit_logs
        WHERE created_at > NOW() - ($1 || ' hours')::INTERVAL
        ORDER BY created_at DESC
        LIMIT $2
    """

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, str(hours), limit)

            activities = []
            for row in rows:
                activity = dict(row)
                if activity.get('created_at'):
                    activity['created_at'] = activity['created_at'].isoformat()
                activities.append(activity)

            return {
                "period_hours": hours,
                "count": len(activities),
                "activities": activities
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch recent activity: {str(e)}")

@router.get("/suspicious")
async def get_suspicious_activity(
    days: int = Query(7, ge=1, le=30),
    admin: dict = Depends(auth.require_admin)
):
    """
    [Admin Only] Get potentially suspicious activities.
    """
    pool = await get_db()

    query = """
        SELECT id, user_email, user_role, action, resource_type, resource_id,
               description, ip_address, created_at, response_status
        FROM audit_logs
        WHERE created_at > NOW() - ($1 || ' days')::INTERVAL
        AND (
            response_status >= 400
            OR action = 'DELETE'
            OR description LIKE '%Access denied%'
            OR description LIKE '%failed%'
        )
        ORDER BY created_at DESC
        LIMIT 100
    """

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, str(days))

            activities = []
            for row in rows:
                activity = dict(row)
                if activity.get('created_at'):
                    activity['created_at'] = activity['created_at'].isoformat()
                activities.append(activity)

            return {
                "period_days": days,
                "suspicious_count": len(activities),
                "activities": activities
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch suspicious activity: {str(e)}")
