# N8N Workflows Setup Guide

## Prerequisites

1. N8N running locally at `http://localhost:5678`
2. PostgreSQL database `client_management` running

---

## Step 1: Create PostgreSQL Credential in N8N

1. Open N8N: http://localhost:5678
2. Go to **Settings** (gear icon) → **Credentials**
3. Click **Add Credential** → Search for **PostgreSQL**
4. Fill in:
   - **Name**: `PostgreSQL` (or any name)
   - **Host**: `localhost`
   - **Database**: `client_management`
   - **User**: `postgres`
   - **Password**: `8003`
   - **Port**: `5432`
5. Click **Save**
6. **Note the Credential ID** (you'll need to update it in workflows)

---

## Step 2: Import Workflows

For each workflow file in this folder:

1. In N8N, click **+ New Workflow**
2. Click the **...** menu (top right) → **Import from File**
3. Select the JSON file
4. **Update PostgreSQL Node**:
   - Click on the PostgreSQL node
   - Select your PostgreSQL credential from the dropdown
5. Click **Save**
6. Click **Activate** (toggle in top right)

### Import Order (any order works):

| File | Webhook Path | Purpose |
|------|--------------|---------|
| `get_client_stats.json` | `/webhook/client-stats` | Total clients, SIP summary |
| `get_recent_clients.json` | `/webhook/recent-clients` | Latest clients |
| `search_clients.json` | `/webhook/search-clients` | Search by name/mobile/PAN |
| `get_client_by_id.json` | `/webhook/get-client` | Single client details |
| `get_sip_summary.json` | `/webhook/sip-summary` | SIP breakdown by status |
| `get_clients_by_status.json` | `/webhook/clients-by-status` | Filter by SIP/GST/ITR status |

---

## Step 3: Verify Webhooks

After activating all workflows, verify the webhook URLs:

```bash
# Test client stats
curl -X POST http://localhost:5678/webhook/client-stats \
  -H "Content-Type: application/json" \
  -d '{"tenant_id": 1}'

# Test recent clients
curl -X POST http://localhost:5678/webhook/recent-clients \
  -H "Content-Type: application/json" \
  -d '{"tenant_id": 1, "limit": 5}'

# Test search
curl -X POST http://localhost:5678/webhook/search-clients \
  -H "Content-Type: application/json" \
  -d '{"tenant_id": 1, "search_term": "Rajesh"}'
```

---

## Step 4: Test Integration with FastAPI

1. Start your FastAPI server:
   ```bash
   cd "C:\Users\harsh\OneDrive\Desktop\hard coded"
   venv\Scripts\activate
   uvicorn main:app --reload --port 8000
   ```

2. Open the chat interface: http://localhost:8000/chat

3. Try these queries:
   - "How many clients do I have?"
   - "Show my recent clients"
   - "Search for Rajesh"
   - "Show SIP summary"
   - "List active SIP clients"

The system will now use N8N workflows instead of direct DB queries!

---

## Troubleshooting

### Workflow not triggering?
- Make sure the workflow is **Activated** (green toggle)
- Check the webhook path matches exactly

### PostgreSQL connection error?
- Verify credentials in N8N
- Make sure PostgreSQL is running
- Check firewall allows connections

### Getting 404 on webhook?
- The webhook URL format is: `http://localhost:5678/webhook/{path}`
- Make sure workflow is active

### How to check if N8N is being used?
- In the chat response, look for `"source": "n8n"` instead of `"source": "direct_db"`
- Check N8N execution history for triggered workflows

---

## Workflow Details

### 1. Get Client Stats
Returns overall statistics:
- Total clients
- Active/Inactive SIP clients
- Total SIP amount
- GST registered count
- ITR filed/pending count

### 2. Get Recent Clients
Returns most recently added clients with:
- ID, Name, Mobile, Email
- PAN, SIP status, SIP amount
- Created date

### 3. Search Clients
Searches across:
- Name (partial match, case-insensitive)
- Mobile (partial match)
- PAN (exact match)
- Aadhaar (partial match)

### 4. Get Client By ID
Returns full client details for a specific ID.

### 5. Get SIP Summary
Returns SIP breakdown grouped by status:
- Client count per status
- Total, average, min, max amounts

### 6. Get Clients By Status
Filters clients by:
- SIP status (active/inactive/paused)
- GST status (registered/not_registered/cancelled)
- ITR status (filed/pending/not_required)

---

## Security Note

All queries include tenant isolation:
- `tenant_id = 1` (admin) sees all clients
- Other tenant IDs only see their own clients (owner_id match)
