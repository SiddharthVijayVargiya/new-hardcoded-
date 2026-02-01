# Client Management System - Complete Project Documentation

**Project Name:** Multi-Tenant Financial CRM with Agentic RAG
**Last Updated:** January 29, 2026
**Version:** 1.0

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Technology Stack](#2-technology-stack)
3. [Project Status](#3-project-status)
4. [System Architecture](#4-system-architecture)
5. [Database Schema](#5-database-schema)
6. [API Reference](#6-api-reference)
7. [Frontend Pages](#7-frontend-pages)
8. [Services & Business Logic](#8-services--business-logic)
9. [Security Features](#9-security-features)
10. [Setup & Installation](#10-setup--installation)
11. [Configuration](#11-configuration)
12. [Remaining Tasks](#12-remaining-tasks)
13. [Known Issues & Limitations](#13-known-issues--limitations)
14. [File Structure](#14-file-structure)

---

## 1. Project Overview

### Purpose
A comprehensive CRM platform designed for **Financial Advisors and Chartered Accountants** to manage client data with:
- Multi-field search across 20+ client attributes
- Role-based access control (Admin/Client)
- Multi-tenant data isolation
- AI-powered chat assistant (Agentic RAG)
- Complete audit trail for compliance

### Key Capabilities
| Feature | Description |
|---------|-------------|
| Client Management | Full CRUD operations with 20+ fields per client |
| Multi-Field Search | Search by Name, Mobile, Aadhaar, PAN, GST, Account Number |
| Authentication | JWT tokens with refresh, account lockout, session management |
| Multi-Tenant | Users only see their own clients (Admin sees all) |
| Audit Logging | Complete trail of WHO did WHAT, WHEN, WHERE |
| AI Assistant | Natural language queries for data and knowledge |
| PDF Export | Download client details as PDF |

---

## 2. Technology Stack

| Layer | Technology | Version/Notes |
|-------|------------|---------------|
| **Backend** | FastAPI (Python) | Async with Uvicorn |
| **Database** | PostgreSQL | 12+ with pg_trgm extension |
| **ORM/Driver** | asyncpg | Async connection pooling |
| **Auth** | JWT + bcrypt | PyJWT, passlib |
| **Validation** | Pydantic | V2 models |
| **AI/LLM** | Google Gemini | gemini-2.0-flash, text-embedding-004 |
| **Embeddings** | JSONB storage | No pgvector required |
| **Workflows** | N8N (optional) | Local webhooks |
| **Frontend** | Vanilla HTML/CSS/JS | No framework |
| **PDF** | jsPDF | Client-side generation |

### Python Dependencies
```
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
asyncpg>=0.29.0
pydantic>=2.5.0
pydantic[email]
bcrypt>=4.1.0
PyJWT>=2.8.0
python-dotenv>=1.0.0
httpx>=0.25.0
numpy>=1.24.0
google-genai>=0.3.0
python-multipart>=0.0.6
```

---

## 3. Project Status

### Completion Summary

| Phase | Status | Percentage |
|-------|--------|------------|
| Core CRM System | COMPLETE | 100% |
| Authentication & Security | COMPLETE | 100% |
| Multi-Tenant Architecture | COMPLETE | 100% |
| Audit Logging System | COMPLETE | 100% |
| Agentic RAG - Foundation | COMPLETE | 100% |
| Agentic RAG - Deterministic Pipeline | COMPLETE | 100% |
| Agentic RAG - RAG Pipeline | COMPLETE | 100% |
| Chat UI | COMPLETE | 100% |
| N8N Integration | READY | 0% (Optional) |
| Agent Management UI | NOT STARTED | 0% (Future) |

### What's Working

- **Client CRUD**: Create, Read, Update, Delete clients
- **Multi-Field Search**: Partial/exact matching across 6 fields
- **User Authentication**: Signup, Login, Logout, Password change
- **JWT Tokens**: Access (30min) + Refresh (7 days)
- **Account Security**: Lockout after 5 failed attempts
- **Multi-Tenant**: Data isolation by owner_id
- **Audit Trail**: All actions logged with full context
- **AI Chat**: Query classification and routing
- **RAG**: Knowledge base search with Gemini
- **Direct DB Queries**: Fallback when N8N unavailable

---

## 4. System Architecture

```
+------------------------------------------------------------------+
|                         WEB FRONTEND                              |
|     index.html (Dashboard)  |  login.html  |  chat.html          |
+------------------------------------------------------------------+
                                |
                                v
+------------------------------------------------------------------+
|                      FASTAPI BACKEND                              |
|  +------------------------------------------------------------+  |
|  |                     AUTHENTICATION                          |  |
|  |  JWT Tokens | bcrypt | Account Lockout | Session Management |  |
|  +------------------------------------------------------------+  |
|                                |                                  |
|  +------------------------------------------------------------+  |
|  |                      API ROUTERS                            |  |
|  |  main.py (Clients) | auth.py | audit.py | chat.py          |  |
|  +------------------------------------------------------------+  |
|                                |                                  |
|  +------------------------------------------------------------+  |
|  |                    QUERY ROUTER                             |  |
|  |  Classifies queries -> Routes to appropriate pipeline       |  |
|  +------------------------------------------------------------+  |
|         |                      |                      |          |
|         v                      v                      v          |
|  +-------------+       +-------------+       +-------------+     |
|  |DETERMINISTIC|       |   HYBRID    |       |PROBABILISTIC|     |
|  |  (N8N/DB)   |       | (Both)      |       |   (RAG)     |     |
|  +-------------+       +-------------+       +-------------+     |
+------------------------------------------------------------------+
                                |
                                v
+------------------------------------------------------------------+
|                       POSTGRESQL                                  |
|  +----------+ +----------+ +----------+ +----------+             |
|  | clients  | |  users   | |audit_logs| |documents |             |
|  +----------+ +----------+ +----------+ +----------+             |
|  +----------+ +----------+ +----------+ +----------+             |
|  |refresh_  | |login_    | |query_    | |chat_     |             |
|  |tokens    | |audit     | |logs      | |messages  |             |
|  +----------+ +----------+ +----------+ +----------+             |
+------------------------------------------------------------------+
```

### Query Classification Flow

```
User Query
    |
    v
[Gemini Classifier]
    |
    +---> "Deterministic" ---> N8N Workflows / Direct DB
    |                              |
    +---> "Probabilistic" ---> RAG Pipeline (Vector Search + Gemini)
    |                              |
    +---> "Hybrid" -----------> Both pipelines merged
    |
    v
[Response Formatter]
    |
    v
User Response
```

---

## 5. Database Schema

### 5.1 Clients Table
Primary table for storing client information.

| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Auto-increment ID |
| name | VARCHAR(255) | Client full name (indexed) |
| mobile | VARCHAR(15) | Phone number (indexed) |
| email | VARCHAR(255) | Email address |
| aadhaar_number | VARCHAR(12) | 12-digit Aadhaar (indexed) |
| pan_number | VARCHAR(10) | PAN format: ABCDE1234F (indexed) |
| gst_number | VARCHAR(15) | GST number (indexed) |
| bank_name | VARCHAR(100) | Bank name |
| account_number | VARCHAR(20) | Bank account (indexed) |
| ifsc_code | VARCHAR(11) | IFSC code |
| sip_status | VARCHAR(20) | active/inactive/paused |
| sip_amount | DECIMAL(12,2) | Monthly SIP amount |
| mutual_funds | JSONB | Array of fund objects |
| gst_status | VARCHAR(20) | registered/not_registered/cancelled |
| itr_status | VARCHAR(20) | filed/pending/not_required |
| life_insurance | JSONB | Array of policy objects |
| health_insurance | JSONB | Array of policy objects |
| notes | TEXT | Free text notes |
| owner_id | INT FK | Multi-tenant: user who owns this client |
| created_at | TIMESTAMP TZ | Auto-set on creation |
| updated_at | TIMESTAMP TZ | Auto-updated on changes |

**Indexes**: name (trigram), mobile, aadhaar, pan, gst, account_number, (name,mobile) composite

### 5.2 Users Table
User accounts for authentication.

| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | User ID |
| email | VARCHAR(255) UNIQUE | Login email |
| password_hash | VARCHAR(255) | bcrypt hash (12 rounds) |
| full_name | VARCHAR(255) | Display name |
| role | VARCHAR(20) | admin / client |
| is_active | BOOLEAN | Account status |
| is_verified | BOOLEAN | Email verified |
| phone | VARCHAR(15) | Contact number |
| failed_login_attempts | INT | Counter for lockout |
| locked_until | TIMESTAMP TZ | Lockout expiry time |
| last_login | TIMESTAMP TZ | Last successful login |
| password_changed_at | TIMESTAMP TZ | Password change timestamp |
| created_at | TIMESTAMP TZ | Registration date |
| updated_at | TIMESTAMP TZ | Last profile update |

### 5.3 Refresh Tokens Table
Session management with device tracking.

| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Token ID |
| user_id | INT FK | References users.id |
| token_hash | VARCHAR(255) | SHA256 hash of token |
| device_info | VARCHAR(255) | User-Agent string |
| ip_address | VARCHAR(45) | Client IP (IPv4/IPv6) |
| expires_at | TIMESTAMP TZ | Token expiry (7 days) |
| is_revoked | BOOLEAN | Revoked on logout |
| created_at | TIMESTAMP TZ | Token creation time |

### 5.4 Login Audit Table
Security logging for all login attempts.

| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Log ID |
| user_id | INT FK | User (NULL if not found) |
| email | VARCHAR(255) | Attempted email |
| ip_address | VARCHAR(45) | Requester IP |
| user_agent | TEXT | Browser info |
| status | VARCHAR(20) | success/failed/locked/blocked |
| failure_reason | VARCHAR(100) | Error details |
| created_at | TIMESTAMP TZ | Attempt timestamp |

### 5.5 Audit Logs Table
Complete activity audit trail.

| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Log ID |
| user_id | INT FK | WHO - User ID |
| user_email | VARCHAR(255) | WHO - Email |
| user_role | VARCHAR(20) | WHO - Role |
| action | VARCHAR(50) | WHAT - CREATE/READ/UPDATE/DELETE/SEARCH |
| resource_type | VARCHAR(50) | WHAT - clients/users/session |
| resource_id | INT | WHAT - Record ID |
| old_values | JSONB | Before state (UPDATE/DELETE) |
| new_values | JSONB | After state (CREATE/UPDATE) |
| changed_fields | TEXT[] | List of changed field names |
| ip_address | VARCHAR(45) | WHERE - Client IP |
| user_agent | TEXT | WHERE - Browser info |
| description | TEXT | Human-readable summary |
| request_path | VARCHAR(255) | API endpoint called |
| request_method | VARCHAR(10) | HTTP method |
| response_status | INT | HTTP response code |
| search_criteria | JSONB | Search parameters (for SEARCH) |
| results_count | INT | Records found |
| created_at | TIMESTAMP TZ | WHEN - Timestamp |

### 5.6 RAG Tables

**documents**
| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Document ID |
| tenant_id | INT | Owner tenant |
| title | VARCHAR(500) | Document title |
| content | TEXT | Full text content |
| doc_type | VARCHAR(50) | knowledge/policy/faq/product/process |
| metadata | JSONB | Additional attributes |
| is_active | BOOLEAN | Soft delete flag |
| created_at | TIMESTAMP TZ | Upload time |

**document_embeddings**
| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Embedding ID |
| document_id | INT FK | Parent document |
| tenant_id | INT | Tenant isolation |
| chunk_text | TEXT | Text chunk (500 chars) |
| chunk_index | INT | Position in document |
| embedding | JSONB | Vector as JSON array |
| created_at | TIMESTAMP TZ | Generation time |

**n8n_workflows**
| Column | Type | Description |
|--------|------|-------------|
| id | SERIAL PK | Workflow ID |
| workflow_name | VARCHAR(100) UNIQUE | Identifier |
| webhook_url | VARCHAR(500) | N8N webhook URL |
| description | TEXT | What it does |
| intent_keywords | TEXT[] | Trigger keywords |
| required_params | JSONB | Required parameters |
| sample_queries | TEXT[] | Example queries |
| is_active | BOOLEAN | Enabled flag |

**chat_sessions** & **chat_messages**
- Session tracking per user
- Message history with role (user/assistant)
- Query type and sources stored

---

## 6. API Reference

### 6.1 Client Endpoints

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| GET | `/api/clients/search` | Multi-field search | Required |
| GET | `/api/clients` | List all (paginated) | Required |
| GET | `/api/clients/{id}` | Get single client | Required |
| POST | `/api/clients` | Create client | Required |
| PUT | `/api/clients/{id}` | Update client | Required |
| DELETE | `/api/clients/{id}` | Delete client | Required |
| GET | `/api/health` | Health check | None |

**Search Parameters:**
- `name` - Partial match (ILIKE)
- `mobile` - Exact match
- `aadhaar` - Exact match
- `pan` - Exact match (case-insensitive)
- `gst` - Exact match
- `account_number` - Exact match

### 6.2 Authentication Endpoints

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| POST | `/api/auth/signup` | Register new user | None |
| POST | `/api/auth/login` | Login, get tokens | None |
| POST | `/api/auth/refresh` | Refresh access token | None |
| POST | `/api/auth/logout` | Revoke refresh token | Required |
| POST | `/api/auth/logout-all` | Logout all devices | Required |
| GET | `/api/auth/me` | Get current user | Required |
| POST | `/api/auth/change-password` | Change password | Required |

**Admin-Only Endpoints:**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/auth/admin/users` | List all users |
| POST | `/api/auth/admin/create-admin` | Create admin user |
| PUT | `/api/auth/admin/users/{id}/toggle-active` | Enable/disable user |
| GET | `/api/auth/admin/login-audit` | View login attempts |
| GET | `/api/auth/admin/active-sessions` | View all sessions |

### 6.3 Audit Endpoints (Admin Only)

| Method | Endpoint | Description | Params |
|--------|----------|-------------|--------|
| GET | `/api/audit/logs` | Get audit logs | skip, limit, action, user_id, from_date, to_date |
| GET | `/api/audit/logs/{id}` | Single log detail | - |
| GET | `/api/audit/stats` | Activity statistics | days (1-90) |
| GET | `/api/audit/activity-by-user` | Per-user breakdown | days, limit |
| GET | `/api/audit/activity-by-resource/{id}` | Resource history | resource_type |
| GET | `/api/audit/recent` | Recent activity | hours, limit |
| GET | `/api/audit/suspicious` | Suspicious activity | days |

### 6.4 Chat & RAG Endpoints

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| POST | `/api/chat/query` | Process natural language query | Header: X-Tenant-ID |
| POST | `/api/chat/documents` | Upload document | Required |
| GET | `/api/chat/documents` | List documents | Required |
| DELETE | `/api/chat/documents/{id}` | Delete document | Required |
| GET | `/api/chat/test-classification` | Test query classification | None |
| GET | `/api/chat/health` | Chat system health | None |
| POST | `/api/chat/embed-documents` | Generate embeddings | Required |

---

## 7. Frontend Pages

### 7.1 index.html - Main Dashboard

**Features:**
- Search form with 6 fields
- Client cards/table display
- Add/Edit/Delete modals
- View Details with PDF export
- Statistics summary
- User menu with logout
- Admin link (for admin users)
- Chat assistant link

**JavaScript Functions:**
- `searchClients()` - Execute search
- `createClient()` - Add new client
- `updateClient(id)` - Edit client
- `deleteClient(id)` - Remove client
- `viewDetails(id)` - Show full info
- `downloadPDF(id)` - Generate PDF
- `logout()` - Clear tokens, redirect

### 7.2 login.html - Authentication

**Features:**
- Tab interface (Login/Signup)
- Email + Password login
- Signup with validation
- Password strength indicator
- Remember me option
- Error message display
- Redirect on success

**Validation:**
- Email format
- Password: 8+ chars, upper, lower, digit, special
- Phone: 10-15 digits

### 7.3 chat.html - AI Assistant

**Features:**
- Chat message display
- User/Assistant message styling
- Query type badge (Deterministic/Probabilistic/Hybrid)
- Source citations
- Sample query buttons
- Clear conversation
- Auto-scroll to latest

**Sample Queries:**
- "How many clients do I have?"
- "Show my recent clients"
- "What is KYC?"
- "List active SIP clients"

---

## 8. Services & Business Logic

### 8.1 query_router.py
Central orchestration for AI queries.

```python
class QueryRouter:
    async def route_query(query, tenant_id, user_id):
        # 1. Classify query (Gemini)
        # 2. Route to handler
        # 3. Return formatted response
```

### 8.2 rag_handler.py
RAG pipeline for knowledge queries.

```python
class RAGHandler:
    async def add_document(tenant_id, title, content, doc_type)
    async def search_similar(query, tenant_id, top_k=5)
    async def generate_response(query, tenant_id, user_id)
    async def delete_document(document_id, tenant_id)
```

### 8.3 gemini_client.py
Google Gemini API wrapper.

```python
class GeminiClient:
    async def classify_query(query)  # Returns: type, confidence
    async def generate_embedding(text)  # Returns: vector
    async def generate_rag_response(query, context_chunks)
    async def select_workflow(query, workflows)
    async def extract_query_parameters(query, workflow, params)
```

### 8.4 db_query_handler.py
Direct database queries (N8N fallback).

```python
class DirectDBHandler:
    async def get_client_stats(tenant_id)
    async def get_recent_clients(tenant_id, limit)
    async def search_clients(tenant_id, search_term)
    async def get_client_by_id(tenant_id, client_id)
    async def get_sip_summary(tenant_id)
    async def get_clients_by_status(tenant_id, status_type, status_value)
```

### 8.5 n8n_handler.py
N8N workflow integration.

```python
class N8NHandler:
    async def call_workflow(workflow_name, webhook_url, tenant_id, params)
    async def check_n8n_health()

class DeterministicQueryHandler:
    async def execute_query(query, tenant_id, gemini_client)
    # Tries N8N first, falls back to DirectDBHandler
```

---

## 9. Security Features

### 9.1 Authentication
| Feature | Implementation |
|---------|----------------|
| Password Hashing | bcrypt with 12 rounds |
| Access Tokens | JWT, 30-minute expiry |
| Refresh Tokens | 7-day expiry, stored in DB |
| Token Rotation | Old token revoked on refresh |

### 9.2 Account Protection
| Feature | Implementation |
|---------|----------------|
| Login Attempts | Max 5 before lockout |
| Lockout Duration | 15 minutes |
| Failed Login Tracking | IP, email, timestamp logged |
| Password Requirements | 8+ chars, upper, lower, digit, special |

### 9.3 Authorization
| Feature | Implementation |
|---------|----------------|
| Role-Based Access | Admin / Client roles |
| Multi-Tenant Isolation | owner_id filtering on all queries |
| Ownership Validation | Check before Update/Delete |
| Admin Bypass | Admins can access all records |

### 9.4 Audit Trail
| Tracked | Details |
|---------|---------|
| WHO | user_id, email, role |
| WHAT | action, resource, old/new values |
| WHEN | timestamp |
| WHERE | IP address, user-agent |
| HOW | HTTP method, endpoint, status |

### 9.5 Data Validation
| Field | Validation |
|-------|------------|
| Aadhaar | 12 digits |
| PAN | Format: ABCDE1234F |
| GST | Indian GST format |
| Mobile | 10-15 digits |
| Email | RFC 5322 format |

---

## 10. Setup & Installation

### Prerequisites
- Python 3.8+
- PostgreSQL 12+
- Node.js (for N8N, optional)

### Step 1: Database Setup
```bash
# Connect to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE client_management;
\q

# Run schema files
psql -U postgres -d client_management -f schema.sql
psql -U postgres -d client_management -f auth_schema.sql
psql -U postgres -d client_management -f audit_schema.sql
psql -U postgres -d client_management -f rag_schema_simple.sql
```

### Step 2: Python Environment
```bash
# Navigate to project
cd "C:\Users\harsh\OneDrive\Desktop\hard coded"

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Step 3: Configuration
Create/edit `.env` file:
```env
DATABASE_URL=postgresql://postgres:8003@localhost:5432/client_management
GEMINI_API_KEY=your_api_key_here
N8N_BASE_URL=http://localhost:5678
N8N_WEBHOOK_PATH=/webhook
EMBEDDING_MODEL=models/text-embedding-004
GENERATION_MODEL=models/gemini-2.0-flash-lite
```

### Step 4: Start Server
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Step 5: Access Application
- **Main App**: http://localhost:8000
- **Login**: http://localhost:8000/login
- **Chat**: http://localhost:8000/chat
- **API Docs**: http://localhost:8000/docs

### Default Admin Account
- **Email**: admin@example.com
- **Password**: Admin@123
- **WARNING**: Change immediately in production!

---

## 11. Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| DATABASE_URL | PostgreSQL connection string | localhost:5432 |
| GEMINI_API_KEY | Google Gemini API key | Required |
| N8N_BASE_URL | N8N instance URL | http://localhost:5678 |
| N8N_WEBHOOK_PATH | Webhook base path | /webhook |
| EMBEDDING_MODEL | Gemini embedding model | text-embedding-004 |
| GENERATION_MODEL | Gemini generation model | gemini-2.0-flash-lite |
| CHUNK_SIZE | Document chunk size | 500 |
| CHUNK_OVERLAP | Overlap between chunks | 50 |
| TOP_K_RESULTS | RAG results to retrieve | 5 |

### JWT Configuration (in auth.py)
| Setting | Value | Notes |
|---------|-------|-------|
| SECRET_KEY | Change in production | Used for JWT signing |
| ACCESS_TOKEN_EXPIRE | 30 minutes | Short-lived |
| REFRESH_TOKEN_EXPIRE | 7 days | Long-lived |
| ALGORITHM | HS256 | JWT algorithm |
| BCRYPT_ROUNDS | 12 | Password hashing cost |

---

## 12. Remaining Tasks

### High Priority - Security Fixes

| Task | Priority | Notes |
|------|----------|-------|
| Rotate Gemini API key | CRITICAL | Currently exposed in .env |
| Change default admin password | CRITICAL | admin@example.com / Admin@123 |
| Change JWT secret | CRITICAL | Default value in code |
| Restrict CORS origins | HIGH | Currently allows all (*) |
| Move DB password to env | HIGH | Hardcoded as 8003 |

### Medium Priority - Features

| Task | Status | Notes |
|------|--------|-------|
| N8N Workflow Integration | Ready to implement | JSON files created in n8n_workflows/ |
| Document Upload UI | Not started | Currently API only |
| Chat History Persistence | Partial | Tables exist, UI incomplete |
| Password Reset Flow | Not started | Email integration needed |
| Email Verification | Not started | is_verified field exists |

### Low Priority - Enhancements

| Task | Status | Notes |
|------|--------|-------|
| Agent Management UI | Future | Multi-agent system |
| 100+ Column Document Import | Not started | Excel/CSV import feature |
| Advanced Analytics Dashboard | Not started | Charts, graphs |
| Export to Excel | Not started | Currently only PDF |
| Bulk Operations | Not started | Mass update/delete |

### N8N Workflows (Optional)

Pre-built workflow files in `n8n_workflows/`:
| File | Webhook | Purpose |
|------|---------|---------|
| get_client_stats.json | /webhook/client-stats | Total clients, SIP summary |
| get_recent_clients.json | /webhook/recent-clients | Latest clients |
| search_clients.json | /webhook/search-clients | Search by name/mobile/PAN |
| get_client_by_id.json | /webhook/get-client | Single client details |
| get_sip_summary.json | /webhook/sip-summary | SIP breakdown by status |
| get_clients_by_status.json | /webhook/clients-by-status | Filter by status |

**Setup**: Import JSON files into N8N, configure PostgreSQL credentials, activate workflows.

---

## 13. Known Issues & Limitations

### Current Limitations

| Issue | Impact | Workaround |
|-------|--------|------------|
| Gemini API free tier | 20 requests/day | Upgrade or use Ollama |
| No pgvector | Slower similarity search | JSONB + Python cosine |
| Single server | No horizontal scaling | Use load balancer |
| No caching | Repeated DB queries | Add Redis |

### Technical Debt

| Item | Description |
|------|-------------|
| Error handling | Some endpoints lack proper error responses |
| Logging | Console only, no file logging |
| Tests | No unit/integration tests |
| Docker | No containerization |
| CI/CD | No automated deployment |

---

## 14. File Structure

```
hard coded/
├── main.py                     # FastAPI app, client CRUD endpoints
├── auth.py                     # Authentication module (686 lines)
├── audit.py                    # Audit logging module (523 lines)
├── create_admin.py             # Admin user creation script
│
├── schema.sql                  # Clients table + sample data
├── auth_schema.sql             # Users, tokens, login_audit tables
├── audit_schema.sql            # Audit logs table
├── rag_schema_simple.sql       # RAG tables (documents, embeddings, etc.)
├── multi_tenant_migration.sql  # Migration for owner_id column
│
├── index.html                  # Main CRM dashboard
├── login.html                  # Authentication UI
├── chat.html                   # AI chat interface
│
├── models/
│   ├── __init__.py
│   └── chat_models.py          # Pydantic models for chat
│
├── routers/
│   ├── __init__.py
│   └── chat.py                 # Chat API endpoints
│
├── services/
│   ├── __init__.py
│   ├── query_router.py         # Central query orchestration
│   ├── rag_handler.py          # RAG pipeline
│   ├── gemini_client.py        # Google Gemini API wrapper
│   ├── db_query_handler.py     # Direct database queries
│   └── n8n_handler.py          # N8N workflow integration
│
├── n8n_workflows/              # N8N workflow JSON files
│   ├── get_client_stats.json
│   ├── get_recent_clients.json
│   ├── search_clients.json
│   ├── get_client_by_id.json
│   ├── get_sip_summary.json
│   ├── get_clients_by_status.json
│   └── N8N_SETUP_GUIDE.md
│
├── .env                        # Environment configuration
├── requirements.txt            # Python dependencies
├── venv/                       # Virtual environment
│
└── Documentation (to be deleted after this file):
    ├── START_HERE.md
    ├── SETUP.md
    ├── PROJECT_STATUS.md
    ├── AGENTIC_RAG_PLAN.md
    └── AGENTIC_RAG_PROGRESS.md
```

---

## Quick Reference

### Start the Application
```bash
cd "C:\Users\harsh\OneDrive\Desktop\hard coded"
venv\Scripts\activate
uvicorn main:app --reload --port 8000
```

### URLs
| URL | Description |
|-----|-------------|
| http://localhost:8000 | Main Dashboard |
| http://localhost:8000/login | Login Page |
| http://localhost:8000/chat | AI Chat |
| http://localhost:8000/docs | API Documentation |

### Default Credentials
| User | Email | Password |
|------|-------|----------|
| Admin | admin@example.com | Admin@123 |

### API Authentication
```bash
# Login
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "Admin@123"}'

# Use token
curl http://localhost:8000/api/clients \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

---

**Document Version**: 1.0
**Created**: January 29, 2026
**Author**: Auto-generated from codebase analysis
