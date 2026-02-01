"""
Client Management System - FastAPI Backend
==========================================
A complete CRM backend for financial advisors/CAs
"""

from fastapi import FastAPI, HTTPException, Query, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List, Any, Dict
from datetime import datetime
from decimal import Decimal
import asyncpg
import json
import os
import re

# Import auth module
import auth
# Import audit logging module
import audit
# Import chat router for Agentic RAG system
from routers import chat as chat_router
from services.query_router import get_query_router
from services.rag_handler import get_rag_handler
from services.gemini_client import get_gemini_client
from services.db_query_handler import get_db_handler

# Import Agent Management System
import sys
import os
# Add path for agent management system
_ams_path = r"C:\Users\harsh"
if _ams_path not in sys.path:
    sys.path.insert(0, _ams_path)
os.environ["PYTHONPATH"] = _ams_path + os.pathsep + os.environ.get("PYTHONPATH", "")

try:
    from agent_management_system.backend import setup_agent_management
    AMS_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Agent Management System not available: {e}")
    AMS_AVAILABLE = False
    setup_agent_management = None

# =============================================
# Configuration
# =============================================

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:8003@localhost:5432/client_management"
)

# Parse DATABASE_URL for asyncpg
def parse_database_url(url: str) -> dict:
    """Parse PostgreSQL URL into connection parameters"""
    # Handle both postgresql:// and postgres:// schemes
    url = url.replace("postgres://", "postgresql://")

    # Simple regex parsing
    pattern = r'postgresql://(?P<user>[^:]+):(?P<password>[^@]+)@(?P<host>[^:]+):(?P<port>\d+)/(?P<database>.+)'
    match = re.match(pattern, url)

    if match:
        return {
            "user": match.group("user"),
            "password": match.group("password"),
            "host": match.group("host"),
            "port": int(match.group("port")),
            "database": match.group("database")
        }

    # Fallback defaults
    return {
        "user": "postgres",
        "password": "postgres",
        "host": "localhost",
        "port": 5432,
        "database": "client_management"
    }

DB_CONFIG = parse_database_url(DATABASE_URL)

# =============================================
# FastAPI App Setup
# =============================================

app = FastAPI(
    title="Client Management System API",
    description="CRM for Financial Advisors - Manage client data with fast multi-field search",
    version="1.0.0"
)

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include auth router
app.include_router(auth.router)
# Include audit router
app.include_router(audit.router)
# Include chat router for Agentic RAG system
app.include_router(chat_router.router)

# Database connection pool
db_pool = None

# =============================================
# Pydantic Models
# =============================================

class MutualFund(BaseModel):
    fund_name: str
    amount: float
    units: float

class Insurance(BaseModel):
    policy_number: str
    provider: str
    sum_assured: float
    premium: float

class ClientBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    mobile: Optional[str] = Field(None, max_length=15)
    email: Optional[EmailStr] = None
    aadhaar_number: Optional[str] = Field(None, max_length=12)
    pan_number: Optional[str] = Field(None, max_length=10)
    gst_number: Optional[str] = Field(None, max_length=15)
    bank_name: Optional[str] = Field(None, max_length=100)
    account_number: Optional[str] = Field(None, max_length=20)
    ifsc_code: Optional[str] = Field(None, max_length=11)
    sip_status: Optional[str] = Field("inactive", pattern="^(active|inactive|paused)$")
    sip_amount: Optional[float] = Field(0, ge=0)
    mutual_funds: Optional[List[Dict[str, Any]]] = []
    gst_status: Optional[str] = Field("not_registered", pattern="^(registered|not_registered|cancelled)$")
    itr_status: Optional[str] = Field("pending", pattern="^(filed|pending|not_required)$")
    life_insurance: Optional[List[Dict[str, Any]]] = []
    health_insurance: Optional[List[Dict[str, Any]]] = []
    notes: Optional[str] = None

    @validator('aadhaar_number')
    def validate_aadhaar(cls, v):
        if v and not re.match(r'^\d{12}$', v):
            raise ValueError('Aadhaar must be 12 digits')
        return v

    @validator('pan_number')
    def validate_pan(cls, v):
        if v and not re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', v.upper()):
            raise ValueError('Invalid PAN format (should be like ABCDE1234F)')
        return v.upper() if v else v

    @validator('gst_number')
    def validate_gst(cls, v):
        if v and not re.match(r'^\d{2}[A-Z]{5}\d{4}[A-Z]\d[Z][A-Z\d]$', v.upper()):
            raise ValueError('Invalid GST format')
        return v.upper() if v else v

    @validator('mobile')
    def validate_mobile(cls, v):
        if v and not re.match(r'^\d{10,15}$', v):
            raise ValueError('Mobile must be 10-15 digits')
        return v

class ClientCreate(ClientBase):
    pass

class ClientUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    mobile: Optional[str] = Field(None, max_length=15)
    email: Optional[EmailStr] = None
    aadhaar_number: Optional[str] = Field(None, max_length=12)
    pan_number: Optional[str] = Field(None, max_length=10)
    gst_number: Optional[str] = Field(None, max_length=15)
    bank_name: Optional[str] = Field(None, max_length=100)
    account_number: Optional[str] = Field(None, max_length=20)
    ifsc_code: Optional[str] = Field(None, max_length=11)
    sip_status: Optional[str] = Field(None, pattern="^(active|inactive|paused)$")
    sip_amount: Optional[float] = Field(None, ge=0)
    mutual_funds: Optional[List[Dict[str, Any]]] = None
    gst_status: Optional[str] = Field(None, pattern="^(registered|not_registered|cancelled)$")
    itr_status: Optional[str] = Field(None, pattern="^(filed|pending|not_required)$")
    life_insurance: Optional[List[Dict[str, Any]]] = None
    health_insurance: Optional[List[Dict[str, Any]]] = None
    notes: Optional[str] = None

class ClientResponse(ClientBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class SearchResponse(BaseModel):
    count: int
    results: List[Dict[str, Any]]
    search_criteria: Dict[str, str]

class MessageResponse(BaseModel):
    message: str
    id: Optional[int] = None

# =============================================
# Database Connection
# =============================================

@app.on_event("startup")
async def startup():
    """Create database connection pool on startup"""
    global db_pool
    try:
        db_pool = await asyncpg.create_pool(
            **DB_CONFIG,
            min_size=2,
            max_size=10
        )
        # Share db_pool with auth module
        auth.set_db_pool(db_pool)
        # Share db_pool with audit module
        audit.set_db_pool(db_pool)
        # Share db_pool with Agentic RAG services
        query_router = get_query_router(db_pool)
        rag_handler = get_rag_handler(db_pool, get_gemini_client())
        db_handler = get_db_handler(db_pool)
        print(f"Connected to database: {DB_CONFIG['database']}")
        print("Agentic RAG system initialized (with direct DB fallback)")

        # Initialize Agent Management System
        if AMS_AVAILABLE and setup_agent_management:
            setup_agent_management(app, db_pool)
            print("Agent Management System initialized")
        else:
            print("Agent Management System not available (skipped)")
    except Exception as e:
        print(f"Failed to connect to database: {e}")
        print("Make sure PostgreSQL is running and database exists.")

@app.on_event("shutdown")
async def shutdown():
    """Close database connection pool on shutdown"""
    global db_pool
    if db_pool:
        await db_pool.close()

async def get_db():
    """Get database connection from pool"""
    if not db_pool:
        raise HTTPException(status_code=503, detail="Database connection not available")
    return db_pool

# =============================================
# Helper Functions
# =============================================

def row_to_dict(row) -> dict:
    """Convert asyncpg Record to dictionary with JSON parsing"""
    d = dict(row)
    # Convert datetime objects to ISO strings
    for key in ['created_at', 'updated_at']:
        if key in d and d[key]:
            d[key] = d[key].isoformat()
    # Convert Decimal to float
    if 'sip_amount' in d and d['sip_amount']:
        d['sip_amount'] = float(d['sip_amount'])
    return d

# =============================================
# API Endpoints
# =============================================

@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the frontend HTML"""
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Client Management System API</h1><p>Frontend not found. Please access the API endpoints directly.</p>")

@app.get("/login", response_class=HTMLResponse)
async def login_page():
    """Serve the login page"""
    try:
        with open("login.html", "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Login page not found</h1>")

@app.get("/chat", response_class=HTMLResponse)
async def chat_page():
    """Serve the AI chat assistant page"""
    try:
        with open("chat.html", "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Chat page not found</h1>")

@app.get("/agents", response_class=HTMLResponse)
async def agents_dashboard():
    """Serve the Agent Management Dashboard"""
    try:
        dashboard_path = r"C:\Users\harsh\agent_management_system\frontend\templates\dashboard.html"
        with open(dashboard_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Agent Management Dashboard not found</h1>")

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    pool = await get_db()
    try:
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": str(e)}

# =============================================
# Search Endpoint (Main Feature)
# =============================================

@app.get("/api/clients/search", response_model=SearchResponse)
async def search_clients(
    request: Request,
    name: Optional[str] = Query(None, description="Client name (partial match)"),
    mobile: Optional[str] = Query(None, description="Mobile number (exact match)"),
    aadhaar: Optional[str] = Query(None, description="Aadhaar number (exact match)"),
    pan: Optional[str] = Query(None, description="PAN number (exact match)"),
    gst: Optional[str] = Query(None, description="GST number (exact match)"),
    account_number: Optional[str] = Query(None, description="Bank account number (exact match)"),
    current_user: dict = Depends(auth.get_current_user)
):
    """
    Dynamic multi-field search for clients.
    - Admin: searches ALL clients
    - Client/User: searches only THEIR OWN clients

    - If only name is provided: partial match (ILIKE)
    - If multiple fields provided: AND condition with exact/partial match
    - Empty fields are ignored in search
    - Returns matching results with count
    """
    pool = await get_db()

    # Build dynamic WHERE clause
    conditions = []
    params = []
    param_count = 0
    search_criteria = {}

    # MULTI-TENANT: Filter by owner for non-admin users
    if current_user["role"] != "admin":
        param_count += 1
        conditions.append(f"owner_id = ${param_count}")
        params.append(current_user["id"])

    if name and name.strip():
        param_count += 1
        conditions.append(f"LOWER(name) LIKE LOWER(${param_count})")
        params.append(f"%{name.strip()}%")
        search_criteria["name"] = name.strip()

    if mobile and mobile.strip():
        param_count += 1
        conditions.append(f"mobile = ${param_count}")
        params.append(mobile.strip())
        search_criteria["mobile"] = mobile.strip()

    if aadhaar and aadhaar.strip():
        param_count += 1
        conditions.append(f"aadhaar_number = ${param_count}")
        params.append(aadhaar.strip())
        search_criteria["aadhaar"] = aadhaar.strip()

    if pan and pan.strip():
        param_count += 1
        conditions.append(f"UPPER(pan_number) = UPPER(${param_count})")
        params.append(pan.strip())
        search_criteria["pan"] = pan.strip()

    if gst and gst.strip():
        param_count += 1
        conditions.append(f"UPPER(gst_number) = UPPER(${param_count})")
        params.append(gst.strip())
        search_criteria["gst"] = gst.strip()

    if account_number and account_number.strip():
        param_count += 1
        conditions.append(f"account_number = ${param_count}")
        params.append(account_number.strip())
        search_criteria["account_number"] = account_number.strip()

    # Build final query
    base_query = """
        SELECT id, name, mobile, email, aadhaar_number, pan_number, gst_number,
               bank_name, account_number, ifsc_code, sip_status, sip_amount,
               mutual_funds, gst_status, itr_status, life_insurance, health_insurance,
               notes, created_at, updated_at, owner_id
        FROM clients
    """

    if conditions:
        where_clause = " WHERE " + " AND ".join(conditions)
        query = base_query + where_clause + " ORDER BY name"
    else:
        # If no search criteria, return all (limited)
        # For non-admin, still filter by owner
        if current_user["role"] != "admin":
            query = base_query + f" WHERE owner_id = $1 ORDER BY name LIMIT 100"
        else:
            query = base_query + " ORDER BY name LIMIT 100"

    try:
        async with pool.acquire() as conn:
            if params:
                rows = await conn.fetch(query, *params)
            else:
                rows = await conn.fetch(query)

            results = [row_to_dict(row) for row in rows]

            # AUDIT: Log search activity
            await audit.log_activity(
                pool=pool,
                user=current_user,
                action="SEARCH",
                resource_type="clients",
                description=f"Searched clients with {len(search_criteria)} criteria",
                request=request,
                search_criteria=search_criteria,
                results_count=len(results)
            )

            return SearchResponse(
                count=len(results),
                results=results,
                search_criteria=search_criteria
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

# =============================================
# CRUD Endpoints
# =============================================

@app.post("/api/clients", response_model=MessageResponse, status_code=201)
async def create_client(
    request: Request,
    client: ClientCreate,
    current_user: dict = Depends(auth.get_current_user)
):
    """Create a new client - automatically assigned to current user"""
    pool = await get_db()

    # MULTI-TENANT: Include owner_id in insert
    query = """
        INSERT INTO clients (
            name, mobile, email, aadhaar_number, pan_number, gst_number,
            bank_name, account_number, ifsc_code, sip_status, sip_amount,
            mutual_funds, gst_status, itr_status, life_insurance, health_insurance, notes,
            owner_id
        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
        RETURNING id
    """

    try:
        async with pool.acquire() as conn:
            client_id = await conn.fetchval(
                query,
                client.name,
                client.mobile,
                client.email,
                client.aadhaar_number,
                client.pan_number,
                client.gst_number,
                client.bank_name,
                client.account_number,
                client.ifsc_code,
                client.sip_status,
                client.sip_amount,
                json.dumps(client.mutual_funds) if client.mutual_funds else '[]',
                client.gst_status,
                client.itr_status,
                json.dumps(client.life_insurance) if client.life_insurance else '[]',
                json.dumps(client.health_insurance) if client.health_insurance else '[]',
                client.notes,
                current_user["id"]  # MULTI-TENANT: Assign to current user
            )

            # AUDIT: Log client creation
            await audit.log_activity(
                pool=pool,
                user=current_user,
                action="CREATE",
                resource_type="clients",
                resource_id=client_id,
                new_values=client.dict(),
                description=f"Created new client: {client.name}",
                request=request
            )

            return MessageResponse(message="Client created successfully", id=client_id)
    except asyncpg.UniqueViolationError as e:
        raise HTTPException(status_code=400, detail="Client with this information already exists")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create client: {str(e)}")

@app.get("/api/clients/{client_id}")
async def get_client(
    request: Request,
    client_id: int,
    current_user: dict = Depends(auth.get_current_user)
):
    """Get a single client by ID - with ownership check"""
    pool = await get_db()

    query = """
        SELECT id, name, mobile, email, aadhaar_number, pan_number, gst_number,
               bank_name, account_number, ifsc_code, sip_status, sip_amount,
               mutual_funds, gst_status, itr_status, life_insurance, health_insurance,
               notes, created_at, updated_at, owner_id
        FROM clients WHERE id = $1
    """

    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(query, client_id)
            if not row:
                raise HTTPException(status_code=404, detail="Client not found")

            # MULTI-TENANT: Check ownership (admin can access all)
            if current_user["role"] != "admin" and row["owner_id"] != current_user["id"]:
                # AUDIT: Log access denied
                await audit.log_activity(
                    pool=pool,
                    user=current_user,
                    action="READ",
                    resource_type="clients",
                    resource_id=client_id,
                    description=f"Access denied to client #{client_id}",
                    request=request,
                    response_status=403
                )
                raise HTTPException(status_code=403, detail="Access denied: You can only view your own clients")

            # AUDIT: Log successful read
            await audit.log_activity(
                pool=pool,
                user=current_user,
                action="READ",
                resource_type="clients",
                resource_id=client_id,
                description=f"Viewed client: {row['name']}",
                request=request
            )

            return row_to_dict(row)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch client: {str(e)}")

@app.put("/api/clients/{client_id}", response_model=MessageResponse)
async def update_client(
    client_id: int,
    client: ClientUpdate,
    request: Request,
    current_user: dict = Depends(auth.get_current_user)
):
    """Update an existing client - with ownership check"""
    pool = await get_db()

    # MULTI-TENANT: Check ownership before update - also fetch full record for audit
    check_query = """
        SELECT id, name, mobile, email, aadhaar_number, pan_number, gst_number,
               bank_name, account_number, ifsc_code, sip_status, sip_amount,
               mutual_funds, gst_status, itr_status, life_insurance, health_insurance,
               notes, owner_id
        FROM clients WHERE id = $1
    """

    # Build dynamic UPDATE query
    updates = []
    params = []
    param_count = 0

    update_data = client.dict(exclude_unset=True)

    for field, value in update_data.items():
        if value is not None:
            param_count += 1
            if field in ['mutual_funds', 'life_insurance', 'health_insurance']:
                updates.append(f"{field} = ${param_count}")
                params.append(json.dumps(value))
            else:
                updates.append(f"{field} = ${param_count}")
                params.append(value)

    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    param_count += 1
    params.append(client_id)

    update_query = f"""
        UPDATE clients
        SET {', '.join(updates)}
        WHERE id = ${param_count}
    """

    try:
        async with pool.acquire() as conn:
            # Check if client exists and verify ownership
            client_row = await conn.fetchrow(check_query, client_id)
            if not client_row:
                raise HTTPException(status_code=404, detail="Client not found")

            # MULTI-TENANT: Check ownership (admin can update all)
            if current_user["role"] != "admin" and client_row["owner_id"] != current_user["id"]:
                # AUDIT: Log access denied
                await audit.log_activity(
                    pool=pool,
                    user=current_user,
                    action="UPDATE",
                    resource_type="clients",
                    resource_id=client_id,
                    description=f"Access denied: Attempted to update client #{client_id}",
                    request=request,
                    response_status=403
                )
                raise HTTPException(status_code=403, detail="Access denied: You can only update your own clients")

            # Store old values for audit
            old_values = dict(client_row)

            # Update client
            await conn.execute(update_query, *params)

            # AUDIT: Log successful update
            await audit.log_activity(
                pool=pool,
                user=current_user,
                action="UPDATE",
                resource_type="clients",
                resource_id=client_id,
                old_values=old_values,
                new_values=update_data,
                description=f"Updated client: {client_row['name']}",
                request=request
            )

            return MessageResponse(message="Client updated successfully", id=client_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update client: {str(e)}")

@app.delete("/api/clients/{client_id}", response_model=MessageResponse)
async def delete_client(
    client_id: int,
    request: Request,
    current_user: dict = Depends(auth.get_current_user)
):
    """Delete a client - with ownership check"""
    pool = await get_db()

    # MULTI-TENANT: First check ownership - fetch full record for audit
    check_query = """
        SELECT id, name, mobile, email, aadhaar_number, pan_number, gst_number,
               bank_name, account_number, ifsc_code, sip_status, sip_amount,
               mutual_funds, gst_status, itr_status, life_insurance, health_insurance,
               notes, owner_id
        FROM clients WHERE id = $1
    """
    delete_query = "DELETE FROM clients WHERE id = $1 RETURNING id"

    try:
        async with pool.acquire() as conn:
            # Check ownership before delete
            client_row = await conn.fetchrow(check_query, client_id)
            if not client_row:
                raise HTTPException(status_code=404, detail="Client not found")

            # MULTI-TENANT: Check ownership (admin can delete all)
            if current_user["role"] != "admin" and client_row["owner_id"] != current_user["id"]:
                # AUDIT: Log access denied
                await audit.log_activity(
                    pool=pool,
                    user=current_user,
                    action="DELETE",
                    resource_type="clients",
                    resource_id=client_id,
                    description=f"Access denied: Attempted to delete client #{client_id}",
                    request=request,
                    response_status=403
                )
                raise HTTPException(status_code=403, detail="Access denied: You can only delete your own clients")

            # Store client data for audit before deletion
            deleted_data = dict(client_row)
            client_name = client_row['name']

            # Delete the client
            deleted_id = await conn.fetchval(delete_query, client_id)

            # AUDIT: Log successful delete
            await audit.log_activity(
                pool=pool,
                user=current_user,
                action="DELETE",
                resource_type="clients",
                resource_id=client_id,
                old_values=deleted_data,
                description=f"Deleted client: {client_name}",
                request=request
            )

            return MessageResponse(message="Client deleted successfully", id=client_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete client: {str(e)}")

@app.get("/api/clients")
async def list_clients(
    request: Request,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(auth.get_current_user)
):
    """
    List clients with pagination.
    - Admin: sees ALL clients
    - Client/User: sees only THEIR OWN clients
    """
    pool = await get_db()

    # MULTI-TENANT: Different queries based on role
    if current_user["role"] == "admin":
        query = """
            SELECT id, name, mobile, email, aadhaar_number, pan_number, gst_number,
                   bank_name, account_number, ifsc_code, sip_status, sip_amount,
                   mutual_funds, gst_status, itr_status, life_insurance, health_insurance,
                   notes, created_at, updated_at, owner_id
            FROM clients
            ORDER BY name
            OFFSET $1 LIMIT $2
        """
        count_query = "SELECT COUNT(*) FROM clients"
        query_params = [skip, limit]
        count_params = []
    else:
        query = """
            SELECT id, name, mobile, email, aadhaar_number, pan_number, gst_number,
                   bank_name, account_number, ifsc_code, sip_status, sip_amount,
                   mutual_funds, gst_status, itr_status, life_insurance, health_insurance,
                   notes, created_at, updated_at, owner_id
            FROM clients
            WHERE owner_id = $1
            ORDER BY name
            OFFSET $2 LIMIT $3
        """
        count_query = "SELECT COUNT(*) FROM clients WHERE owner_id = $1"
        query_params = [current_user["id"], skip, limit]
        count_params = [current_user["id"]]

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, *query_params)
            if count_params:
                total = await conn.fetchval(count_query, *count_params)
            else:
                total = await conn.fetchval(count_query)

            # AUDIT: Log list operation
            await audit.log_activity(
                pool=pool,
                user=current_user,
                action="LIST",
                resource_type="clients",
                description=f"Listed clients (page {skip//limit + 1})",
                request=request,
                results_count=len(rows)
            )

            return {
                "total": total,
                "skip": skip,
                "limit": limit,
                "results": [row_to_dict(row) for row in rows]
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list clients: {str(e)}")

# =============================================
# Run Application
# =============================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
